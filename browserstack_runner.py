"""
runs the scraper on browserstack across 5 different browsers at the same time.
you need BROWSERSTACK_USERNAME, BROWSERSTACK_ACCESS_KEY, RAPID_API_KEY in your .env
"""

import os, sys, re, time, threading
import requests
from dotenv import load_dotenv
from concurrent.futures import ThreadPoolExecutor, as_completed
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.remote.client_config import ClientConfig
from collections import Counter

load_dotenv()

BS_USER = os.environ.get("BROWSERSTACK_USERNAME", "")
BS_KEY = os.environ.get("BROWSERSTACK_ACCESS_KEY", "")
RAPID_API_KEY = os.environ.get("RAPID_API_KEY", "")

if not BS_USER or not BS_KEY:
    print("need BROWSERSTACK_USERNAME and BROWSERSTACK_ACCESS_KEY in .env")
    sys.exit(1)
if not RAPID_API_KEY:
    print("need RAPID_API_KEY in .env")
    sys.exit(1)

BS_HUB = "https://hub-cloud.browserstack.com/wd/hub"
BS_CLIENT_CFG = ClientConfig(
    remote_server_addr=BS_HUB,
    username=BS_USER,
    password=BS_KEY,
)

# 3 desktop browsers + 2 mobile devices
BROWSERS = [
    {
        "browserName": "Chrome",
        "browserVersion": "latest",
        "bstack:options": {
            "os": "Windows",
            "osVersion": "11",
            "sessionName": "Chrome_Win11",
            "buildName": "ElPais-Scraper",
        }
    },
    {
        "browserName": "Firefox",
        "browserVersion": "latest",
        "bstack:options": {
            "os": "Windows",
            "osVersion": "11",
            "sessionName": "Firefox_Win11",
            "buildName": "ElPais-Scraper",
        }
    },
    {
        "browserName": "Safari",
        "browserVersion": "17",
        "bstack:options": {
            "os": "OS X",
            "osVersion": "Sonoma",
            "sessionName": "Safari_macOS",
            "buildName": "ElPais-Scraper",
        }
    },
    {
        "browserName": "chrome",
        "bstack:options": {
            "deviceName": "Samsung Galaxy S23",
            "osVersion": "13.0",
            "sessionName": "Chrome_Galaxy_S23",
            "buildName": "ElPais-Scraper",
        }
    },
    {
        "browserName": "safari",
        "bstack:options": {
            "deviceName": "iPhone 15",
            "osVersion": "17",
            "sessionName": "Safari_iPhone15",
            "buildName": "ElPais-Scraper",
        }
    },
]

# thread safe printing so output doesnt get garbled
_print_lock = threading.Lock()
def tprint(msg):
    with _print_lock:
        print(msg)


def dismiss_cookies(driver):
    try:
        btn = WebDriverWait(driver, 8).until(
            EC.element_to_be_clickable((By.ID, "didomi-notice-agree-button"))
        )
        btn.click()
        time.sleep(1)
    except:
        pass  # not always there


def is_spanish(driver):
    lang = driver.find_element(By.TAG_NAME, "html").get_attribute("lang")
    return lang and lang.startswith("es")


def scrape_articles(driver, tag):
    driver.get("https://elpais.com/opinion/")
    time.sleep(4)
    dismiss_cookies(driver)

    spanish = is_spanish(driver)
    tprint(f"  [{tag}] spanish page: {'yes' if spanish else 'nope'}")
    if not spanish:
        # try the homepage, sometimes it works
        driver.get("https://elpais.com/")
        time.sleep(3)

    # collect article urls - skip section pages (they dont end in .html)
    elems = driver.find_elements(By.CSS_SELECTOR, "article")
    urls = []
    seen = set()
    for el in elems:
        try:
            for a in el.find_elements(By.TAG_NAME, "a"):
                href = a.get_attribute("href")
                if href and "/opinion/" in href and href.rstrip("/").endswith(".html") and href not in seen:
                    seen.add(href)
                    urls.append(href)
                    break
        except:
            pass
        if len(urls) >= 5:
            break

    tprint(f"  [{tag}] found {len(urls)} articles")

    articles = []
    for i, url in enumerate(urls):
        try:
            driver.get(url)
            time.sleep(3)

            # try different selectors for title, elpais is inconsistent with their classes
            title = ""
            for s in ["h1.a_t", "h1.a_ti", "article h1", "h1"]:
                try:
                    t = driver.find_element(By.CSS_SELECTOR, s)
                    if t.text.strip():
                        title = t.text.strip()
                        break
                except:
                    pass
            if not title:
                title = "(sin titulo)"

            # article body text
            content = ""
            for s in ["div.a_b", "div.a_c", "div[data-dtm-region='articulo_cuerpo']"]:
                try:
                    div = driver.find_element(By.CSS_SELECTOR, s)
                    ps = div.find_elements(By.TAG_NAME, "p")
                    content = "\n".join(p.text for p in ps if p.text.strip())
                    if content:
                        break
                except:
                    pass
            if not content:
                # last resort
                try:
                    ps = driver.find_elements(By.CSS_SELECTOR, "article p")
                    content = "\n".join(p.text for p in ps if p.text.strip())
                except:
                    content = ""

            # grab cover image if there is one
            img = None
            for s in ["article figure img", "article img"]:
                try:
                    el = driver.find_element(By.CSS_SELECTOR, s)
                    src = el.get_attribute("src")
                    if src and src.startswith("http"):
                        img = src
                        break
                except:
                    pass

            articles.append({"title": title, "content": content, "image": img, "url": url})
            tprint(f"  [{tag}] {i+1}. {title[:55]}...")
        except Exception as e:
            tprint(f"  [{tag}] article {i+1} failed: {e}")

    return articles


