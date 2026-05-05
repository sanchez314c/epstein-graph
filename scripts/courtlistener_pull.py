#!/usr/bin/env python3
"""
CourtListener RECAP pull via /search/?type=r&q=docket_id:<id>.

Uses SEARCH endpoint (free tier permitted) since /recap-documents/ and
/docket-entries/ are 403 for new accounts. Each search result includes
recap_documents[] with filepath_local → https://storage.courtlistener.com/<filepath_local>
(public CDN, no auth needed for the PDFs themselves).
"""

import argparse
import hashlib
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

import requests

PROJ = Path("/home/user/RAID/Development/Projects/portfolio/00-WORKBENCH/epstein/epstein-graph")
API_BASE = "https://www.courtlistener.com/api/rest/v4"
STORAGE_BASE = "https://storage.courtlistener.com"
MANIFEST = PROJ / "manifest" / "sources.jsonl"
LOG_PATH = PROJ / "logs" / "courtlistener.log"

DOCKETS = {
    4355835: "giuffre-maxwell",
    66683865: "usvi-jpm",
    65894178: "doe-jpm",
    17318376: "us-maxwell-cr",
    66672526: "us-maxwell-appeal",
    15887848: "us-epstein-cr",
    66802439: "us-epstein-appeal",
    17317585: "us-maxwell-mj",
}

UA = "Mozilla/5.0 (X11; Linux x86_64; rv:120.0) Gecko/20100101 Firefox/120.0"
RATE = 0.8


def log(msg):
    ts = datetime.now().isoformat(timespec="seconds")
    print(f"[{ts}] {msg}", flush=True)
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(LOG_PATH, "a") as f:
        f.write(f"[{ts}] {msg}\n")


def get_session(token):
    s = requests.Session()
    s.headers["Authorization"] = f"Token {token}"
    s.headers["Accept"] = "application/json"
    s.headers["User-Agent"] = "EpsteinGraph/1.0 (research)"
    return s


def fetch_json(session, url):
    for attempt in range(4):
        r = session.get(url, timeout=90)
        if r.status_code == 429:
            wait = int(r.headers.get("Retry-After", 30))
            log(f"  429 sleeping {wait}s")
            time.sleep(wait)
            continue
        r.raise_for_status()
        time.sleep(RATE)
        return r.json()
    raise RuntimeError(f"retries exhausted: {url}")


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def download_pdf(session, url, dest):
    if dest.exists() and dest.stat().st_size > 0:
        return dest.stat().st_size, "skip"
    dest.parent.mkdir(parents=True, exist_ok=True)
    r = session.get(url, stream=True, timeout=300, headers={"User-Agent": UA})
    r.raise_for_status()
    total = 0
    with open(dest, "wb") as f:
        for chunk in r.iter_content(1 << 20):
            f.write(chunk)
            total += len(chunk)
    return total, "fetched"


def enumerate_docket_docs(session, docket_id):
    docs = []
    url = f"{API_BASE}/search/?type=r&q=docket_id:{docket_id}&page_size=100"
    while url:
        data = fetch_json(session, url)
        for result in data.get("results", []):
            for rd in result.get("recap_documents", []):
                if rd.get("is_available") and rd.get("filepath_local"):
                    docs.append({
                        "id": rd.get("id"),
                        "document_number": rd.get("document_number"),
                        "attachment_number": rd.get("attachment_number"),
                        "description": rd.get("description") or rd.get("short_description"),
                        "page_count": rd.get("page_count"),
                        "filepath_local": rd["filepath_local"],
                        "docket_entry_id": rd.get("docket_entry_id"),
                        "pacer_doc_id": rd.get("pacer_doc_id"),
                        "entry_date_filed": rd.get("entry_date_filed"),
                    })
        url = data.get("next")
    return docs


def pull_docket(session, docket_id, slug):
    log(f"=== docket {docket_id} ({slug}) ===")
    dest_dir = PROJ / "raw" / "courtlistener" / slug
    dest_dir.mkdir(parents=True, exist_ok=True)

    try:
        meta = fetch_json(session, f"{API_BASE}/dockets/{docket_id}/")
        (dest_dir / "docket_meta.json").write_text(json.dumps(meta, indent=2))
        log(f"  case: {meta.get('case_name')}")
    except Exception as e:
        log(f"  meta err: {e}")

    log(f"  enumerating via /search/?type=r&q=docket_id:{docket_id}")
    try:
        docs = enumerate_docket_docs(session, docket_id)
    except Exception as e:
        log(f"  enumerate err: {e}")
        return 0, 0, 1
    log(f"  found {len(docs)} recap documents")
    (dest_dir / "docket_index.json").write_text(json.dumps(docs, indent=2))

    fetched = skipped = failed = 0
    for i, d in enumerate(docs, 1):
        fpath = d["filepath_local"]
        url = f"{STORAGE_BASE}/{fpath}"
        fname = f"{d['document_number']}_{d.get('attachment_number') or 0}_{d['id']}.pdf"
        dest = dest_dir / "pdfs" / fname
        try:
            size, status = download_pdf(session, url, dest)
            if status == "skip":
                skipped += 1
            else:
                fetched += 1
                sha = sha256_file(dest)
                entry = {
                    "category": f"courtlistener/{slug}",
                    "url": url,
                    "path": str(dest),
                    "sha256": sha,
                    "bytes": size,
                    "cl_recap_id": d["id"],
                    "document_number": d["document_number"],
                    "attachment_number": d.get("attachment_number"),
                    "page_count": d.get("page_count"),
                    "description": d.get("description"),
                    "entry_date_filed": d.get("entry_date_filed"),
                    "pacer_doc_id": d.get("pacer_doc_id"),
                    "retrieved_at": datetime.now().isoformat(timespec="seconds"),
                }
                MANIFEST.parent.mkdir(parents=True, exist_ok=True)
                with open(MANIFEST, "a") as f:
                    f.write(json.dumps(entry) + "\n")
        except Exception as e:
            failed += 1
            log(f"    FAIL {url}: {e}")
        if i % 25 == 0:
            log(f"  [{i}/{len(docs)}] fetched={fetched} skip={skipped} fail={failed}")
        time.sleep(0.05)

    log(f"  DONE docket {docket_id}: total={len(docs)} fetched={fetched} skip={skipped} fail={failed}")
    return len(docs), fetched, failed


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dockets", nargs="*", type=int, default=list(DOCKETS.keys()))
    args = ap.parse_args()

    token = os.environ.get("CL_TOKEN", "").strip()
    if not token:
        sys.exit("set CL_TOKEN")

    session = get_session(token)
    log(f"pulling {len(args.dockets)} dockets")
    grand = fetched = failed = 0
    for did in args.dockets:
        slug = DOCKETS.get(did, f"docket-{did}")
        try:
            t, f, fl = pull_docket(session, did, slug)
            grand += t
            fetched += f
            failed += fl
        except Exception as e:
            log(f"DOCKET {did} FAILED: {e}")
    log(f"=== DONE grand={grand} fetched={fetched} failed={failed}")


if __name__ == "__main__":
    main()
