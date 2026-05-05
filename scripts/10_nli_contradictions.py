#!/usr/bin/env python3
"""
10_nli_contradictions.py — Find contradictory claim pairs using NLI.

Selects pairs of claims sharing the same subject + predicate but with different
object_text. Runs roberta-large-mnli on each pair (premise=claim_a.source_quote,
hypothesis=claim_b.source_quote). If contradiction probability > 0.7, inserts
into the `contradiction` table.

Idempotent: skips pairs already present in contradiction table.
Handles empty claim table gracefully (logs + exit 0).
"""

import argparse
import os
import logging
from itertools import combinations

import psycopg2

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("10_nli_contradictions")

DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    "postgresql://epstein:epstein_local_dev_only@127.0.0.1:5432/epstein_files",
)
MODEL_NAME = "roberta-large-mnli"
CONTRADICTION_THRESHOLD = 0.7
BATCH_SIZE = 16


def get_device():
    import torch
    if torch.cuda.is_available():
        log.info("CUDA available — using GPU")
        return "cuda"
    log.warning("CUDA not available — falling back to CPU")
    return "cpu"


def get_connection():
    return psycopg2.connect(DATABASE_URL)


def fetch_claims(cur):
    """Fetch all claims that have a subject, predicate, and source_quote."""
    cur.execute(
        """
        SELECT id, subject, predicate, object_text, source_quote, confidence
        FROM claim
        WHERE subject IS NOT NULL
          AND predicate IS NOT NULL
          AND source_quote IS NOT NULL
          AND source_quote != ''
        ORDER BY subject, predicate
        """
    )
    return cur.fetchall()


def find_candidate_pairs(claims, max_per_group: int = 30, max_total: int = 200_000, seed: int = 42):
    """Group claims by (subject, predicate) and return pairs with different object_text.

    Caps:
      - max_per_group: if a group has > N members, randomly sample N before pair-gen
        (a 7,000-member 'instance of' group would otherwise yield 24M pairs alone)
      - max_total: hard ceiling on total returned pairs; random-sample if exceeded
    """
    import random
    from collections import defaultdict
    rng = random.Random(seed)

    groups = defaultdict(list)
    for cid, subj, pred, obj_text, quote, conf in claims:
        groups[(str(subj), pred)].append((cid, obj_text, quote, conf))

    pairs = []
    skipped_huge = 0
    for key, group in groups.items():
        if len(group) < 2:
            continue
        if len(group) > max_per_group:
            group = rng.sample(group, max_per_group)
            skipped_huge += 1
        for a, b in combinations(group, 2):
            if (a[1] or "") != (b[1] or ""):
                subj_uuid = key[0]
                pairs.append({
                    "subject": subj_uuid,
                    "claim_a_id": a[0],
                    "claim_b_id": b[0],
                    "premise": a[2],
                    "hypothesis": b[2],
                })

    log.info(
        f"Pair gen: groups={len(groups)} pairs_pre_cap={len(pairs)} "
        f"groups_sampled_for_size={skipped_huge} max_per_group={max_per_group}"
    )

    if len(pairs) > max_total:
        log.info(f"Capping pairs from {len(pairs)} → {max_total} (random sample)")
        pairs = rng.sample(pairs, max_total)

    return pairs


def fetch_existing_pairs(cur):
    """Get set of already-analyzed (claim_a_id, claim_b_id) pairs."""
    cur.execute("SELECT claim_a_id, claim_b_id FROM contradiction")
    return set((str(r[0]), str(r[1])) for r in cur.fetchall())


