# Auto News Scraper (Respectful, RSS-first)

This toolkit helps you **collect recent headlines** from top automotive sites (international and Vietnamese). It is designed to be respectful, efficient, and flexible.

**Design goals**
- **RSS-first**: Prioritizes stable and permitted RSS feeds.
- **HTML Fallback**: Scrapes basic info (headline, link) from HTML listing pages if RSS is unavailable.
- **Respectful**: Obeys `robots.txt`, uses polite rate limiting, and includes a clear User-Agent.
- **No funny business**: Does not bypass paywalls, require logins, or harvest personal data.
- **Flexible Output**: Exports to JSONL, CSV, and a clean, single-file HTML report.

> ⚠️ **Run Locally**: This script is intended to be run on your own machine, as this environment does not have internet access.

## Quick Start

1.  **Set up the environment:**
    ```bash
    cd auto_news_scraper
    python -m venv .venv
    # Activate the environment
    # Windows: .venv\Scripts\activate
    # macOS/Linux: . .venv/bin/activate
    pip install -r requirements.txt
    ```

2.  **Run a basic scrape:**
    ```bash
    # Scrape news from the last 24 hours from all enabled sites
    python autoscrape.py --hours 24
    ```
    Your results will be saved in the `out/` directory as `auto_news_YYYYMMDD_HHMM.jsonl` and `.csv`.

## Advanced Usage

You can customize your scraping with command-line arguments for powerful filtering and output control.

### Filtering by Keyword

Use the `--query` argument to filter article titles for specific keywords using a case-insensitive regular expression.

```bash
# Find all articles mentioning "EV", "battery", or "VinFast" in the last 3 days
python autoscrape.py --days 3 --query "EV|battery|VinFast"
```

### Selecting Specific Sites

Focus your search on specific sites using presets or by providing a custom list.

```bash
# Scrape only from international sites (using the "international" preset)
python autoscrape.py --days 7 --preset international

# Scrape only from Vietnamese sites
python autoscrape.py --hours 48 --preset vietnam

# Scrape only from Motor1 and Autopro
python autoscrape.py --hours 12 --site motor1,autopro
```

### Controlling Output and Logging

You can limit the number of articles per site and save a detailed log file.

```bash
# Get the 5 most recent articles from each international site
python autoscrape.py --preset international --max-per-site 5

# Save a detailed log of the scraping process to a file
python autoscrape.py --today --log scrape.log
```

### Generating an HTML Report

Create a clean, sortable HTML report for easy viewing in your browser using the `--html` flag.

```bash
# Scrape and generate an HTML report
python autoscrape.py --days 1 --query "SUV" --html report.html
```

### Using Time Presets

Use convenient presets for common time windows.

```bash
# Scrape news published today
python autoscrape.py --today

# Scrape news published yesterday
python autoscrape.py --yesterday

# Scrape news from the last week
python autoscrape.py --week
```

## Configuration (`config.yaml`)

You can manage the list of scraped sites by editing `config.yaml`:
-   `enabled: true/false`: Toggle a site on or off.
-   `type: rss` or `html`: Define the scraping method.
-   `rss_urls`: A list of RSS feeds for a site.
-   `start_urls`: A list of HTML pages to scrape if RSS is not available.
-   `item_selector`, `title_selector`, etc.: CSS selectors for HTML scraping.

## Legal & Ethical Considerations

-   Always respect the Terms of Service of the websites you scrape.
-   This script is intended for personal use for news aggregation and analysis.
-   For any commercial use of the content, ensure you have the appropriate licenses from the content owners.