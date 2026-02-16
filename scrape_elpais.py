import os, sys, re, time
import requests
from dotenv import load_dotenv
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from collections import Counter

load_dotenv()

# need this for the translate api - get one from rapidapi if you dont have it
RAPID_API_KEY = os.environ.get("RAPID_API_KEY", "")
if not RAPID_API_KEY:
    print("no RAPID_API_KEY in .env, cant translate without it")
    print("get one here -> https://rapidapi.com/sibaridev/api/rapid-translate-multi-traduction")
    sys.exit(1)


def make_driver():
    opts = webdriver.ChromeOptions()
    # opts.add_argument("--headless")  # uncomment if you dont want browser window
    opts.add_argument("--disable-gpu")
    opts.add_argument("--window-size=1920,1080")
    d = webdriver.Chrome(options=opts)
    d.implicitly_wait(10)
    return d


def dismiss_cookies(driver):
    # elpais uses didomi for cookie popup, sometimes it shows sometimes it doesnt
    try:
        btn = WebDriverWait(driver, 8).until(
            EC.element_to_be_clickable((By.ID, "didomi-notice-agree-button"))
        )
        btn.click()
        time.sleep(1)
    except:
        pass


def verify_spanish(driver):
    """make sure we're on the spanish version of the site"""
    lang = driver.find_element(By.TAG_NAME, "html").get_attribute("lang")
    if lang and lang.startswith("es"):
        print(f"  page lang = {lang}, good")
        return True

    # sometimes it redirects to english, lets go back to homepage
    print(f"  page lang is '{lang}' not spanish, going to elpais.com/ instead")
    driver.get("https://elpais.com/")
    time.sleep(3)
    lang = driver.find_element(By.TAG_NAME, "html").get_attribute("lang")
    if lang and lang.startswith("es"):
        print(f"  ok now its spanish ({lang})")
        return True

    print("  couldnt confirm spanish version but lets keep going")
    return False


def get_opinion_articles(driver):
    driver.get("https://elpais.com/opinion/")
    time.sleep(3)

    dismiss_cookies(driver)
    verify_spanish(driver)

    # grab all article elements
    all_articles = driver.find_elements(By.CSS_SELECTOR, "article")

    # only want actual article links (they end in .html)
    # section pages like /opinion/editoriales/ dont have .html ending
    urls = []
    already_seen = set()
    for art in all_articles:
        try:
            for link in art.find_elements(By.TAG_NAME, "a"):
                href = link.get_attribute("href")
                if href and "/opinion/" in href and href.rstrip("/").endswith(".html") and href not in already_seen:
                    already_seen.add(href)
                    urls.append(href)
                    break  # one url per article block is enough
        except:
            continue
        if len(urls) >= 5:
            break

    print(f"\ngot {len(urls)} article links\n")

    results = []
    for i, url in enumerate(urls):
        print(f"--- scraping article {i+1}: {url} ---")
        try:
            driver.get(url)
            time.sleep(3)

            # title - elpais uses different h1 classes depending on article type,
            # so we try a bunch of selectors til one works
            title = ""
            for s in ["h1.a_t", "h1.a_ti", "article h1", "h1"]:
                try:
                    el = driver.find_element(By.CSS_SELECTOR, s)
                    if el.text.strip():
                        title = el.text.strip()
                        break
                except:
                    pass
            if not title:
                title = "(no title found)"

            # article body
            content = ""
            for s in ["div.a_b", "div.a_c", "div[data-dtm-region='articulo_cuerpo']"]:
                try:
                    body_div = driver.find_element(By.CSS_SELECTOR, s)
                    paras = body_div.find_elements(By.TAG_NAME, "p")
                    content = "\n".join(p.text for p in paras if p.text.strip())
                    if content:
                        break
                except:
                    pass

            if not content:
                # fallback: just grab all p tags in the article
                try:
                    paras = driver.find_elements(By.CSS_SELECTOR, "article p")
                    content = "\n".join(p.text for p in paras if p.text.strip())
                except:
                    content = "(couldnt get content)"

            # cover image
            img_url = None
            for s in ["article figure img", "article img", "figure img", "img.a_m_w"]:
                try:
                    img = driver.find_element(By.CSS_SELECTOR, s)
                    src = img.get_attribute("src")
                    if src and src.startswith("http"):
                        img_url = src
                        break
                except:
                    pass

            results.append({
                "title": title,
                "content": content,
                "image": img_url,
                "url": url
            })

            print(f"  title: {title}")
            # dont print the whole thing lol
            snippet = content[:300] + "..." if len(content) > 300 else content
            print(f"  content: {snippet}")
            print(f"  img: {img_url or 'none'}\n")

        except Exception as e:
            print(f"  failed to scrape: {e}\n")
            continue

    return results


