"""Ingest claims from processed/relations/**/*.rel.jsonl into the claim table.

One claim row per resolved triple (both head + tail resolve to entity UUIDs).
Source citation is pulled directly from the rel.jsonl record fields.

Run:
  app_env/bin/python backend/migrations/006_ingest_claims.py [--dry-run] [--force] [--limit N]

Flags:
  --dry-run    Walk files + resolve entities, print stats, insert nothing.
  --force      If claim table already has rows, TRUNCATE before inserting.
  --limit N    Stop after processing N triples (for smoke tests).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

import psycopg2
from psycopg2.extras import execute_batch

ROOT = Path("/home/user/RAID/Development/Projects/portfolio/00-WORKBENCH/epstein/epstein-graph")
RELATIONS = ROOT / "processed/relations"

DSN = os.environ.get(
    "DATABASE_URL",
    "postgresql://epstein:epstein_local_dev_only@127.0.0.1:5432/epstein_files",
)

PAGE_SIZE = 2000
PROGRESS_EVERY = 50_000


# ── Canonicalisation (same as 004) ───────────────────────────────────────────

def canonical(name: str) -> str:
    """Lowercase + strip punctuation + collapse whitespace."""
    if not name:
        return ""
    s = re.sub(r"[^\w\s-]", "", name.lower()).strip()
    s = re.sub(r"\s+", " ", s)
    return s


# ── Entity name → UUID map (same as 004) ─────────────────────────────────────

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
    print(
        f"  {len(name_to_uuid)} unique canonical keys ({dup} duplicates skipped)",
        file=sys.stderr,
    )
    return name_to_uuid


# ── Document lookup maps ──────────────────────────────────────────────────────

def build_doc_maps(cur) -> tuple[dict[str, str], dict[str, str]]:
    """Returns ({sha256: doc_uuid}, {title_lower: doc_uuid})."""
    print("building document lookup maps...", file=sys.stderr)
    cur.execute("SELECT id, file_sha256, title FROM document")
    sha_map: dict[str, str] = {}
    title_map: dict[str, str] = {}
    for row in cur:
        uid, sha, title = row
        if sha:
            sha_map[sha] = str(uid)
        if title:
            title_map[title.lower().strip()] = str(uid)
    print(f"  {len(sha_map)} sha256 entries, {len(title_map)} title entries", file=sys.stderr)
    return sha_map, title_map


# ── Triple iterator ───────────────────────────────────────────────────────────

def iter_records(limit: int | None):
    """Yield (head, rel_type, tail, rec_meta) from all .rel.jsonl files.

    rec_meta keys: doc_id, doc_sha256 (may be None), page_number, chunk_char_start,
                   chunk_char_end.
    Stops after `limit` triples if limit is not None.
    """
    emitted = 0
    for rel_file in RELATIONS.rglob("*.rel.jsonl"):
        try:
            for line in rel_file.open(encoding="utf-8", errors="replace"):
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except Exception:
                    continue

                doc_id = rec.get("doc_id")
                doc_sha256 = rec.get("doc_sha256")  # may be absent
                page_number = rec.get("page_number") or rec.get("page")
                chunk_start = rec.get("chunk_char_start")
                chunk_end = rec.get("chunk_char_end")

                for trip in rec.get("triples", []):
                    head = trip.get("head", "")
                    rel_type = trip.get("type", "")
                    tail = trip.get("tail", "")
                    yield (
                        head,
                        rel_type,
                        tail,
                        {
                            "doc_id": doc_id,
                            "doc_sha256": doc_sha256,
                            "page_number": page_number,
                            "chunk_char_start": chunk_start,
                            "chunk_char_end": chunk_end,
                        },
                    )
                    emitted += 1
                    if limit is not None and emitted >= limit:
                        return
        except Exception as e:
            print(f"  error reading {rel_file}: {e}", file=sys.stderr)


# ── Main ──────────────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest claim rows from rel.jsonl triples")
    parser.add_argument("--dry-run", action="store_true", help="No DB writes")
    parser.add_argument("--force", action="store_true", help="TRUNCATE claim table before insert")
    parser.add_argument("--limit", type=int, default=None, help="Stop after N triples")
    args = parser.parse_args()

    conn = psycopg2.connect(DSN)
    conn.autocommit = False

    with conn.cursor() as cur:
        # ── Idempotency guard ────────────────────────────────────────────────
        cur.execute("SELECT COUNT(*) FROM claim")
        existing = cur.fetchone()[0]
        if existing > 0:
            if args.dry_run:
                print(
                    f"claim table has {existing} rows (--dry-run, skipping truncate check)",
                    file=sys.stderr,
                )
            elif not args.force:
                print(
                    f"ABORT: claim table already has {existing} rows. "
                    "Re-run with --force to TRUNCATE and re-insert.",
                    file=sys.stderr,
                )
                conn.close()
                sys.exit(1)
            else:
                print(f"--force: TRUNCATING claim ({existing} rows)...", file=sys.stderr)
                cur.execute("TRUNCATE TABLE claim")
                conn.commit()

        # ── Build in-memory maps ─────────────────────────────────────────────
        name_to_uuid = build_name_map(cur)
        sha_map, title_map = build_doc_maps(cur)

    # ── Walk triples ─────────────────────────────────────────────────────────
    batch: list[tuple] = []
    processed = 0
    resolved = 0
    unresolved = 0
    doc_miss = 0
    inserted_claims = 0
    start = time.time()

    def flush_batch() -> None:
        nonlocal inserted_claims
        if not batch or args.dry_run:
            inserted_claims += len(batch)
            batch.clear()
            return
        with conn.cursor() as cur:
            execute_batch(
                cur,
                """INSERT INTO claim
                   (subject, predicate, object_entity, object_text,
                    confidence, source_doc_id, source_page,
                    source_char_start, source_char_end, source_sha256,
                    source_quote, edge_id)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,NULL)""",
                batch,
                page_size=PAGE_SIZE,
            )
        conn.commit()
        inserted_claims += len(batch)
        batch.clear()

    for head, rel_type, tail, meta in iter_records(limit=args.limit):
        processed += 1

        h_uid = name_to_uuid.get(canonical(head))
        t_uid = name_to_uuid.get(canonical(tail))

        if not h_uid or not t_uid:
            unresolved += 1
        else:
            resolved += 1

            # Resolve source document
            sha = meta.get("doc_sha256")
            doc_title = meta.get("doc_id")
            source_doc_id: str | None = None
            if sha:
                source_doc_id = sha_map.get(sha)
            if source_doc_id is None and doc_title:
                source_doc_id = title_map.get(doc_title.lower().strip())
            if source_doc_id is None:
                doc_miss += 1
                # Still insert — source_doc_id will be NULL (FK allows NULL)

            predicate = (rel_type or "associated_with").strip()[:100]
            # Strip REBEL padding tokens from predicate
            predicate = re.sub(r"<pad>", "", predicate).strip()[:100]

            source_quote = f"{head} {rel_type} {tail}"[:500]

            batch.append((
                h_uid,                          # subject
                predicate,                      # predicate
                t_uid,                          # object_entity
                tail[:500] if tail else None,   # object_text
                0.7,                            # confidence
                source_doc_id,                  # source_doc_id (may be None)
                meta.get("page_number"),        # source_page
                meta.get("chunk_char_start"),   # source_char_start
                meta.get("chunk_char_end"),     # source_char_end
                sha,                            # source_sha256 (may be None)
                source_quote,                   # source_quote
            ))

            if len(batch) >= PAGE_SIZE:
                flush_batch()

        if processed % PROGRESS_EVERY == 0:
            elapsed = time.time() - start
            print(
                f"processed={processed} resolved={resolved} "
                f"unresolved={unresolved} inserted_claims={inserted_claims} "
                f"elapsed={elapsed:.0f}s",
                file=sys.stderr,
            )

    # Final flush
    flush_batch()

    elapsed = time.time() - start
    mode = "(DRY RUN)" if args.dry_run else ""
    print(
        f"\nPROTOCOL COMPLETE {mode}\n"
        f"  processed={processed} resolved={resolved} unresolved={unresolved}\n"
        f"  inserted_claims={inserted_claims} doc_miss={doc_miss}\n"
        f"  elapsed={elapsed:.1f}s",
        file=sys.stderr,
    )

    conn.close()


if __name__ == "__main__":
    main()
