"""Discover .onion URLs via Ahmia (JS-rendered) for a list of keywords.

Writes one CSV per keyword: raw/tor/discovery/<keyword_slug>.csv
Columns: source, url, title, snippet

Run:
  sudo ip netns exec nord-ns sudo -u user \
    /path/to/.venv/bin/python scripts/tor/01_discover.py "epstein" "maxwell epstein" ...
"""
import asyncio
import csv
import re
import sys
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).parent))
from _tor_context import tor_browser

ROOT = Path("/home/user/RAID/Development/Projects/portfolio/00-WORKBENCH/epstein/epstein-graph")
OUT = ROOT / "raw" / "tor" / "discovery"
OUT.mkdir(parents=True, exist_ok=True)

DEFAULT_TERMS = [
    "epstein",
    "epstein flight logs",
    "epstein documents",
    "epstein files",
    "little saint james",
    "maxwell epstein",
    "jeffrey epstein leak",
    "epstein address book",
    "epstein emails",
    "epstein black book",
]


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


async def ahmia_search(ctx, query):
    """Render ahmia.fi results (JS required) and extract onion hits."""
    page = await ctx.new_page()
    try:
        await page.goto(f"https://ahmia.fi/search/?q={query}", wait_until="domcontentloaded", timeout=60000)
        # Ahmia reveals results in <li class="result"> after JS populates
        await page.wait_for_selector("li.result, ol#ahmiaResultsPage > li", timeout=30000, state="attached")
        hits = await page.evaluate("""() => {
            const items = document.querySelectorAll("li.result, ol#ahmiaResultsPage > li");
            return Array.from(items).map(li => {
                const h4 = li.querySelector("h4");
                const cite = li.querySelector("cite");
                const p = li.querySelector("p");
                return {
                    title: h4 ? h4.innerText.trim() : "",
                    url: cite ? cite.innerText.trim() : "",
                    snippet: p ? p.innerText.trim().slice(0,180) : ""
                };
            }).filter(x => x.url);
        }""")
    except Exception as e:
        print(f"    [!] ahmia {query!r}: {e}", file=sys.stderr)
        hits = []
    finally:
        await page.close()
    return hits


async def main(terms):
    async with tor_browser(js=True) as (_browser, ctx):
        for term in terms:
            out_path = OUT / f"{slug(term)}.csv"
            print(f"[*] {term!r}  ->  {out_path.name}")
            hits = await ahmia_search(ctx, term)
            print(f"    {len(hits)} hits")
            with out_path.open("w", newline="") as f:
                w = csv.writer(f)
                w.writerow(["source", "url", "title", "snippet"])
                for h in hits:
                    w.writerow(["ahmia", h["url"], h["title"], h["snippet"]])


if __name__ == "__main__":
    terms = sys.argv[1:] or DEFAULT_TERMS
    asyncio.run(main(terms))
