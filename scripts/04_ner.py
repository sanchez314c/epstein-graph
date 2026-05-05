#!/usr/bin/env python3
"""
04_ner.py — run NER over all chunk files with spaCy en_core_web_trf on GPU.

Design (v2 — GPU-batched):
  - ONE process holds the spaCy trf model on GPU (avoids multi-proc VRAM contention)
  - Large nlp.pipe batch (default 256) to saturate the 3090
  - Streams chunk files into one continuous pipe, writes NER jsonl per source file
  - Idempotent: skips files whose output already exists
  - CPU workers ONLY handle I/O (read/write) + enqueue text to the GPU pipe

Output: processed/ner/<doc_bucket>/<doc_id>.ner.jsonl
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

WB = Path("/home/user/RAID/Development/Projects/portfolio/00-WORKBENCH/epstein/epstein-graph")
CHUNKS = WB / "processed/chunks"
OUT = WB / "processed/ner"
LOG_PATH = WB / "logs/ner.log"

SPACY_MODEL = "en_core_web_trf"

INTERESTING_LABELS = {
    "PERSON", "ORG", "GPE", "LOC", "NORP", "DATE", "TIME",
    "MONEY", "PERCENT", "LAW", "EVENT", "FAC", "PRODUCT",
}


def log(msg):
    ts = datetime.now().isoformat(timespec="seconds")
    line = f"[{ts}] {msg}"
    print(line, flush=True)
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(LOG_PATH, "a") as f:
        f.write(line + "\n")


def load_nlp():
    import spacy
    if spacy.prefer_gpu():
        log("spaCy using GPU")
    else:
        log("spaCy using CPU (no GPU detected)")
    nlp = spacy.load(SPACY_MODEL, disable=["lemmatizer", "tagger", "parser",
                                            "attribute_ruler"])
    return nlp


def iter_chunk_files(root: Path, limit: int = 0):
    files = sorted(root.rglob("*.chunks.jsonl"))
    if limit:
        files = files[:limit]
    return files


def read_chunks(chunks_file: Path):
    """Yield chunk dicts from a .chunks.jsonl file."""
    with open(chunks_file) as f:
        for line in f:
            try:
                yield json.loads(line)
            except Exception:
                continue


def out_path_for(chunks_file: Path) -> Path:
    rel = chunks_file.relative_to(CHUNKS)
    return OUT / rel.with_name(rel.name.replace(".chunks.jsonl", ".ner.jsonl"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(CHUNKS))
    ap.add_argument("--batch-size", type=int, default=256,
                    help="spaCy nlp.pipe batch size (GPU-friendly)")
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    root = Path(args.root)
    all_files = iter_chunk_files(root, args.limit)
    log(f"NER over {len(all_files)} chunk files (before skip)")
    OUT.mkdir(parents=True, exist_ok=True)

    # Drop files that already have output (idempotent resume)
    pending = []
    skipped = 0
    for cf in all_files:
        op = out_path_for(cf)
        if op.exists():
            skipped += 1
        else:
            pending.append(cf)
    log(f"skipped (already done): {skipped}. remaining: {len(pending)}")

    if not pending:
        log("nothing to do")
        return

    nlp = load_nlp()
    log(f"spaCy pipeline: {[p for p,_ in nlp.pipeline]}")

    # Gather all texts with metadata
    start_ts = time.time()
    per_file_buffers: dict[Path, list[dict]] = {}
    flat_texts: list[str] = []
    flat_meta: list[tuple[Path, dict]] = []

    for cf in pending:
        chs = list(read_chunks(cf))
        per_file_buffers[cf] = []
        for ch in chs:
            flat_texts.append(ch.get("chunk_text", ""))
            flat_meta.append((cf, ch))

    total_chunks = len(flat_texts)
    log(f"loaded {total_chunks} chunks across {len(pending)} files; starting GPU pipe batch={args.batch_size}")

    ok = fail = 0
    total_ents = 0
    last_log = time.time()

    # Stream results, write per-file NER jsonl when last chunk of a file finishes
    seen_counts_per_file: dict[Path, int] = {cf: 0 for cf in pending}
    total_per_file: dict[Path, int] = {}
    for cf, ch in flat_meta:
        total_per_file[cf] = total_per_file.get(cf, 0) + 1

    try:
        for i, (doc, (cf, ch)) in enumerate(zip(
                nlp.pipe(flat_texts, batch_size=args.batch_size),
                flat_meta), 1):
            buf = per_file_buffers[cf]
            for ent in doc.ents:
                if ent.label_ not in INTERESTING_LABELS:
                    continue
                buf.append({
                    "doc_id": ch["doc_id"],
                    "doc_bucket": ch["doc_bucket"],
                    "page_number": ch.get("page_number"),
                    "chunk_char_start": ch.get("char_start_in_page"),
                    "chunk_char_end": ch.get("char_end_in_page"),
                    "ent_text": ent.text,
                    "ent_label": ent.label_,
                    "ent_char_start_in_chunk": ent.start_char,
                    "ent_char_end_in_chunk": ent.end_char,
                    "ent_page_start": (ch.get("char_start_in_page") or 0) + ent.start_char,
                    "ent_page_end": (ch.get("char_start_in_page") or 0) + ent.end_char,
                    "model": SPACY_MODEL,
                    "doc_sha256": ch.get("doc_sha256"),
                })
            total_ents += len(doc.ents)

            seen_counts_per_file[cf] += 1
            if seen_counts_per_file[cf] >= total_per_file[cf]:
                op = out_path_for(cf)
                op.parent.mkdir(parents=True, exist_ok=True)
                try:
                    with open(op, "w") as fout:
                        for rec in per_file_buffers[cf]:
                            fout.write(json.dumps(rec) + "\n")
                    ok += 1
                except Exception as e:
                    fail += 1
                    log(f"  FAIL write {op}: {e}")
                per_file_buffers.pop(cf, None)

            # progress
            now = time.time()
            if now - last_log >= 15 or i == total_chunks:
                elapsed = now - start_ts
                rate = i / max(elapsed, 1e-6)
                eta = (total_chunks - i) / max(rate, 1e-6) / 60
                log(f"[{i}/{total_chunks}] files_ok={ok} files_fail={fail} "
                    f"ents={total_ents} rate={rate:.1f} chunk/s eta={eta:.1f} min")
                last_log = now
    except KeyboardInterrupt:
        log("interrupted; flushing in-progress buffers")

    log(f"DONE files_pending={len(pending)} ok={ok} fail={fail} total_ents={total_ents}")


if __name__ == "__main__":
    main()
