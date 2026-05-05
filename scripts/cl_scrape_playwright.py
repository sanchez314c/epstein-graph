#!/usr/bin/env python3
"""
Playwright-based CL docket scraper. Bypasses AWS WAF blocking curl.
Iterates paginated docket pages via Chromium (UA-spoofed), extracts all
storage.courtlistener.com/recap/*.pdf URLs, writes pdf_urls.txt per docket.

Then aria2c can bulk-fetch from the CDN (public, no WAF).
"""

import asyncio
import re
import json
from pathlib import Path
from datetime import datetime
from playwright.async_api import async_playwright

PROJ = Path("/home/user/RAID/Development/Projects/portfolio/00-WORKBENCH/epstein/epstein-graph")
LOG = PROJ / "logs" / "cl-scrape-playwright.log"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
STEALTH = (
    "Object.defineProperty(navigator, 'webdriver', { get: () => undefined });"
    "Object.defineProperty(navigator, 'plugins', { get: () => [1,2,3,4,5] });"
    "window.chrome = { runtime: {} };"
)

DOCKETS = {
    66683865: ("government-of-the-united-states-virgin-islands-v-jpmorgan-chase-bank-na", "usvi-jpm"),
    65894178: ("doe-1-v-jp-morgan-chase-co", "doe-jpm"),
    17318376: ("united-states-v-maxwell", "us-maxwell-cr"),
    66672526: ("united-states-v-maxwell", "us-maxwell-appeal"),
    15887848: ("united-states-v-epstein", "us-epstein-cr"),
    66802439: ("united-states-v-epstein", "us-epstein-appeal"),
    17317585: ("united-states-v-maxwell", "us-maxwell-mj"),
}


def log(m):
    t = datetime.now().isoformat(timespec="seconds")
    print(f"[{t}] {m}", flush=True)
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with open(LOG, "a") as f:
        f.write(f"[{t}] {m}\n")


def extract(html):
    urls = set()
    for m in re.finditer(r'(?:https?://)?storage\.courtlistener\.com/recap/[^\s"\'<>]+\.pdf', html):
        u = m.group(0)
        if not u.startswith("http"):
            u = "https://" + u
        urls.add(u)
    for m in re.finditer(r'(?<!storage\.courtlistener\.com)/recap/gov\.uscourts\.[a-z]+\.\d+[./][\w.\-/]+\.pdf', html):
        urls.add("https://storage.courtlistener.com" + m.group(0))
    return urls


async def scrape_docket(page, did, slug_url, slug_local):
    log(f"=== docket {did} ({slug_local}) ===")
    dest = PROJ / "raw" / "courtlistener" / slug_local
    dest.mkdir(parents=True, exist_ok=True)

    base = f"https://www.courtlistener.com/docket/{did}/{slug_url}/"
    await page.goto(base, wait_until="domcontentloaded", timeout=40000)
    await page.wait_for_timeout(2500)
    html = await page.content()
    if "ERROR" in (await page.title()):
        log(f"  WAF error page for {did}")
        return 0
    all_urls = set()
    all_urls |= extract(html)

    # Max page
    max_page = 1
    for m in re.finditer(r'[?&]page=(\d+)', html):
        n = int(m.group(1))
        if n > max_page:
            max_page = n
    log(f"  max_page={max_page}")

    for p in range(2, max_page + 1):
        url = f"{base}?page={p}"
        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=40000)
            await page.wait_for_timeout(1200)
            h = await page.content()
            new = extract(h)
            all_urls |= new
            if p % 3 == 0:
                log(f"  page {p}/{max_page}  total={len(all_urls)}")
        except Exception as e:
            log(f"  page {p} err: {e}")
        await page.wait_for_timeout(800)

    url_file = dest / "pdf_urls.txt"
    url_file.write_text("\n".join(sorted(all_urls)) + "\n")
    log(f"  DONE {slug_local}: {len(all_urls)} urls")
    return len(all_urls)


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(headless=True, args=[
            "--disable-blink-features=AutomationControlled",
            "--no-sandbox",
            "--window-size=1600,1000",
        ])
        c = await b.new_context(user_agent=UA, viewport={"width": 1600, "height": 1000}, locale="en-US")
        await c.add_init_script(STEALTH)
        page = await c.new_page()

        # Warm up via /register/ (we know that works)
        log("warming up via /")
        await page.goto("https://www.courtlistener.com/", wait_until="domcontentloaded")
        await page.wait_for_timeout(2000)

        total = 0
        for did, (slug_url, slug_local) in DOCKETS.items():
            try:
                n = await scrape_docket(page, did, slug_url, slug_local)
                total += n
            except Exception as e:
                log(f"DOCKET {did} FAILED: {e}")
        log(f"=== TOTAL URLS across 7 dockets: {total} ===")

        await b.close()


if __name__ == "__main__":
    asyncio.run(main())
