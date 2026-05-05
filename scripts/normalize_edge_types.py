"""Normalize raw REBEL edge_type predicates to a canonical vocabulary via GLM-5.1.

Usage:
    app_env/bin/python scripts/normalize_edge_types.py [--dry-run] [--top-n 200]
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Any

import psycopg2
import psycopg2.extras
from openai import OpenAI

# ---------------------------------------------------------------------------
# Canonical vocabulary
# ---------------------------------------------------------------------------

CANONICAL_VOCAB: set[str] = {
    "met_with",
    "traveled_with",
    "owns",
    "employed_by",
    "spouse_of",
    "child_of",
    "parent_of",
    "sibling_of",
    "associated_with",
    "located_in",
    "founded",
    "member_of",
    "educated_at",
    "investigated_by",
    "convicted_of",
    "accused_of",
    "prosecuted_by",
    "represented_by",
    "financial_tie_to",
    "donated_to",
    "employed",
    "instance_of",
    "subclass_of",
    "part_of",
    "flew_on",
}

DSN = os.environ.get(
    "EPSTEIN_DSN",
    "postgresql://epstein:epstein_local_dev_only@127.0.0.1:5432/epstein_files",
)

ZAI_BASE_URL = os.environ.get("ZAI_BASE_URL", "https://api.z.ai/api/coding/paas/v4")
LLM_MODEL = os.environ.get("LLM_MODEL", "glm-5.1")

# ---------------------------------------------------------------------------
# LLM helpers
# ---------------------------------------------------------------------------

def _build_client() -> OpenAI:
    api_key = os.environ.get("ZAI_API_KEY", "")
    if not api_key:
        raise RuntimeError("ZAI_API_KEY not set")
    return OpenAI(api_key=api_key, base_url=ZAI_BASE_URL)


import re
_COUNT_SUFFIX = re.compile(r"\s*\(\d[\d,]*\)\s*$")


def _classify_chunk(
    client: OpenAI, chunk: list[tuple[str, int]], vocab_list: str
) -> dict[str, str]:
    """Classify a small batch of predicates via GLM. Returns {raw: canonical}."""
    import time
    from openai import RateLimitError, APIConnectionError

    raw_list = "\n".join(f"{pred} ({cnt})" for pred, cnt in chunk)
    prompt = (
        "You map raw relation predicates extracted by REBEL to a fixed canonical vocabulary.\n\n"
        f"Canonical vocabulary (use these exact strings):\n{vocab_list}\n\n"
        'For each raw predicate below, return the best canonical match or "other". Output JSON:\n'
        '{"mapping": {"raw1": "canonical1", "raw2": "canonical2", ...}}\n\n'
        f"Raw predicates:\n{raw_list}"
    )

    for attempt in range(5):
        try:
            resp = client.chat.completions.create(
                model=LLM_MODEL,
                max_tokens=4096,
                messages=[{"role": "user", "content": prompt}],
                response_format={"type": "json_object"},
            )
            break
        except (RateLimitError, APIConnectionError) as exc:
            wait = 30 * (2 ** attempt)
            print(f"WARN: Z.AI rate limit/conn err (attempt {attempt+1}/5), retrying in {wait}s: {exc}", file=sys.stderr)
            time.sleep(wait)
    else:
        raise RuntimeError("Z.AI API exhausted retries")

    content = resp.choices[0].message.content or "{}"
    try:
        data = json.loads(content)
    except json.JSONDecodeError as exc:
        print(f"ERROR: GLM returned non-JSON for chunk: {exc}", file=sys.stderr)
        return {}

    raw_mapping: Any = data.get("mapping", data)
    if not isinstance(raw_mapping, dict):
        print(f"ERROR: GLM response not a dict: {str(raw_mapping)[:300]}", file=sys.stderr)
        return {}

    cleaned = {}
    for k, v in raw_mapping.items():
        cleaned[_COUNT_SUFFIX.sub("", k)] = v
    return cleaned


CHUNK_SIZE = 25


def classify_predicates(
    client: OpenAI, predicates_with_counts: list[tuple[str, int]]
) -> dict[str, str]:
    """Classify predicates in chunks of CHUNK_SIZE to avoid GLM returning empty."""
    vocab_list = "\n".join(f"  - {v}" for v in sorted(CANONICAL_VOCAB))
    raw_preds = {p for p, _ in predicates_with_counts}
    raw_preds_lower = {p.lower().strip(): p for p in raw_preds}

    merged: dict[str, str] = {}
    chunks = [predicates_with_counts[i:i+CHUNK_SIZE]
              for i in range(0, len(predicates_with_counts), CHUNK_SIZE)]

    for ci, chunk in enumerate(chunks):
        print(f"  Classifying chunk {ci+1}/{len(chunks)} ({len(chunk)} predicates)...", file=sys.stderr)
        raw_mapping = _classify_chunk(client, chunk, vocab_list)
        print(f"  → got {len(raw_mapping)} mappings", file=sys.stderr)
        if raw_mapping:
            sample_items = list(raw_mapping.items())[:3]
            print(f"  → sample: {sample_items}", file=sys.stderr)

        for raw, canonical in raw_mapping.items():
            matched_pred = raw if raw in raw_preds else raw_preds_lower.get(raw.lower().strip())
            if matched_pred is None:
                continue
            if canonical not in CANONICAL_VOCAB and canonical != "other":
                canonical = "other"
            merged[matched_pred] = canonical

    returned_raws = set(merged.keys())
    unmapped = [p for p, _ in predicates_with_counts if p not in returned_raws]
    if unmapped:
        print(f"WARN: {len(unmapped)} predicates unmapped: {unmapped[:10]}", file=sys.stderr)

    return merged


# ---------------------------------------------------------------------------
# DB helpers
# ---------------------------------------------------------------------------

def fetch_top_predicates(conn: Any, top_n: int) -> list[tuple[str, int]]:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT edge_type, COUNT(*) AS cnt
            FROM edge
            GROUP BY edge_type
            ORDER BY cnt DESC
            LIMIT %s
            """,
            (top_n,),
        )
        return [(row[0], int(row[1])) for row in cur.fetchall()]


