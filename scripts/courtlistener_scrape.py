#!/usr/bin/env python3
"""
CL docket HTML scraper — bypasses API endpoint restrictions.
Fetches public docket pages, paginates through all entries, extracts
every storage.courtlistener.com PDF URL, writes per-docket URL lists.

Then aria2c can pull them all in bulk.
"""

import re
import time
import json
import requests
from pathlib import Path
from datetime import datetime

PROJ = Path("/home/user/RAID/Development/Projects/portfolio/00-WORKBENCH/epstein/epstein-graph")
LOG = PROJ / "logs" / "cl-scrape.log"
UA = "Mozilla/5.0 (X11; Linux x86_64; rv:120.0) Gecko/20100101 Firefox/120.0"

DOCKETS = {
    4355835: ("giuffre-v-maxwell", "giuffre-maxwell"),
    66683865: ("government-of-the-united-states-virgin-islands-v-jpmorgan-chase-bank-na", "usvi-jpm"),
    65894178: ("doe-1-v-jp-morgan-chase-co", "doe-jpm"),
    17318376: ("united-states-v-maxwell", "us-maxwell-cr"),
    66672526: ("united-states-v-maxwell", "us-maxwell-appeal"),
    15887848: ("united-states-v-epstein", "us-epstein-cr"),
    66802439: ("united-states-v-epstein", "us-epstein-appeal"),
    17317585: ("united-states-v-maxwell", "us-maxwell-mj"),
}


def log(msg):
    ts = datetime.now().isoformat(timespec="seconds")
    print(f"[{ts}] {msg}", flush=True)
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with open(LOG, "a") as f:
        f.write(f"[{ts}] {msg}\n")


def fetch_page(session, url):
    r = session.get(url, timeout=60)
    r.raise_for_status()
    return r.text


def extract_pdfs(html):
    """Find all storage.courtlistener.com PDF URLs (any case / with or without https)."""
    urls = set()
    for m in re.finditer(r'(?:https?://)?storage\.courtlistener\.com/recap/[^\s"\'<>]+\.pdf', html):
        u = m.group(0)
        if not u.startswith("http"):
            u = "https://" + u
        urls.add(u)
    # also match /recap/... paths (relative) — prepend storage host
    for m in re.finditer(r'(?<!storage\.courtlistener\.com)/recap/gov\.uscourts\.[a-z]+\.\d+[./][\w.\-/]+\.pdf', html):
        urls.add("https://storage.courtlistener.com" + m.group(0))
    return urls


def discover_pages(session, docket_id, slug):
    """Fetch page 1, extract max page number from pagination links."""
    base = f"https://www.courtlistener.com/docket/{docket_id}/{slug}/"
    html = fetch_page(session, base)
    max_page = 1
    for m in re.finditer(r'[?&]page=(\d+)', html):
        n = int(m.group(1))
        if n > max_page:
            max_page = n
    return max_page, html


def scrape_docket(session, docket_id, slug_url, slug_local):
    log(f"=== docket {docket_id} ({slug_local}) ===")
    dest_dir = PROJ / "raw" / "courtlistener" / slug_local
    dest_dir.mkdir(parents=True, exist_ok=True)

    max_page, html1 = discover_pages(session, docket_id, slug_url)
    log(f"  max_page={max_page}")

    all_urls = set()
    all_urls |= extract_pdfs(html1)
    for p in range(2, max_page + 1):
        url = f"https://www.courtlistener.com/docket/{docket_id}/{slug_url}/?page={p}"
        try:
            html = fetch_page(session, url)
            new = extract_pdfs(html)
            all_urls |= new
            if p % 5 == 0:
                log(f"  page {p}/{max_page}  accumulated={len(all_urls)}")
            time.sleep(0.5)
        except Exception as e:
            log(f"  page {p} err: {e}")

    url_file = dest_dir / "pdf_urls.txt"
    url_file.write_text("\n".join(sorted(all_urls)) + "\n")
    log(f"  total unique PDF urls: {len(all_urls)} → {url_file}")
    return len(all_urls)


def main():
    session = requests.Session()
    session.headers["User-Agent"] = UA
    session.headers["Accept-Language"] = "en-US,en;q=0.9"
    # warm up
    session.get("https://www.courtlistener.com/", timeout=30)

    total = 0
    for did, (slug_url, slug_local) in DOCKETS.items():
        try:
            n = scrape_docket(session, did, slug_url, slug_local)
            total += n
        except Exception as e:
            log(f"DOCKET {did} FAILED: {e}")
    log(f"=== TOTAL UNIQUE URLS ACROSS ALL DOCKETS: {total} ===")

    # Combined URL list
    combined = PROJ / "raw" / "courtlistener" / "all_pdf_urls.txt"
    combined.write_text("")
    for _, (_, slug_local) in DOCKETS.items():
        f = PROJ / "raw" / "courtlistener" / slug_local / "pdf_urls.txt"
        if f.exists():
            with open(combined, "a") as out:
                out.write(f.read_text())
    log(f"combined: {combined}")


if __name__ == "__main__":
    main()
