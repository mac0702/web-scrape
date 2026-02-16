# El País Opinion Scraper

Scrapes the top 5 opinion articles from [El País](https://elpais.com/opinion/), downloads cover images, translates titles from Spanish to English, and analyzes word frequency across translated titles.

Includes a BrowserStack runner to execute the scraper in parallel across 5 different browsers (Chrome, Firefox, Safari, Samsung Galaxy S23, iPhone 15).

## Prerequisites

- Python 3.8+
- Google Chrome installed (for local runs)
- [ChromeDriver](https://chromedriver.chromium.org/) matching your Chrome version (or managed automatically by Selenium 4+)

## Setup

1. **Clone the repo**
   ```bash
   git clone <repo-url>
   cd web-scrape
   ```

2. **Create a virtual environment** (recommended)
   ```bash
   python -m venv venv
   # Windows
   venv\Scripts\activate
   # macOS / Linux
   source venv/bin/activate
   ```

3. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

4. **Create a `.env` file** in the project root with the required API keys:
   ```
   RAPID_API_KEY=your_rapidapi_key_here
   ```
   Get a key from the [Rapid Translate API on RapidAPI](https://rapidapi.com/sibaridev/api/rapid-translate-multi-traduction).

   If you plan to use the BrowserStack runner, also add:
   ```
   BROWSERSTACK_USERNAME=your_username
   BROWSERSTACK_ACCESS_KEY=your_access_key
   ```

## Usage

### Local run (Chrome)

```bash
python scrape_elpais.py
```

This will:
1. Open the El País opinion page in Chrome.
2. Scrape the first 5 opinion articles (title, body text, cover image URL).
3. Download cover images to `article_images/`.
4. Translate all titles from Spanish to English using the Rapid Translate API.
5. Print any words that appear 3+ times across the translated titles.

### BrowserStack run (5 browsers in parallel)

```bash
python browserstack_runner.py
```

Runs the same scraping workflow concurrently on Chrome (Win 11), Firefox (Win 11), Safari (macOS Sonoma), Chrome (Galaxy S23), and Safari (iPhone 15) via BrowserStack Automate. Images are saved under `article_images/<session_name>/`.

## Project Structure

```
scrape_elpais.py        # Main scraper — runs locally with Chrome
browserstack_runner.py  # Cross-browser runner via BrowserStack
requirements.txt        # Python dependencies
.env                    # API keys (not committed)
article_images/         # Downloaded cover images (created at runtime)
```
