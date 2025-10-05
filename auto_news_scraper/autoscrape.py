#!/usr/bin/env python3
import argparse, sys, time, json, csv, os, re
from pathlib import Path
from datetime import datetime, timedelta, timezone
import logging

import pandas as pd
import requests
from requests.adapters import HTTPAdapter, Retry
from bs4 import BeautifulSoup
import yaml
import feedparser
import dateparser
from urllib.parse import urljoin, urlparse
from urllib import robotparser
from html import escape

LOG = logging.getLogger("autoscrape")

def session_with_retries():
    s = requests.Session()
    retries = Retry(total=3, backoff_factor=0.5, status_forcelist=[429, 500, 502, 503, 504])
    s.mount("http://", HTTPAdapter(max_retries=retries))
    s.mount("https://", HTTPAdapter(max_retries=retries))
    s.headers.update({
        "User-Agent": "AutoNewsScraper/1.0 (+respect-robots; contact=you@example.com)"
    })
    return s

def can_fetch(url, user_agent="AutoNewsScraper"):
    parsed = urlparse(url)
    base = f"{parsed.scheme}://{parsed.netloc}"
    robots_url = urljoin(base, "/robots.txt")
    rp = robotparser.RobotFileParser()
    try:
        rp.set_url(robots_url)
        rp.read()
        return rp.can_fetch(user_agent, url)
    except Exception:
        # If robots cannot be fetched, be conservative and allow only RSS and listing pages,
        # but we'll still proceed to avoid false negatives. You may tighten this if desired.
        return True

def parse_time(text_or_attr):
    if not text_or_attr:
        return None
    dt = dateparser.parse(text_or_attr)
    if dt:
        if not dt.tzinfo:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    return None

def within_window(dt, start_time, end_time=None):
    if not dt:
        return True  # Keep unknown times; you can change to False to drop
    if end_time:
        return start_time <= dt < end_time
    return dt >= start_time

def load_config(path: Path):
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)

def scrape_rss(sess, site_key, cfg, start_time, end_time=None):
    out = []
    for feed_url in cfg.get("rss_urls", []):
        try:
            fp = feedparser.parse(feed_url)
            for e in fp.entries:
                title = getattr(e, "title", "").strip()
                link = getattr(e, "link", "").strip()
                ts = getattr(e, "published", None) or getattr(e, "updated", None)
                dt = parse_time(ts)
                if within_window(dt, start_time, end_time):
                    out.append({
                        "site": site_key,
                        "source_type": "rss",
                        "title": title,
                        "link": link,
                        "published": dt.isoformat() if dt else None,
                        "raw_time": ts,
                        "feed_url": feed_url,
                    })
        except Exception as ex:
            LOG.warning("RSS fail %s: %s", feed_url, ex)
    return out

def scrape_html(sess, site_key, cfg, start_time, end_time=None, delay=1.2):
    out = []
    for url in cfg.get("start_urls", []):
        if not can_fetch(url):
            LOG.info("Disallowed by robots.txt: %s", url)
            continue
        try:
            r = sess.get(url, timeout=20)
            r.raise_for_status()
            time.sleep(delay)
            soup = BeautifulSoup(r.text, "html.parser")
            items = soup.select(cfg.get("item_selector", ""))
            for it in items:
                t_el = it.select_one(cfg.get("title_selector", ""))
                l_el = it.select_one(cfg.get("link_selector", ""))
                title = t_el.get_text(strip=True) if t_el else None
                link = urljoin(url, l_el.get("href")) if l_el and l_el.has_attr("href") else None
                ts_el = it.select_one(cfg.get("time_selector", ""))
                ts_val = None
                if ts_el:
                    time_attr = cfg.get("time_attr")
                    if time_attr and ts_el.has_attr(time_attr):
                        ts_val = ts_el.get(time_attr)
                    else:
                        ts_val = ts_el.get_text(strip=True)
                dt = parse_time(ts_val)
                if within_window(dt, start_time, end_time):
                    out.append({
                        "site": site_key,
                        "source_type": "html",
                        "title": title,
                        "link": link,
                        "published": dt.isoformat() if dt else None,
                        "raw_time": ts_val,
                        "listing_url": url,
                    })
        except Exception as ex:
            LOG.warning("HTML fail %s: %s", url, ex)
    return out


def write_outputs(rows, outdir: Path):
    outdir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M")
    jsonl_path = outdir / f"auto_news_{stamp}.jsonl"
    csv_path = outdir / f"auto_news_{stamp}.csv"
    with open(jsonl_path,"w",encoding="utf-8") as jf:
        for r in rows:
            jf.write(json.dumps(r, ensure_ascii=False) + "\n")

    # Use pandas to write the CSV
    df = pd.DataFrame(rows)
    df.to_csv(csv_path, index=False)

    return str(jsonl_path), str(csv_path)

