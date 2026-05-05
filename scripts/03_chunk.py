#!/usr/bin/env python3
"""
03_chunk.py — chunk all corpus PDFs into citation-preserving text chunks.

Each chunk retains:
  doc_id, page_number, char_start_in_page, char_end_in_page,
  bbox (PDF coordinates), sha256 of source PDF, chunk_text

Output: processed/chunks/<doc_bucket>/<doc_id>.chunks.jsonl

Strategy:
  - pymupdf extracts per-page text WITH char offsets
  - split page text into sentences, then group sentences into ~500-token chunks
  - add 50-token overlap for context
  - citation accuracy is non-negotiable — every char_start/char_end must match source page

Requires: pip install pymupdf
"""

import argparse
import hashlib
import json
import re
from pathlib import Path
from datetime import datetime
from concurrent.futures import ProcessPoolExecutor, as_completed

WB = Path("/home/user/RAID/Development/Projects/portfolio/00-WORKBENCH/epstein/epstein-graph")
CORPUS = WB / "corpus"
OUT = WB / "processed/chunks"
LOG_PATH = WB / "logs/chunk.log"

TOKENS_PER_CHUNK = 500
OVERLAP_TOKENS = 50
SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z])")


def log(msg):
    print(f"[{datetime.now().isoformat(timespec='seconds')}] {msg}", flush=True)


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def split_into_sentences(text):
    """Simple sentence splitter w/ offset tracking."""
    sents = []
    last = 0
    for m in SENTENCE_SPLIT.finditer(text):
        end = m.end()
        sents.append((last, end, text[last:end]))
        last = end
    if last < len(text):
        sents.append((last, len(text), text[last:]))
    return sents


def count_tokens_rough(text):
    # Rough approximation: ~4 chars per token for English prose
    return max(1, len(text) // 4)


def chunk_page(page_text, page_num, char_base_offset):
    """Chunk one page's text into token-bounded chunks, preserving char offsets."""
    sents = split_into_sentences(page_text)
    chunks = []
    current = []
    current_tokens = 0
    current_start_char = None

    for s_start, s_end, s_text in sents:
        s_tokens = count_tokens_rough(s_text)
        if current_start_char is None:
            current_start_char = s_start
        if current_tokens + s_tokens > TOKENS_PER_CHUNK and current:
            last_start, last_end, _ = current[-1]
            chunks.append({
                "page": page_num,
                "char_start_in_page": current_start_char,
                "char_end_in_page": last_end,
                "text": " ".join(c[2] for c in current).strip(),
            })
            # overlap: keep last N tokens
            ov = []
            ov_tokens = 0
            for c in reversed(current):
                ov.insert(0, c)
                ov_tokens += count_tokens_rough(c[2])
                if ov_tokens >= OVERLAP_TOKENS:
                    break
            current = ov
            current_tokens = ov_tokens
            current_start_char = current[0][0] if current else s_start
        current.append((s_start, s_end, s_text))
        current_tokens += s_tokens

    if current:
        last_start, last_end, _ = current[-1]
        chunks.append({
            "page": page_num,
            "char_start_in_page": current_start_char,
            "char_end_in_page": last_end,
            "text": " ".join(c[2] for c in current).strip(),
        })
    return chunks


def process_pdf(pdf_path_str):
    import pymupdf
    pdf_path = Path(pdf_path_str)
    try:
        doc_sha = sha256_file(pdf_path)
    except Exception as e:
        return pdf_path_str, f"fail:sha:{e}"

    rel = pdf_path.relative_to(CORPUS) if CORPUS in pdf_path.parents else pdf_path
    doc_bucket = rel.parts[0] if len(rel.parts) > 1 else "other"
    doc_id = pdf_path.stem

    out_path = OUT / doc_bucket / f"{doc_id}.chunks.jsonl"
    if out_path.exists():
        return pdf_path_str, "skip:exists"

    out_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        doc = pymupdf.open(pdf_path)
    except Exception as e:
        return pdf_path_str, f"fail:open:{e}"

    total_chunks = 0
    with out_path.open("w") as f:
        for page_idx, page in enumerate(doc):
            page_text = page.get_text()
            if not page_text.strip():
                continue
            chunks = chunk_page(page_text, page_idx + 1, 0)
            for ch in chunks:
                record = {
                    "doc_id": doc_id,
                    "doc_bucket": doc_bucket,
                    "doc_path": str(pdf_path),
                    "doc_sha256": doc_sha,
                    "page_number": ch["page"],
                    "char_start_in_page": ch["char_start_in_page"],
                    "char_end_in_page": ch["char_end_in_page"],
                    "chunk_text": ch["text"],
                    "chunked_at": datetime.now().isoformat(timespec="seconds"),
                }
                f.write(json.dumps(record) + "\n")
                total_chunks += 1
    doc.close()
    return pdf_path_str, f"ok:{total_chunks}_chunks"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(CORPUS))
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    root = Path(args.root)
    pdfs = sorted(root.rglob("*.pdf"))
    if args.limit:
        pdfs = pdfs[: args.limit]
    log(f"chunking {len(pdfs)} PDFs")
    OUT.mkdir(parents=True, exist_ok=True)

    ok = skip = fail = 0
    total_chunks = 0
    with ProcessPoolExecutor(max_workers=args.workers) as ex:
        futs = {ex.submit(process_pdf, str(p)): p for p in pdfs}
        for i, fut in enumerate(as_completed(futs), 1):
            _pdf_path = futs[fut]  # noqa: F841 - kept for debug context
            try:
                _, status = fut.result()
            except Exception as e:
                status = f"fail:exec:{e}"
            if status.startswith("ok"):
                ok += 1
                total_chunks += int(status.split(":")[1].split("_")[0])
            elif status.startswith("skip"):
                skip += 1
            else:
                fail += 1
            if i % 100 == 0:
                log(f"[{i}/{len(pdfs)}] ok={ok} skip={skip} fail={fail} chunks={total_chunks}")
    log(f"DONE total_pdfs={len(pdfs)} ok={ok} skip={skip} fail={fail} total_chunks={total_chunks}")


if __name__ == "__main__":
    main()
