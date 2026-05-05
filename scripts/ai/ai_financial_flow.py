"""Financial flow analyzer: extract monetary transactions from edges/claims.

Filters for payment-related edges (paid_by, funded_by) and claims containing
currency indicators. Uses Claude to extract structured transaction data.
Inserts as insight(insight_type='financial_flow').
"""

from __future__ import annotations
import os

import hashlib
import json
import logging
import sys

from .claude_client import call_claude_structured
from .db import (
    fetch_entity_edges,
    fetch_entity_names,
    fetch_persons_with_min_mentions,
    get_conn,
    insert_insight,
    insight_exists,
)
from ._prompts import FINANCIAL_SYSTEM, FINANCIAL_USER_TEMPLATE, FINANCIAL_TOOL

log = logging.getLogger(__name__)

MODEL = os.environ.get("LLM_MODEL", "glm-5.1")
MIN_MENTIONS = 5
FINANCIAL_EDGE_TYPES = {"paid_by", "funded_by", "related_to"}
CURRENCY_KEYWORDS = ["$", "dollar", "usd", "payment", "paid", "transfer", "million", "billion"]


def _make_prompt_hash(entity_id: str, edge_ids: list[str], claim_ids: list[str]) -> str:
    payload = json.dumps({
        "entity_id": entity_id,
        "edge_ids": sorted(edge_ids),
        "claim_ids": sorted(claim_ids),
    }, sort_keys=True)
    return hashlib.sha256(payload.encode()).hexdigest()


def analyze_one(entity_id: str) -> str | None:
    """Analyze financial flows for one entity."""
    conn = get_conn()
    with conn, conn.cursor() as cur:
        edges = fetch_entity_edges(cur, entity_id, limit=50)

        # Filter for financial edges
        financial_edges = [
            e for e in edges
            if e["edge_type"] in FINANCIAL_EDGE_TYPES
            or (e.get("metadata") and isinstance(e["metadata"], dict)
                and any(kw in str(e["metadata"]).lower() for kw in CURRENCY_KEYWORDS))
        ]

        # Also check all edges for currency mentions in metadata
        if not financial_edges:
            return None

        neighbor_ids = set()
        for e in financial_edges:
            neighbor_ids.add(str(e["src"]))
            neighbor_ids.add(str(e["dst"]))
        neighbor_ids.discard(entity_id)
        name_map = fetch_entity_names(cur, list(neighbor_ids))

        cur.execute("SELECT canonical_name FROM entity WHERE id = %s", (entity_id,))
        row = cur.fetchone()
        if not row:
            return None
        canonical_name = row[0]

        edge_ids = [str(e["id"]) for e in financial_edges]
        prompt_hash = _make_prompt_hash(entity_id, edge_ids, [])

        if insight_exists(cur, prompt_hash):
            log.info("Financial flow already analyzed for %s (%s)", entity_id, canonical_name)
            return None

        # Build entity list and edge details
        entity_list = [canonical_name]
        for nid, nname in name_map.items():
            entity_list.append(nname)

        payment_lines = []
        for e in financial_edges:
            src_name = name_map.get(str(e["src"]), str(e["src"]))
            dst_name = name_map.get(str(e["dst"]), str(e["dst"]))
            date_str = e["event_date"].isoformat() if e.get("event_date") else "undated"
            payment_lines.append(
                f"  [^{e['id']}] {src_name} → {dst_name} ({e['edge_type']}, "
                f"conf={e['confidence']:.2f}, {date_str})"
            )

        user_prompt = FINANCIAL_USER_TEMPLATE.format(
            entity_list="\n".join(f"  - {n}" for n in entity_list),
            payment_edges="\n".join(payment_lines),
            financial_claims="(No claims table populated yet)",
        )

        result = call_claude_structured(
            FINANCIAL_SYSTEM,
            user_prompt,
            tool_def=FINANCIAL_TOOL,
            temperature=0.2,
            model=MODEL,
        )

        content = json.dumps(result, indent=2)

        insight_id = insert_insight(
            cur,
            insight_type="financial_flow",
            subject=entity_id,
            content=content,
            model=MODEL,
            prompt_hash=prompt_hash,
            confidence=None,
            evidence_refs=edge_ids,
            scope={"financial_edge_count": len(financial_edges)},
        )
        conn.commit()
        log.info("Financial flow analyzed for %s (%s): %s", entity_id, canonical_name, insight_id)
        return insight_id


def run_all(*, min_mentions: int = MIN_MENTIONS, limit: int | None = None) -> int:
    """Analyze financial flows for entities with financial edges."""
    conn = get_conn()
    with conn, conn.cursor() as cur:
        # Find entities with payment-related edges
        cur.execute(
            """
            SELECT DISTINCT e.id, e.canonical_name
            FROM entity e
            JOIN edge ed ON (ed.src = e.id OR ed.dst = e.id)
            WHERE ed.edge_type IN ('paid_by', 'funded_by')
               OR (ed.metadata::text ILIKE '%%$%%'
                 OR ed.metadata::text ILIKE '%%payment%%'
                 OR ed.metadata::text ILIKE '%%transfer%%')
            ORDER BY e.canonical_name
            """
        )
        entities = [{"id": str(row[0]), "canonical_name": row[1]} for row in cur.fetchall()]

    if limit:
        entities = entities[:limit]

    if not entities:
        log.info("No entities with financial edges found")
        return 0

    log.info("Financial flow analysis: %d entities to process", len(entities))
    count = 0
    for i, ent in enumerate(entities):
        try:
            result = analyze_one(str(ent["id"]))
            if result:
                count += 1
        except Exception as exc:
            log.error("Failed financial analysis for %s (%s): %s", ent["id"], ent["canonical_name"], exc)

    log.info("Financial flow analysis complete: %d new analyses", count)
    return count


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    run_all()
