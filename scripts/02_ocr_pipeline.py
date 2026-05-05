#!/usr/bin/env python3
"""
02_ocr_pipeline.py — batch OCR every PDF in corpus/ that lacks a text layer.

Strategy:
  1. Walk corpus/ recursively, find every .pdf
  2. Check for existing text layer (pymupdf get_text > threshold)
  3. If missing/poor, run ocrmypdf with optimized flags for legal docs
  4. Write OCR'd PDF to corpus/ (in-place via --output), log manifest

Respects existing .ocr-done sentinel files for idempotent reruns.

Requires:
  sudo apt install -y ocrmypdf tesseract-ocr tesseract-ocr-eng unpaper ghostscript
  pip3 install --user pymupdf
"""

import argparse
import subprocess
import sys
import time
import hashlib
import json
import os
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime

WB = Path("/home/user/RAID/Development/Projects/portfolio/00-WORKBENCH/epstein/epstein-graph")
CORPUS = WB / "corpus"
LOG_PATH = WB / "logs/ocr-pipeline.log"
MANIFEST = WB / "manifest/ocr.jsonl"

TEXT_LAYER_MIN_CHARS = 200  # if pdf has <200 chars/page of text, treat as image-only


def log(msg):
    ts = datetime.now().isoformat(timespec="seconds")
    line = f"[{ts}] {msg}"
    print(line, flush=True)
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(LOG_PATH, "a") as f:
        f.write(line + "\n")


def needs_ocr(pdf_path):
    """Return True if PDF has no/weak text layer."""
    try:
        import pymupdf
    except ImportError:
        log("pymupdf not installed — assuming all PDFs need OCR")
        return True
    try:
        doc = pymupdf.open(pdf_path)
        total_chars = 0
        pages = len(doc)
        for p in doc:
            total_chars += len(p.get_text())
        doc.close()
        if pages == 0:
            return False
        return (total_chars / pages) < TEXT_LAYER_MIN_CHARS
    except Exception as e:
        log(f"  pymupdf error {pdf_path}: {e} — assuming OCR needed")
        return True


def run_ocr(pdf_path, dry_run=False):
    sentinel = pdf_path.with_suffix(pdf_path.suffix + ".ocr-done")
    if sentinel.exists():
        return pdf_path, "skip:sentinel"

    if not needs_ocr(pdf_path):
        sentinel.touch()
        return pdf_path, "skip:has_text"

    if dry_run:
        return pdf_path, "would_ocr"

    t0 = time.time()
    tmp = pdf_path.with_suffix(pdf_path.suffix + ".ocr.tmp.pdf")
    cmd = [
        "ocrmypdf",
        "--skip-text",          # add text-layer only where missing
        "--deskew",
        "--clean-final",
        "--optimize", "1",
        "--jobs", "2",
        "--language", "eng",
        "--output-type", "pdf",
        "--quiet",
        str(pdf_path),
        str(tmp),
    ]
    try:
        subprocess.run(cmd, check=True, timeout=1800, capture_output=True)
        tmp.replace(pdf_path)
        elapsed = time.time() - t0
        sentinel.touch()
        return pdf_path, f"ok:{elapsed:.1f}s"
    except subprocess.CalledProcessError as e:
        tmp.unlink(missing_ok=True)
        err = (e.stderr or b"").decode("utf-8", errors="replace")[:500]
        return pdf_path, f"fail:{err}"
    except subprocess.TimeoutExpired:
        tmp.unlink(missing_ok=True)
        return pdf_path, "fail:timeout"


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def append_manifest(entry):
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    with open(MANIFEST, "a") as f:
        f.write(json.dumps(entry) + "\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(CORPUS))
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--limit", type=int, default=0, help="max files to process (0 = all)")
    args = ap.parse_args()

    root = Path(args.root)
    if not root.exists():
        log(f"root {root} does not exist; run 01_unpack_corpus.sh first")
        sys.exit(1)

    log(f"scanning {root} for PDFs...")
    pdfs = sorted(root.rglob("*.pdf"))
    if args.limit:
        pdfs = pdfs[: args.limit]
    log(f"found {len(pdfs)} PDFs")

    ok = skip = fail = 0
    with ProcessPoolExecutor(max_workers=args.workers) as ex:
        futs = {ex.submit(run_ocr, p, args.dry_run): p for p in pdfs}
        for i, fut in enumerate(as_completed(futs), 1):
            p = futs[fut]
            try:
                _, status = fut.result()
            except Exception as e:
                status = f"fail:exec:{e}"
            if status.startswith("ok"):
                ok += 1
            elif status.startswith("skip"):
                skip += 1
            else:
                fail += 1
            if i % 50 == 0:
                log(f"[{i}/{len(pdfs)}] ok={ok} skip={skip} fail={fail}")
            append_manifest({
                "path": str(p),
                "status": status,
                "at": datetime.now().isoformat(timespec="seconds"),
            })

    log(f"DONE total={len(pdfs)} ok={ok} skip={skip} fail={fail}")


if __name__ == "__main__":
    main()
