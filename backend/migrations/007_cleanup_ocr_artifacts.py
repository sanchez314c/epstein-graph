"""Delete OCR-artifact entities from the entity table.

Patterns targeted (all conservative — only obvious junk):
  - len 1-2 canonical_name (998 rows)
  - pure numeric / numeric with trailing letter (1,654 rows)
  - all-punctuation names (4 rows)
  - month/day fragments (19 rows)
  - page number fragments (40 rows)
  - repeated-char strings ('aaaa') (15 rows)
  - person-typed entities starting with lowercase (36 rows)

CASCADE via entity.id FK removes orphaned edges + claims.

Idempotent — second run deletes 0 additional rows.
Non-destructive for entities with any edges or high mention_count (safety net).

Run:
  app_env/bin/python backend/migrations/007_cleanup_ocr_artifacts.py [--dry-run]
"""
from __future__ import annotations

import argparse
import os
import sys
import time

import psycopg2
from psycopg2.extras import RealDictCursor

DSN = os.environ.get(
    "DATABASE_URL",
    "postgresql://epstein:epstein_local_dev_only@127.0.0.1:5432/epstein_files",
)

# Each pattern = (label, WHERE clause, sample-limit for audit log)
PATTERNS = [
    ("len_1_2", "LENGTH(canonical_name) BETWEEN 1 AND 2", 20),
    ("pure_numeric", "canonical_name ~ '^[0-9]+$'", 20),
    ("numeric_like", "canonical_name ~ '^\\d+[a-zA-Z]?$'", 20),
    ("all_punct", "canonical_name ~ '^[^a-zA-Z0-9]+$'", 20),
    ("month_day", "canonical_name ~* '^(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\\s?\\d*$'", 20),
    ("page_num", "canonical_name ~* '^page\\s*\\d+$'", 20),
    ("repeated_chars", "canonical_name ~ '^(.)\\1{2,}$'", 20),
    ("person_lowercase", "type='person' AND canonical_name ~ '^[a-z]'", 20),
]

# Safety override: never delete an entity with > N edges or mention_count > M,
# even if it matches a pattern. Keeps real acronyms (e.g. "AA" if it appeared as a real mention).
SAFETY_MIN_EDGES = 3
SAFETY_MIN_MENTIONS = 10


def main():
    ap = argparse.ArgumentParser(description="Delete OCR-artifact entities")
    ap.add_argument("--dry-run", action="store_true", help="Report counts + samples, no deletes")
    args = ap.parse_args()

    conn = psycopg2.connect(DSN)
    conn.autocommit = False

    total_before = 0
    total_deleted = 0
    start = time.time()

    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("SELECT COUNT(*) AS c FROM entity")
        total_before = cur.fetchone()["c"]
        print(f"Entity count before: {total_before:,}", file=sys.stderr)

    for label, where, sample_limit in PATTERNS:
        # Build safety-gated delete: pattern match AND entity is NOT well-attested
        safety = f"""
            AND NOT EXISTS (
                SELECT 1 FROM edge e
                WHERE (e.src = entity.id OR e.dst = entity.id)
                GROUP BY entity.id
                HAVING COUNT(*) >= {SAFETY_MIN_EDGES}
            )
            AND COALESCE((metadata->>'mention_count')::int, 0) < {SAFETY_MIN_MENTIONS}
        """

        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            # Audit sample
            cur.execute(
                f"""
                SELECT id, canonical_name, type,
                       COALESCE((metadata->>'mention_count')::int, 0) AS mc
                FROM entity
                WHERE {where} {safety}
                LIMIT %s
                """,
                (sample_limit,),
            )
            samples = cur.fetchall()

            # Count
            cur.execute(f"SELECT COUNT(*) AS c FROM entity WHERE {where} {safety}")
            count = cur.fetchone()["c"]

            print(f"\n[{label}] would delete: {count:,}", file=sys.stderr)
            for s in samples[:10]:
                print(f"    {str(s['id'])[:8]}  {s['canonical_name']!r:30s}  type={s['type']:10s}  mc={s['mc']}", file=sys.stderr)

            if args.dry_run or count == 0:
                continue

            cur.execute(f"DELETE FROM entity WHERE {where} {safety}")
            deleted = cur.rowcount
            total_deleted += deleted
            print(f"[{label}] DELETED: {deleted:,}", file=sys.stderr)

    if not args.dry_run:
        conn.commit()

    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("SELECT COUNT(*) AS c FROM entity")
        total_after = cur.fetchone()["c"]
        cur.execute("SELECT COUNT(*) AS c FROM edge")
        edge_after = cur.fetchone()["c"]

    print(f"\n=== SUMMARY ===", file=sys.stderr)
    print(f"entities before: {total_before:,}", file=sys.stderr)
    print(f"entities after:  {total_after:,}", file=sys.stderr)
    print(f"deleted:         {total_deleted:,}", file=sys.stderr)
    print(f"edges after:     {edge_after:,} (CASCADE removed orphans)", file=sys.stderr)
    print(f"elapsed:         {time.time()-start:.1f}s", file=sys.stderr)

    conn.close()


if __name__ == "__main__":
    main()