def save_images(articles, tag):
    folder = os.path.join(os.path.dirname(__file__), "article_images", tag)
    os.makedirs(folder, exist_ok=True)
    for i, art in enumerate(articles):
        if not art["image"]:
            continue
        try:
            r = requests.get(art["image"], timeout=15)
            r.raise_for_status()
            # get extension, default to jpg if weird
            ext = art["image"].split(".")[-1].split("?")[0]
            if ext.lower() not in ("jpg", "jpeg", "png", "gif", "webp"):
                ext = "jpg"
            fpath = os.path.join(folder, f"article_{i+1}.{ext}")
            with open(fpath, "wb") as f:
                f.write(r.content)
            tprint(f"  [{tag}] saved image -> {fpath}")
        except Exception as e:
            tprint(f"  [{tag}] img download failed: {e}")


def translate(text, src="es", tgt="en"):
    url = "https://rapid-translate-multi-traduction.p.rapidapi.com/t"
    hdrs = {
        "content-type": "application/json",
        "X-RapidAPI-Key": RAPID_API_KEY,
        "X-RapidAPI-Host": "rapid-translate-multi-traduction.p.rapidapi.com"
    }
    r = requests.post(url, json={"from": src, "to": tgt, "q": text}, headers=hdrs, timeout=15)
    r.raise_for_status()
    data = r.json()
    if isinstance(data, list):
        return data[0] if data else text
    return str(data)


def translate_and_analyze(articles, tag):
    translated = []
    for i, art in enumerate(articles):
        try:
            eng = translate(art["title"])
            translated.append(eng)
            tprint(f"  [{tag}] {i+1}. {art['title']}")
            tprint(f"  [{tag}]    => {eng}")
        except Exception as e:
            tprint(f"  [{tag}] translate error: {e}")
            translated.append(art["title"])

    # count up repeated words across all titles
    words = []
    for t in translated:
        words.extend(re.findall(r'[a-zA-Z]+', t.lower()))
    freq = Counter(words)
    repeated = {w: n for w, n in freq.items() if n > 2}

    if repeated:
        tprint(f"  [{tag}] repeated words:")
        for w, n in sorted(repeated.items(), key=lambda x: -x[1]):
            tprint(f"    {w}: {n}")
    else:
        tprint(f"  [{tag}] no repeated words (>2)")

    return translated, repeated


def run_one_browser(config):
    tag = config.get("bstack:options", {}).get("sessionName", "unknown")
    tprint(f"\n>> starting {tag}")

    driver = None
    try:
        # pick the right options class based on browser
        bname = config.get("browserName", "chrome").lower()
        if bname == "firefox":
            opts = webdriver.FirefoxOptions()
        elif bname == "safari":
            opts = webdriver.SafariOptions()
        else:
            opts = webdriver.ChromeOptions()

        if "browserVersion" in config:
            opts.browser_version = config["browserVersion"]
        if "bstack:options" in config:
            opts.set_capability("bstack:options", config["bstack:options"])

        driver = webdriver.Remote(command_executor=BS_HUB, options=opts, client_config=BS_CLIENT_CFG)
        driver.implicitly_wait(10)
        driver.set_page_load_timeout(30)

        articles = scrape_articles(driver, tag)
        save_images(articles, tag)
        translate_and_analyze(articles, tag)

        # tell browserstack the test passed
        driver.execute_script(
            'browserstack_executor: {"action": "setSessionStatus", '
            '"arguments": {"status": "passed", "reason": "done"}}'
        )
        tprint(f"<< {tag} done - {len(articles)} articles scraped")
        return {"session": tag, "status": "passed", "count": len(articles)}

    except Exception as e:
        tprint(f"!! {tag} failed - {e}")
        if driver:
            try:
                driver.execute_script(
                    'browserstack_executor: {"action": "setSessionStatus", '
                    f'"arguments": {{"status": "failed", "reason": "{str(e)[:200]}"}}}}'
                )
            except:
                pass
        return {"session": tag, "status": "failed", "error": str(e)}
    finally:
        if driver:
            driver.quit()


def main():
    print("="*60)
    print("  El Pais Scraper - BrowserStack (5 browsers)")
    print("="*60)

    results = []
    # run all 5 browsers in parallel
    with ThreadPoolExecutor(max_workers=5) as pool:
        futures = {pool.submit(run_one_browser, cfg): cfg for cfg in BROWSERS}
        for f in as_completed(futures):
            results.append(f.result())

    # summary
    print("\n" + "="*60)
    print("  RESULTS")
    print("="*60)
    for r in results:
        status = "PASS" if r["status"] == "passed" else "FAIL"
        print(f"  [{status}] {r['session']}")
        if "error" in r:
            print(f"         {r['error'][:80]}")

    passed = sum(1 for r in results if r["status"] == "passed")
    print(f"\n  {passed}/{len(results)} passed\n")


if __name__ == "__main__":
    main()