def count_distinct_types(conn: Any) -> int:
    with conn.cursor() as cur:
        cur.execute("SELECT COUNT(DISTINCT edge_type) FROM edge")
        return int(cur.fetchone()[0])


def apply_mapping(
    conn: Any, mapping: dict[str, str], pred_counts: dict[str, int], dry_run: bool
) -> dict[str, int]:
    """Apply mapping; return {raw: rows_affected}. Skips raw==canonical."""
    affected: dict[str, int] = {}

    updates: list[tuple[str, str]] = [
        (canonical, raw)
        for raw, canonical in mapping.items()
        if raw != canonical  # skip no-ops
    ]

    if dry_run or not updates:
        # Estimate counts only
        for canonical, raw in updates:
            affected[raw] = pred_counts.get(raw, 0)
        return affected

    with conn.cursor() as cur:
        # Batch in pages of 100
        page_size = 100
        for i in range(0, len(updates), page_size):
            page = updates[i : i + page_size]
            psycopg2.extras.execute_batch(
                cur,
                "UPDATE edge SET edge_type = %s WHERE edge_type = %s",
                page,
                page_size=page_size,
            )
            # rowcount after execute_batch is total for the batch
        conn.commit()

    # For accurate per-row reporting query post-update counts are not needed;
    # use pre-query counts (good enough for logging).
    for canonical, raw in updates:
        affected[raw] = pred_counts.get(raw, 0)

    return affected


# ---------------------------------------------------------------------------
# Reporting
# ---------------------------------------------------------------------------

def print_table(
    mapping: dict[str, str],
    pred_counts: dict[str, int],
    affected: dict[str, int],
) -> None:
    col_raw = max((len(k) for k in mapping), default=10)
    col_can = max((len(v) for v in mapping.values()), default=12)
    col_raw = max(col_raw, 25)
    col_can = max(col_can, 15)

    header = f"{'RAW PREDICATE':<{col_raw}}  {'CANONICAL':<{col_can}}  {'COUNT':>8}  {'ROWS':>8}"
    print()
    print(header)
    print("-" * len(header))
    for raw, canonical in sorted(mapping.items(), key=lambda kv: -pred_counts.get(kv[0], 0)):
        cnt = pred_counts.get(raw, 0)
        rows = affected.get(raw, 0)
        tag = "  (no-op)" if raw == canonical else ""
        print(f"{raw:<{col_raw}}  {canonical:<{col_can}}  {cnt:>8,}  {rows:>8,}{tag}")
    print()


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Normalize REBEL edge_type predicates to canonical vocabulary."
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print mapping + affected counts; skip DB writes.",
    )
    parser.add_argument(
        "--top-n",
        type=int,
        default=200,
        metavar="N",
        help="Process top-N predicates by volume (default: 200).",
    )
    args = parser.parse_args(argv)

    conn = psycopg2.connect(DSN)

    try:
        before = count_distinct_types(conn)
        print(f"ANALYZING... distinct edge_type count before: {before}")

        predicates = fetch_top_predicates(conn, args.top_n)
        if not predicates:
            print("No predicates found — nothing to do.")
            return 0

        print(f"ABSORBING... {len(predicates)} predicates, sending to GLM-5.1...")

        client = _build_client()
        mapping = classify_predicates(client, predicates)

        if not mapping:
            print("ERROR: classifier returned empty mapping — aborting.", file=sys.stderr)
            return 1

        pred_counts = {p: c for p, c in predicates}

        if args.dry_run:
            print("DRY-RUN: no writes will be performed.\n")

        affected = apply_mapping(conn, mapping, pred_counts, dry_run=args.dry_run)

        print_table(mapping, pred_counts, affected)

        total_affected = sum(affected.values())
        print(f"Total rows {'would be' if args.dry_run else ''} affected: {total_affected:,}")

        if not args.dry_run:
            after = count_distinct_types(conn)
            print(f"PROTOCOL COMPLETE — distinct edge_type count after: {after} (was {before})")

    finally:
        conn.close()

    return 0


if __name__ == "__main__":
    sys.exit(main())
