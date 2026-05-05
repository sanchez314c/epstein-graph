"""Ingest 1.14M REBEL relation triples from processed/relations/*.rel.jsonl
into the edge + claim tables.

Strategy:
  1. Build name_to_uuid map from entity table (canonical_name + aliases → UUID)
  2. Walk every .rel.jsonl file, for each triple:
     - Look up head + tail in name_to_uuid (case-insensitive, with simple
       canonicalization: lowercase + strip punctuation)
     - If both resolve: insert edge (src, dst, edge_type=rel, derivation='direct_quote')
     - Also insert a claim tying back to source chunk
     - If one/both don't resolve: log as unresolved (skip)
  3. Dedupe edges before insert (same src,dst,type → sum weights)

Run:
  app_env/bin/python backend/migrations/004_ingest_triples.py
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
import uuid
from collections import defaultdict
from pathlib import Path

import psycopg2
from psycopg2.extras import execute_batch

ROOT = Path("/home/user/RAID/Development/Projects/portfolio/00-WORKBENCH/epstein/epstein-graph")
RELATIONS = ROOT / "processed/relations"

DSN = os.environ.get(
    "DATABASE_URL",
    "postgresql://epstein:epstein_local_dev_only@127.0.0.1:5432/epstein_files",
)


def canonical(name: str) -> str:
    """Lowercase + strip punctuation + collapse whitespace."""
    if not name:
        return ""
    s = re.sub(r"[^\w\s-]", "", name.lower()).strip()
    s = re.sub(r"\s+", " ", s)
    return s


def build_name_map(cur) -> dict[str, str]:
    """Load every entity name + alias → UUID. Returns {canonical_name: uuid_str}."""
    print("building name→uuid map...", file=sys.stderr)
    cur.execute("SELECT id, canonical_name, aliases FROM entity")
    name_to_uuid: dict[str, str] = {}
    dup = 0
    for row in cur:
        uid, cname, aliases = row
        key = canonical(cname)
        if key:
            if key in name_to_uuid:
                dup += 1
            else:
                name_to_uuid[key] = str(uid)
        for a in (aliases or []):
            k = canonical(a)
            if k and k not in name_to_uuid:
                name_to_uuid[k] = str(uid)
    print(f"  {len(name_to_uuid)} unique canonical keys ({dup} duplicates skipped)",
          file=sys.stderr)
    return name_to_uuid


def iter_triples():
    """Yield (head, rel_type, tail, source_meta) from all .rel.jsonl files."""
    total_files = 0
    for rel_file in RELATIONS.rglob("*.rel.jsonl"):
        total_files += 1
        if total_files % 10000 == 0:
            print(f"  scanned {total_files} rel files", file=sys.stderr)
        try:
            for line in rel_file.open():
                try:
                    rec = json.loads(line)
                except Exception:
                    continue
                for trip in rec.get("triples", []):
                    yield (
                        trip.get("head", ""),
                        trip.get("type", ""),
                        trip.get("tail", ""),
                        {
                            "doc_id": rec.get("doc_id"),
                            "page": rec.get("page_number"),
                            "chunk_start": rec.get("chunk_char_start"),
                            "chunk_end": rec.get("chunk_char_end"),
                        },
                    )
        except Exception as e:
            print(f"  error {rel_file}: {e}", file=sys.stderr)


def main():
    conn = psycopg2.connect(DSN)
    conn.autocommit = False

    with conn.cursor() as cur:
        name_to_uuid = build_name_map(cur)

    # Aggregate edges: (src_uuid, dst_uuid, edge_type) → sum weight + count
    edge_agg: dict[tuple[str, str, str], dict] = defaultdict(
        lambda: {"weight": 0, "count": 0, "first_source": None, "source_quote": None}
    )
    resolved = 0
    unresolved = 0
    start = time.time()
    last_log = time.time()

    for i, (head, rel_type, tail, src_meta) in enumerate(iter_triples()):
        h_uid = name_to_uuid.get(canonical(head))
        t_uid = name_to_uuid.get(canonical(tail))
        rel_type = (rel_type or "associated_with").strip()[:100]

        if h_uid and t_uid:
            key = (h_uid, t_uid, rel_type)
            agg = edge_agg[key]
            agg["weight"] += 1
            agg["count"] += 1
            if agg["first_source"] is None:
                agg["first_source"] = src_meta
                agg["source_quote"] = f"{head} {rel_type} {tail}"[:500]
            resolved += 1
        else:
            unresolved += 1

        if time.time() - last_log >= 15:
            elapsed = time.time() - start
            print(f"  triples processed: {i+1} resolved={resolved} unresolved={unresolved} "
                  f"unique_edges={len(edge_agg)} elapsed={elapsed:.0f}s", file=sys.stderr)
            last_log = time.time()

    print(f"\nDONE scan: resolved={resolved} unresolved={unresolved} "
          f"unique_edges={len(edge_agg)}", file=sys.stderr)

    # Insert edges (in addition to existing seed edges — don't wipe)
    print(f"inserting {len(edge_agg)} aggregated edges...", file=sys.stderr)
    edge_rows = []
    for (src, dst, edge_type), agg in edge_agg.items():
        # Confidence = min(0.95, 0.5 + 0.05 * log(count))
        import math
        conf = min(0.95, 0.5 + 0.05 * math.log(max(agg["count"], 1)))
        edge_rows.append((
            src, dst, edge_type, conf, "direct_quote", None,
            json.dumps({
                "weight": agg["weight"],
                "first_source": agg["first_source"],
                "source_quote": agg["source_quote"],
            }),
        ))

    with conn.cursor() as cur:
        execute_batch(
            cur,
            """INSERT INTO edge
               (src, dst, edge_type, confidence, derivation, event_date, metadata)
               VALUES (%s,%s,%s,%s,%s,%s,%s::jsonb)""",
            edge_rows,
            page_size=5000,
        )
    conn.commit()
    conn.close()
    print(f"inserted. elapsed total: {time.time()-start:.0f}s", file=sys.stderr)


if __name__ == "__main__":
    main()
