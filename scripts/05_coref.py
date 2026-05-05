#!/usr/bin/env python3
"""
05_coref.py — run coreference resolution over chunks to bind pronouns/descriptions to entities.

Uses fastcoref (Huggingface transformers backend) which is much faster than AllenNLP
and comparable quality. Output: per-chunk mention clusters w/ canonical tokens.

Output: processed/coref/<doc_bucket>/<doc_id>.coref.jsonl
Each line: {doc_id, page, chunk_char_start, clusters: [[mention1, mention2, ...]]}
"""

import argparse
import json
import os
from pathlib import Path
from datetime import datetime

WB = Path("/home/user/RAID/Development/Projects/portfolio/00-WORKBENCH/epstein/epstein-graph")
CHUNKS = WB / "processed/chunks"
OUT = WB / "processed/coref"
LOG_PATH = WB / "logs/coref.log"


def log(msg):
    ts = datetime.now().isoformat(timespec="seconds")
    print(f"[{ts}] {msg}", flush=True)
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(LOG_PATH, "a") as f:
        f.write(f"[{ts}] {msg}\n")


_model = None
def get_model():
    global _model
    if _model is None:
        from fastcoref import FCoref
        _model = FCoref(device="cuda" if os.environ.get("USE_CUDA", "1") == "1" else "cpu")
    return _model


def process_chunk_file(chunks_file):
    chunks_file = Path(chunks_file)
    rel = chunks_file.relative_to(CHUNKS)
    out_file = OUT / rel.with_name(rel.name.replace(".chunks.jsonl", ".coref.jsonl"))
    if out_file.exists():
        return str(chunks_file), "skip"
    out_file.parent.mkdir(parents=True, exist_ok=True)

    model = get_model()

    texts = []
    metas = []
    for line in chunks_file.open():
        try:
            ch = json.loads(line)
        except Exception:
            continue
        texts.append(ch["chunk_text"])
        metas.append(ch)

    if not texts:
        out_file.touch()
        return str(chunks_file), "empty"

    preds = model.predict(texts=texts, max_tokens_in_batch=10000)
    total_clusters = 0
    with out_file.open("w") as f:
        for ch, pred in zip(metas, preds):
            clusters = pred.get_clusters() if hasattr(pred, "get_clusters") else []
            rec = {
                "doc_id": ch["doc_id"],
                "doc_bucket": ch["doc_bucket"],
                "page_number": ch["page_number"],
                "chunk_char_start": ch["char_start_in_page"],
                "chunk_char_end": ch["char_end_in_page"],
                "clusters": clusters,
                "model": "fastcoref:FCoref",
            }
            f.write(json.dumps(rec) + "\n")
            total_clusters += len(clusters)
    return str(chunks_file), f"ok:{total_clusters}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(CHUNKS))
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    chunks_files = sorted(Path(args.root).rglob("*.chunks.jsonl"))
    if args.limit:
        chunks_files = chunks_files[: args.limit]
    log(f"coref over {len(chunks_files)} chunk files")
    OUT.mkdir(parents=True, exist_ok=True)

    ok = skip = fail = 0
    total = 0
    for i, p in enumerate(chunks_files, 1):
        try:
            _, status = process_chunk_file(p)
            if status.startswith("ok"):
                ok += 1
                total += int(status.split(":")[1])
            elif status in ("skip", "empty"):
                skip += 1
        except Exception as e:
            fail += 1
            log(f"  FAIL {p}: {e}")
        if i % 25 == 0:
            log(f"[{i}/{len(chunks_files)}] ok={ok} skip={skip} fail={fail} clusters={total}")
    log(f"DONE files={len(chunks_files)} ok={ok} skip={skip} fail={fail} total_clusters={total}")


if __name__ == "__main__":
    main()