def classify_nli(pairs, tokenizer, model, device, batch_size=BATCH_SIZE):
    """Run NLI classification on claim pairs. Returns list of (pair, contradiction_prob)."""
    import torch

    results = []
    for i in range(0, len(pairs), batch_size):
        batch = pairs[i : i + batch_size]
        premises = [p["premise"][:512] for p in batch]
        hypotheses = [p["hypothesis"][:512] for p in batch]

        inputs = tokenizer(
            premises, hypotheses,
            return_tensors="pt", padding=True, truncation=True, max_length=512,
        )
        inputs = {k: v.to(device) for k, v in inputs.items()}

        with torch.no_grad():
            logits = model(**inputs).logits

        # Label order: contradiction (0), neutral (1), entailment (2)
        probs = torch.softmax(logits, dim=-1)
        contradiction_probs = probs[:, 0].tolist()

        for pair, prob in zip(batch, contradiction_probs):
            results.append((pair, prob))

        if i % 100 == 0 and i > 0:
            log.info(f"  Classified {i}/{len(pairs)} pairs")

    return results


def insert_contradictions(cur, results, dry_run):
    """Insert contradictions with prob > threshold."""
    count = 0
    for pair, prob in results:
        if prob < CONTRADICTION_THRESHOLD:
            continue
        if dry_run:
            log.info(f"[DRY RUN] Would insert contradiction: {pair['claim_a_id']} vs {pair['claim_b_id']} (prob={prob:.3f})")
            count += 1
            continue
        cur.execute(
            """
            INSERT INTO contradiction (id, topic, claim_a_id, claim_b_id, nli_score)
            VALUES (gen_random_uuid(), %s, %s, %s, %s)
            ON CONFLICT DO NOTHING
            """,
            (pair["subject"], pair["claim_a_id"], pair["claim_b_id"], prob),
        )
        count += 1
    return count


def main():
    ap = argparse.ArgumentParser(description="Find contradictory claims via NLI")
    ap.add_argument("--dry-run", action="store_true", help="Skip writes to DB")
    ap.add_argument("--threshold", type=float, default=CONTRADICTION_THRESHOLD,
                    help="Minimum contradiction probability to record")
    ap.add_argument("--batch-size", type=int, default=BATCH_SIZE)
    args = ap.parse_args()

    from transformers import AutoTokenizer, AutoModelForSequenceClassification
    import torch

    device = get_device()
    device_str = "cuda" if device == "cuda" else "cpu"
    log.info(f"Loading model {MODEL_NAME} on {device_str}...")
    tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME)
    model = AutoModelForSequenceClassification.from_pretrained(MODEL_NAME)
    model.to(device_str)
    model.eval()

    conn = get_connection()
    cur = conn.cursor()

    claims = fetch_claims(cur)
    log.info(f"Claims with subject+predicate+quote: {len(claims)}")

    if not claims:
        log.info("No claims to analyze — exiting")
        cur.close()
        conn.close()
        return

    pairs = find_candidate_pairs(claims)
    log.info(f"Candidate contradiction pairs: {len(pairs)}")

    if not pairs:
        log.info("No candidate pairs found — exiting")
        cur.close()
        conn.close()
        return

    existing = fetch_existing_pairs(cur)
    pairs = [p for p in pairs if (str(p["claim_a_id"]), str(p["claim_b_id"])) not in existing]
    log.info(f"After dedup with existing: {len(pairs)} new pairs")

    if not pairs:
        log.info("All pairs already analyzed — exiting")
        cur.close()
        conn.close()
        return

    results = classify_nli(pairs, tokenizer, model, device_str, args.batch_size)
    inserted = insert_contradictions(cur, results, args.dry_run)

    if not args.dry_run:
        conn.commit()

    high_conf = [(p, prob) for p, prob in results if prob >= args.threshold]
    log.info(f"Contradictions above threshold ({args.threshold}): {len(high_conf)}")
    log.info(f"Inserted: {inserted}")

    # Log top 10 by score
    top = sorted(high_conf, key=lambda x: -x[1])[:10]
    for pair, prob in top:
        log.info(f"  {prob:.3f}: claim_a={pair['claim_a_id'][:8]}... claim_b={pair['claim_b_id'][:8]}...")

    cur.close()
    conn.close()
    log.info("Done")


if __name__ == "__main__":
    main()
