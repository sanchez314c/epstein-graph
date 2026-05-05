"""Ingest processed/chunks/**/*.chunks.jsonl into document + chunk tables.

Each .chunks.jsonl file corresponds to one source PDF (keyed by doc_sha256).
Every JSONL line is one chunk from a specific page of that document.

Strategy:
  Pass 1 — Stream all files; build a {sha256 -> doc_meta} map.
            Collects: title (doc_id field), path, bucket, max page_number seen,
            and approximate chunk count.  Only the map is held in RAM.
  Pass 2 — Insert one document row per unique sha256
            (ON CONFLICT (file_sha256) DO NOTHING).
  Pass 3 — Stream files again; for each doc not already in chunk table,
            batch-insert its chunks via execute_batch(page_size=2000).

Idempotency:
  - document: ON CONFLICT (file_sha256) DO NOTHING
  - chunk: batch-query DB for docs that already have chunk rows.
    - Default: skip those docs.
    - --force: DELETE existing chunk rows first, then re-insert.

Run:
  app_env/bin/python backend/migrations/005_ingest_chunks_documents.py
  app_env/bin/python backend/migrations/005_ingest_chunks_documents.py --dry-run
  app_env/bin/python backend/migrations/005_ingest_chunks_documents.py --limit 100
  app_env/bin/python backend/migrations/005_ingest_chunks_documents.py --force
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import uuid
from pathlib import Path
from typing import Iterator

import psycopg2
from psycopg2.extras import execute_batch

ROOT = Path("/home/user/RAID/Development/Projects/portfolio/00-WORKBENCH/epstein/epstein-graph")
CHUNKS_DIR = ROOT / "processed" / "chunks"

DSN = os.environ.get(
    "DATABASE_URL",
    "postgresql://epstein:epstein_local_dev_only@127.0.0.1:5432/epstein_files",
)

BATCH_SIZE = 2000
LOG_EVERY = 10_000


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def doc_uuid(sha256: str) -> uuid.UUID:
    """Deterministic UUIDv5 for a document from its sha256."""
    return uuid.uuid5(uuid.NAMESPACE_URL, f"epstein-doc:{sha256}")


def iter_jsonl(path: Path) -> Iterator[dict]:
    """Lazily yield parsed JSONL lines; skip blank / malformed lines."""
    with open(path, encoding="utf-8", errors="replace") as fh:
        for raw in fh:
            raw = raw.strip()
            if not raw:
                continue
            try:
                yield json.loads(raw)
            except json.JSONDecodeError:
                continue


def all_chunk_files(limit: int | None) -> list[Path]:
    files = sorted(CHUNKS_DIR.rglob("*.chunks.jsonl"))
    if limit is not None:
        files = files[:limit]
    return files


# ---------------------------------------------------------------------------
# Pass 1 — build doc map
# ---------------------------------------------------------------------------

def build_doc_map(files: list[Path]) -> tuple[dict[str, dict], int]:
    """
    Stream all files and return:
      - doc_map: {sha256 -> {title, path, bucket, max_page}}
      - approx_chunks: total line count across all files
    """
    doc_map: dict[str, dict] = {}
    approx_chunks = 0

    for i, fpath in enumerate(files):
        if i > 0 and i % LOG_EVERY == 0:
            print(
                f"  [pass1] {i:,}/{len(files):,} files scanned, "
                f"{len(doc_map):,} unique docs so far",
                file=sys.stderr,
            )

        for line in iter_jsonl(fpath):
            sha = line.get("doc_sha256")
            if not sha:
                continue
            approx_chunks += 1
            page = int(line.get("page_number") or 0)

            if sha not in doc_map:
                doc_map[sha] = {
                    "title":    line.get("doc_id") or "",
                    "path":     line.get("doc_path") or "",
                    "bucket":   line.get("doc_bucket") or "",
                    "max_page": page,
                }
            elif page > doc_map[sha]["max_page"]:
                doc_map[sha]["max_page"] = page

    print(
        f"  [pass1] complete — {len(files):,} files, "
        f"{len(doc_map):,} unique docs, ~{approx_chunks:,} chunks",
        file=sys.stderr,
    )
    return doc_map, approx_chunks


# ---------------------------------------------------------------------------
# Pass 2 — insert documents
# ---------------------------------------------------------------------------

def insert_documents(cur, doc_map: dict[str, dict]) -> None:
    rows = [
        (
            str(doc_uuid(sha)),
            meta["title"],
            meta["path"],
            meta["bucket"],
            sha,
            meta["max_page"] or None,
            "done",
            "{}",
        )
        for sha, meta in doc_map.items()
    ]

    print(f"  [pass2] inserting {len(rows):,} document rows...", file=sys.stderr)
    execute_batch(
        cur,
        """
        INSERT INTO document
            (id, title, path, source_category, file_sha256, page_count, ocr_status, metadata)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s::jsonb)
        ON CONFLICT (file_sha256) DO NOTHING
        """,
        rows,
        page_size=BATCH_SIZE,
    )
    print("  [pass2] documents done.", file=sys.stderr)


# ---------------------------------------------------------------------------
# Pass 3 — insert chunks
# ---------------------------------------------------------------------------

def insert_chunks(
    cur,
    files: list[Path],
    doc_map: dict[str, dict],
    force: bool,
) -> int:
    """Stream-insert chunk rows.  Returns count of chunks inserted."""
    sha_to_uuid_str: dict[str, str] = {sha: str(doc_uuid(sha)) for sha in doc_map}

    # Batch-query which docs already have chunk rows to decide skip/force
    all_doc_ids = list(sha_to_uuid_str.values())
    existing_doc_ids: set[str] = set()
    for start in range(0, len(all_doc_ids), 1000):
        batch = all_doc_ids[start : start + 1000]
        placeholders = ",".join(["%s"] * len(batch))
        cur.execute(
            f"SELECT DISTINCT document_id::text FROM chunk WHERE document_id IN ({placeholders})",
            batch,
        )
        for row in cur.fetchall():
            existing_doc_ids.add(row[0])

    uuid_str_to_sha = {v: k for k, v in sha_to_uuid_str.items()}
    skip_shas: set[str] = set()

    for doc_id_str in existing_doc_ids:
        sha = uuid_str_to_sha.get(doc_id_str)
        if sha is None:
            continue
        if force:
            cur.execute("DELETE FROM chunk WHERE document_id = %s", (doc_id_str,))
        else:
            skip_shas.add(sha)

    if skip_shas:
        print(
            f"  [pass3] {len(skip_shas):,} docs already chunked — skipping "
            f"(use --force to re-insert)",
            file=sys.stderr,
        )
    if force and existing_doc_ids:
        print(
            f"  [pass3] --force: deleted chunks for {len(existing_doc_ids):,} docs",
            file=sys.stderr,
        )

    total_inserted = 0
    pending: list[tuple] = []

    def flush() -> None:
        nonlocal total_inserted
        if not pending:
            return
        execute_batch(
            cur,
            """
            INSERT INTO chunk (document_id, page, char_start, char_end, text, entities, qdrant_id)
            VALUES (%s, %s, %s, %s, %s, %s::uuid[], %s)
            """,
            pending,
            page_size=BATCH_SIZE,
        )
        total_inserted += len(pending)
        pending.clear()

    for file_idx, fpath in enumerate(files):
        if file_idx > 0 and file_idx % LOG_EVERY == 0:
            print(
                f"  [pass3] {file_idx:,}/{len(files):,} files processed, "
                f"{total_inserted:,} chunks inserted so far",
                file=sys.stderr,
            )

        for line in iter_jsonl(fpath):
            sha = line.get("doc_sha256")
            if not sha or sha not in sha_to_uuid_str or sha in skip_shas:
                continue

            pending.append((
                sha_to_uuid_str[sha],
                int(line.get("page_number") or 0),
                int(line.get("char_start_in_page") or 0),
                int(line.get("char_end_in_page") or 0),
                line.get("chunk_text") or "",
                "{}",   # empty UUID array — NER linking deferred to later pipeline step
                None,   # qdrant_id — filled by 09_embed_chunks
            ))

            if len(pending) >= BATCH_SIZE:
                flush()

    flush()
    print(f"  [pass3] chunks done. {total_inserted:,} inserted.", file=sys.stderr)
    return total_inserted


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description=(
            "Ingest processed/chunks/**/*.chunks.jsonl into "
            "the document and chunk tables."
        )
    )
    p.add_argument(
        "--dry-run",
        action="store_true",
        help="Scan files and print counts; do not write to the database.",
    )
    p.add_argument(
        "--force",
        action="store_true",
        help=(
            "Delete existing chunk rows for a doc before re-inserting. "
            "No-op with --dry-run."
        ),
    )
    p.add_argument(
        "--limit",
        type=int,
        default=None,
        metavar="N",
        help="Process only the first N .chunks.jsonl files (testing).",
    )
    return p.parse_args()


def main() -> None:
    args = parse_args()

    print("epstein-graph 005_ingest_chunks_documents", file=sys.stderr)
    print(f"  chunks_dir : {CHUNKS_DIR}", file=sys.stderr)
    print(f"  dry_run    : {args.dry_run}", file=sys.stderr)
    print(f"  force      : {args.force}", file=sys.stderr)
    print(f"  limit      : {args.limit}", file=sys.stderr)

    files = all_chunk_files(args.limit)
    print(f"  files found: {len(files):,}", file=sys.stderr)

    if not files:
        print("ERROR: no .chunks.jsonl files found.", file=sys.stderr)
        sys.exit(1)

    # Pass 1 — build doc map (always runs; cheap relative to DB ops)
    print("[pass1] scanning files...", file=sys.stderr)
    doc_map, approx_chunks = build_doc_map(files)

    if args.dry_run:
        # Print machine-parseable summary lines to stdout for the smoke test
        print(f"unique_docs={len(doc_map)}")
        print(f"approx_chunks={approx_chunks}")
        print(f"files_scanned={len(files)}")
        print("[dry-run] no DB writes performed.", file=sys.stderr)
        sys.exit(0)

    # Passes 2+3 — connect and write inside a single transaction
    print("[db] connecting...", file=sys.stderr)
    conn = psycopg2.connect(DSN)
    conn.autocommit = False
    try:
        with conn.cursor() as cur:
            print("[pass2] inserting documents...", file=sys.stderr)
            insert_documents(cur, doc_map)

            print("[pass3] inserting chunks...", file=sys.stderr)
            total_chunks = insert_chunks(cur, files, doc_map, force=args.force)

        conn.commit()
        print(
            f"\nPROTOCOL COMPLETE — {len(doc_map):,} docs, "
            f"{total_chunks:,} chunks committed.",
            file=sys.stderr,
        )
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    main()