def save_images(articles):
    folder = os.path.join(os.path.dirname(__file__), "article_images")
    os.makedirs(folder, exist_ok=True)

    for i, art in enumerate(articles):
        if not art["image"]:
            print(f"  article {i+1}: no image")
            continue
        try:
            resp = requests.get(art["image"], timeout=15)
            resp.raise_for_status()

            # figure out file extension from url
            ext = art["image"].split(".")[-1].split("?")[0]
            if ext.lower() not in ("jpg", "jpeg", "png", "gif", "webp"):
                ext = "jpg"  # just default to jpg

            filepath = os.path.join(folder, f"article_{i+1}.{ext}")
            with open(filepath, "wb") as f:
                f.write(resp.content)
            print(f"  article {i+1}: saved -> {filepath}")
        except Exception as e:
            print(f"  article {i+1}: couldnt download image - {e}")


def translate(text, src="es", tgt="en"):
    # using rapid translate api
    api_url = "https://rapid-translate-multi-traduction.p.rapidapi.com/t"
    hdrs = {
        "content-type": "application/json",
        "X-RapidAPI-Key": RAPID_API_KEY,
        "X-RapidAPI-Host": "rapid-translate-multi-traduction.p.rapidapi.com"
    }

    r = requests.post(api_url, json={"from": src, "to": tgt, "q": text}, headers=hdrs, timeout=15)
    r.raise_for_status()

    out = r.json()
    # sometimes it returns ["translated text"] and sometimes just a string, idk why
    if isinstance(out, list):
        return out[0] if out else text
    return str(out)


def translate_titles(articles):
    print("\n" + "="*50)
    print("TRANSLATING TITLES (spanish -> english)")
    print("="*50)

    translated = []
    for i, art in enumerate(articles):
        try:
            eng = translate(art["title"])
            translated.append(eng)
            print(f"  {i+1}. {art['title']}")
            print(f"     => {eng}")
        except Exception as e:
            print(f"  {i+1}. translation failed: {e}")
            translated.append(art["title"])  # keep original if translation fails

    return translated


def count_repeated_words(titles):
    """find words that show up more than twice across all translated titles"""
    all_words = []
    for t in titles:
        all_words.extend(re.findall(r'[a-zA-Z]+', t.lower()))

    freq = Counter(all_words)
    repeated = {w: n for w, n in freq.items() if n > 2}

    print("\n" + "="*50)
    print("REPEATED WORDS (appeared 3+ times)")
    print("="*50)
    if repeated:
        for w, n in sorted(repeated.items(), key=lambda x: -x[1]):
            print(f"  {w}: {n}")
    else:
        print("  none found")

    return repeated


def main():
    print("="*60)
    print("  El Pais Opinion Scraper")
    print("="*60 + "\n")

    driver = make_driver()
    try:
        articles = get_opinion_articles(driver)
        save_images(articles)
        eng_titles = translate_titles(articles)
        count_repeated_words(eng_titles)
    finally:
        driver.quit()
        print("\ndone!")


if __name__ == "__main__":
    main()
