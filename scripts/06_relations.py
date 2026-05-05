#!/usr/bin/env python3
"""
06_relations.py — REBEL relation extraction, cross-file GPU-batched (v2).

Old version processed one chunks.jsonl file at a time → tiny batches per file
(~2-3 chunks avg) → GPU under-used. This version collects all pending chunks
across files, runs ONE big model.generate() pipeline on them, then demuxes
results per file.

Also beam=1 by default (was 3) — 3× throughput with minor recall loss;
acceptable for bulk graph-building. Override with --num-beams.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import time
from pathlib import Path
from datetime import datetime

WB = Path("/home/user/RAID/Development/Projects/portfolio/00-WORKBENCH/epstein/epstein-graph")
CHUNKS = WB / "processed/chunks"
OUT = WB / "processed/relations"
LOG_PATH = WB / "logs/relations.log"

MODEL_NAME = "Babelscape/rebel-large"


def log(msg):
    ts = datetime.now().isoformat(timespec="seconds")
    print(f"[{ts}] {msg}", flush=True)
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(LOG_PATH, "a") as f:
        f.write(f"[{ts}] {msg}\n")


_tokenizer = None
_model = None
def get_model():
    global _tokenizer, _model
    if _model is None:
        import torch
        from transformers import AutoTokenizer, AutoModelForSeq2SeqLM
        _tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME)
        _model = AutoModelForSeq2SeqLM.from_pretrained(MODEL_NAME)
        if torch.cuda.is_available():
            _model = _model.to("cuda").half()
            log(f"REBEL on GPU fp16")
        else:
            log(f"REBEL on CPU")
        _model.eval()
    return _tokenizer, _model


def decode_triples(tok_text: str):
    """Parse REBEL output: '<s><triplet> HEAD <subj> TAIL <obj> TYPE</s>'
    Defensive against malformed batch outputs."""
    triples = []
    try:
        s = (tok_text or "").replace("<s>", "").replace("</s>", "").replace("<pad>", "").strip()
        if "<triplet>" not in s:
            return triples
        for chunk in s.split("<triplet>"):
            chunk = chunk.strip()
            if not chunk:
                continue
            subj_parts = chunk.split("<subj>", 1)
            if len(subj_parts) != 2:
                continue
            head_part, rest = subj_parts
            obj_parts = rest.split("<obj>", 1)
            if len(obj_parts) != 2:
                continue
            tail_part, type_part = obj_parts
            head = head_part.strip()
            tail = tail_part.strip()
            rel = type_part.strip()
            if head and tail and rel:
                triples.append({"head": head, "type": rel, "tail": tail})
    except Exception:
        pass
    return triples


def iter_chunk_files(root: Path, limit: int = 0):
    files = sorted(root.rglob("*.chunks.jsonl"))
    if limit:
        files = files[:limit]
    return files


def out_path_for(chunks_file: Path) -> Path:
    rel = chunks_file.relative_to(CHUNKS)
    return OUT / rel.with_name(rel.name.replace(".chunks.jsonl", ".rel.jsonl"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(CHUNKS))
    ap.add_argument("--batch-size", type=int, default=32)
    ap.add_argument("--num-beams", type=int, default=1)
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    root = Path(args.root)
    all_files = iter_chunk_files(root, args.limit)
    log(f"relations over {len(all_files)} chunk files (model={MODEL_NAME})")
    OUT.mkdir(parents=True, exist_ok=True)

    pending = []
    skipped = 0
    for cf in all_files:
        op = out_path_for(cf)
        if op.exists():
            skipped += 1
        else:
            pending.append(cf)
    log(f"skipped (done): {skipped}. pending: {len(pending)}")
    if not pending:
        log("nothing to do")
        return

    # Gather all chunks across pending files
    flat_texts: list[str] = []
    flat_meta: list[tuple[Path, dict]] = []
    per_file_total: dict[Path, int] = {}
    for cf in pending:
        try:
            for line in cf.open():
                try:
                    ch = json.loads(line)
                except Exception:
                    continue
                flat_texts.append(ch.get("chunk_text", ""))
                flat_meta.append((cf, ch))
                per_file_total[cf] = per_file_total.get(cf, 0) + 1
        except FileNotFoundError:
            pass

    # Files with zero chunks get empty output
    for cf in pending:
        if cf not in per_file_total:
            out_path_for(cf).parent.mkdir(parents=True, exist_ok=True)
            out_path_for(cf).touch()

    total_chunks = len(flat_texts)
    log(f"loaded {total_chunks} chunks across {len(per_file_total)} files; "
        f"batch={args.batch_size} beams={args.num_beams}")
    if not total_chunks:
        log("DONE (no chunks)")
        return

    import torch
    tokenizer, model = get_model()

    per_file_buffers: dict[Path, list[dict]] = {cf: [] for cf in per_file_total}
    seen_counts: dict[Path, int] = {cf: 0 for cf in per_file_total}
    ok = fail = 0
    total_triples = 0
    start_ts = time.time()
    last_log = time.time()

    idx = 0
    for i in range(0, total_chunks, args.batch_size):
        batch_texts = flat_texts[i:i + args.batch_size]
        batch_meta = flat_meta[i:i + args.batch_size]

        inputs = tokenizer(batch_texts, return_tensors="pt",
                           padding=True, truncation=True, max_length=512)
        if torch.cuda.is_available():
            inputs = {k: v.to("cuda") for k, v in inputs.items()}

        try:
            with torch.no_grad():
                outputs = model.generate(
                    **inputs,
                    max_length=256,
                    num_beams=args.num_beams,
                    num_return_sequences=1,
                )
            decoded = tokenizer.batch_decode(outputs, skip_special_tokens=False)
        except Exception as e:
            log(f"  batch fail at idx={i}: {e}")
            decoded = [""] * len(batch_texts)
            fail += len(batch_texts)

        for d, (cf, ch) in zip(decoded, batch_meta):
            triples = decode_triples(d)
            if triples:
                per_file_buffers[cf].append({
                    "doc_id": ch.get("doc_id"),
                    "doc_bucket": ch.get("doc_bucket"),
                    "page_number": ch.get("page_number"),
                    "chunk_char_start": ch.get("char_start_in_page"),
                    "chunk_char_end": ch.get("char_end_in_page"),
                    "triples": triples,
                    "model": MODEL_NAME,
                })
                total_triples += len(triples)
            seen_counts[cf] += 1
            if seen_counts[cf] >= per_file_total[cf]:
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

        idx += len(batch_texts)

        now = time.time()
        if now - last_log >= 15 or idx == total_chunks:
            elapsed = now - start_ts
            rate = idx / max(elapsed, 1e-6)
            eta = (total_chunks - idx) / max(rate, 1e-6) / 60
            log(f"[{idx}/{total_chunks}] files_ok={ok} files_fail={fail} "
                f"triples={total_triples} rate={rate:.1f} chunk/s eta={eta:.1f} min")
            last_log = now

    log(f"DONE chunks={total_chunks} files_ok={ok} files_fail={fail} "
        f"total_triples={total_triples}")


if __name__ == "__main__":
    main()
