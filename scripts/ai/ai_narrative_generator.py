"""Batch narrative generator: chronological bio for entities with sufficient data.

For every entity with >= 5 claims (or >= 5 edges as proxy):
  - Fetch all edges chronologically
  - Prompt Claude to write markdown narrative with [^N] footnotes
  - Insert as insight(insight_type='narrative')
  - Idempotent via prompt_hash
"""

from __future__ import annotations
import os

import hashlib
import json
import logging
import sys

from .claude_client import call_claude
from .db import (
    fetch_entity_edges,
    fetch_entity_names,
    get_conn,
    insert_insight,
    insight_exists,
)
from ._prompts import NARRATIVE_SYSTEM, NARRATIVE_USER_TEMPLATE

log = logging.getLogger(__name__)

MODEL = os.environ.get("LLM_MODEL", "glm-5.1")
MIN_EDGES = 5
EDGE_LIMIT = 100


def _build_evidence_list(entity_id: str, edges: list[dict], name_map: dict[str, str]) -> str:
    """Format edges as chronological evidence."""
    lines = []
    for e in edges:
        direction = "→" if str(e["src"]) == entity_id else "←"
        neighbor_id = str(e["dst"]) if str(e["src"]) == entity_id else str(e["src"])
        neighbor_name = name_map.get(neighbor_id, neighbor_id)
        date_str = e["event_date"].isoformat() if e.get("event_date") else "undated"
        lines.append(
            f"  [^{e['id']}] {date_str}: {direction} {neighbor_name} "
            f"({e['edge_type']}, conf={e['confidence']:.2f}, derivation={e['derivation']})"
        )
    return "\n".join(lines)


def _make_prompt_hash(entity_id: str, edge_ids: list[str]) -> str:
    payload = json.dumps({"entity_id": entity_id, "edge_ids": sorted(edge_ids)}, sort_keys=True)
    return hashlib.sha256(payload.encode()).hexdigest()


def generate_one(entity_id: str) -> str | None:
    """Generate narrative for a single entity. Returns insight ID or None."""
    conn = get_conn()
    with conn, conn.cursor() as cur:
        edges = fetch_entity_edges(cur, entity_id, limit=EDGE_LIMIT, order_by="event_date ASC NULLS LAST")
        if len(edges) < MIN_EDGES:
            log.info("Only %d edges for %s, need %d — skipping", len(edges), entity_id, MIN_EDGES)
            return None

        neighbor_ids = set()
        for e in edges:
            neighbor_ids.add(str(e["src"]))
            neighbor_ids.add(str(e["dst"]))
        neighbor_ids.discard(entity_id)
        name_map = fetch_entity_names(cur, list(neighbor_ids))

        cur.execute(
            "SELECT canonical_name, type FROM entity WHERE id = %s",
            (entity_id,),
        )
        row = cur.fetchone()
        if not row:
            return None
        canonical_name, entity_type = row

        edge_ids = [str(e["id"]) for e in edges]
        prompt_hash = _make_prompt_hash(entity_id, edge_ids)

        if insight_exists(cur, prompt_hash):
            log.info("Narrative already exists for %s (%s), skipping", entity_id, canonical_name)
            return None

        evidence_list = _build_evidence_list(entity_id, edges, name_map)
        user_prompt = NARRATIVE_USER_TEMPLATE.format(
            entity_id=entity_id,
            canonical_name=canonical_name,
            entity_type=entity_type,
            evidence_list=evidence_list,
        )

        result = call_claude(
            NARRATIVE_SYSTEM,
            user_prompt,
            temperature=0.7,
            model=MODEL,
            max_tokens=8192,
        )

        content = result["text"] or ""
        evidence_refs = edge_ids
        scope = {"edge_count": len(edges)}

        insight_id = insert_insight(
            cur,
            insight_type="narrative",
            subject=entity_id,
            content=content,
            model=MODEL,
            prompt_hash=prompt_hash,
            confidence=None,
            evidence_refs=evidence_refs,
            scope=scope,
        )
        conn.commit()
        log.info("Narrative generated for %s (%s): %s", entity_id, canonical_name, insight_id)
        return insight_id


def run_all(*, min_edges: int = MIN_EDGES, limit: int | None = None) -> int:
    """Generate narratives for all eligible entities."""
    conn = get_conn()
    with conn, conn.cursor() as cur:
        # Find entities with >= min_edges (using edge count as proxy until claims populated)
        cur.execute(
            """
            SELECT e.id, e.canonical_name,
                   COUNT(ed.id) AS edge_count
            FROM entity e
            JOIN edge ed ON (ed.src = e.id OR ed.dst = e.id)
            GROUP BY e.id
            HAVING COUNT(ed.id) >= %s
            ORDER BY COUNT(ed.id) DESC
            """,
            (min_edges,),
        )
        entities = [
            {"id": str(row[0]), "canonical_name": row[1], "edge_count": row[2]}
            for row in cur.fetchall()
        ]

    if limit:
        entities = entities[:limit]

    log.info("Narrative generation: %d entities to process", len(entities))
    count = 0
    for i, ent in enumerate(entities):
        try:
            result = generate_one(str(ent["id"]))
            if result:
                count += 1
        except Exception as exc:
            log.error("Failed narrative for %s (%s): %s", ent["id"], ent["canonical_name"], exc)
            conn.rollback()
        if (i + 1) % 10 == 0:
            log.info("Progress: %d/%d processed, %d narratives generated", i + 1, len(entities), count)

    log.info("Narrative generation complete: %d new narratives", count)
    return count


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else None
    run_all(limit=limit)