def write_html_report(rows, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    rows_sorted = sorted(rows, key=lambda r: (r.get('published') or '', r.get('site') or ''), reverse=True)
    def row_html(r):
        t = escape(r.get('title') or '')
        l = escape(r.get('link') or '#')
        s = escape(r.get('site') or '')
        p = escape(r.get('published') or '')
        return f"<tr><td>{p}</td><td>{s}</td><td><a href='{l}' target='_blank' rel='noopener'>{t}</a></td></tr>"
    body = "\n".join(row_html(r) for r in rows_sorted)
    html = f"""
<!doctype html><html><head>
<meta charset='utf-8'/>
<title>Auto News Report</title>
<style>body{{font-family:sans-serif}} table{{border-collapse:collapse;width:100%}} th,td{{border:1px solid #ddd;padding:8px}} th{{background:#f4f4f4}}</style>
</head><body>
<h1>Auto News Report</h1>
<p>Total items: {len(rows_sorted)}</p>
<table>
<thead><tr><th>Published</th><th>Site</th><th>Title</th></tr></thead>
<tbody>
{body}
</tbody>
</table>
</body></html>
"""
    path.write_text(html, encoding='utf-8')

def main():
    parser = argparse.ArgumentParser(description="Scrape auto news (RSS-first, respectful).")
    timegrp = parser.add_mutually_exclusive_group()
    timegrp.add_argument("--hours", type=int, help="Only keep items within the last N hours", default=24)
    timegrp.add_argument("--days", type=int, help="Only keep items within the last N days")
    timegrp.add_argument("--today", action="store_true", help="Set time window to today.")
    timegrp.add_argument("--yesterday", action="store_true", help="Set time window to yesterday.")
    timegrp.add_argument("--week", action="store_true", help="Set time window to the last 7 days.")

    parser.add_argument("--preset", choices=["international", "vietnam"], help="Limit to a preset group of sites")
    parser.add_argument("--site", help="Comma-separated site keys to include (overrides preset)")
    parser.add_argument("--query", help="Regex to filter titles (case-insensitive)")
    parser.add_argument("--max-per-site", type=int, default=0, help="Limit items per site after filters (0=off)")

    parser.add_argument("--config", default="config.yaml", help="Path to config.yaml")
    parser.add_argument("--outdir", default="out", help="Output directory")
    parser.add_argument("--html", help="Output HTML report path")
    parser.add_argument("--log", help="Log file path")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()

    if args.log:
        logging.basicConfig(filename=args.log, level=logging.DEBUG if args.verbose else logging.INFO, format="%(asctime)s %(levelname)s: %(message)s")
    else:
        logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO, format="%(levelname)s: %(message)s")

    cfg = load_config(Path(args.config))

    # Time window logic
    now = datetime.now(timezone.utc)
    start_time, end_time = None, None

    if args.today:
        start_time = now.replace(hour=0, minute=0, second=0, microsecond=0)
    elif args.yesterday:
        end_time = now.replace(hour=0, minute=0, second=0, microsecond=0)
        start_time = end_time - timedelta(days=1)
    elif args.week:
        start_time = now - timedelta(days=7)
    elif args.days:
        start_time = now - timedelta(days=args.days)
    else: # default to --hours
        start_time = now - timedelta(hours=args.hours)

    sess = session_with_retries()

    # Determine which sites to use
    sites = cfg["sites"]
    if args.site:
        allowed = {s.strip() for s in args.site.split(',') if s.strip()}
    elif args.preset:
        allowed = set(cfg["presets"][args.preset])
    else:
        allowed = {k for k,v in sites.items() if v.get("enabled", False)}

    rows = []
    for key, scfg in sites.items():
        if key not in allowed:
            continue
        if not scfg.get("enabled", False):
            continue
        LOG.info("Scraping %s (%s)", key, scfg.get("type"))
        if scfg.get("type") == "rss":
            rows.extend(scrape_rss(sess, key, scfg, start_time, end_time))
        else:
            rows.extend(scrape_html(sess, key, scfg, start_time, end_time))

    if args.query:
        rx = re.compile(args.query, re.I)
        rows = [r for r in rows if r.get("title") and rx.search(r["title"])]

    if args.max_per_site and args.max_per_site > 0:
        from collections import defaultdict
        grouped = defaultdict(list)
        # Sort by published date to keep the most recent
        for r in sorted(rows, key=lambda x: x.get("published") or "", reverse=True):
            grouped[r["site"]].append(r)

        limited_rows = []
        for site, items in grouped.items():
            limited_rows.extend(items[:args.max_per_site])
        rows = limited_rows

    if not rows:
        LOG.warning("No items collected. Try increasing --hours/--days or enable more sites.")

    jsonl_path, csv_path = write_outputs(rows, Path(args.outdir))
    print(f"Saved: {jsonl_path}")
    print(f"Saved: {csv_path}")

    if args.html:
        write_html_report(rows, Path(args.html))
        print(f"Saved: {args.html}")


if __name__ == "__main__":
    main()