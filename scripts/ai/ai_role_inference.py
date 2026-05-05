"""Batch role inference: classify every person entity's role in the network.

For every entity.type='person' with metadata.mention_count >= 5:
  - Fetch top-20 edges + neighbor entity names
  - Send to Claude via tool-use for structured classification
  - Insert as insight(insight_type='role')
  - Idempotent via prompt_hash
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
from ._prompts import ROLE_SYSTEM, ROLE_USER_TEMPLATE, ROLE_TOOL

log = logging.getLogger(__name__)

MODEL = os.environ.get("LLM_MODEL", "glm-5.1")
MIN_MENTIONS = 5
EDGE_LIMIT = 20


def _build_edge_list(entity_id: str, edges: list[dict], name_map: dict[str, str]) -> str:
    """Format edges for the prompt."""
    lines = []
    for e in edges:
        direction = "→" if str(e["src"]) == entity_id else "←"
        neighbor_id = str(e["dst"]) if str(e["src"]) == entity_id else str(e["src"])
        neighbor_name = name_map.get(neighbor_id, neighbor_id)
        date_str = e["event_date"].isoformat() if e.get("event_date") else "unknown date"
        lines.append(
            f"  [{e['id']}] {direction} {neighbor_name} "
            f"({e['edge_type']}, conf={e['confidence']:.2f}, {date_str})"
        )
    return "\n".join(lines)


def _make_prompt_hash(entity_id: str, edge_ids: list[str]) -> str:
    """Deterministic hash of inputs for idempotency."""
    payload = json.dumps({"entity_id": entity_id, "edge_ids": sorted(edge_ids)}, sort_keys=True)
    return hashlib.sha256(payload.encode()).hexdigest()


def infer_one(entity_id: str) -> dict | None:
    """Classify a single entity's role. Returns the tool-use result or None if skipped."""
    conn = get_conn()
    with conn, conn.cursor() as cur:
        edges = fetch_entity_edges(cur, entity_id, limit=EDGE_LIMIT)
        if not edges:
            log.info("No edges for entity %s, skipping", entity_id)
            return None

        # Collect neighbor IDs for name resolution
        neighbor_ids = set()
        for e in edges:
            neighbor_ids.add(str(e["src"]))
            neighbor_ids.add(str(e["dst"]))
        neighbor_ids.discard(entity_id)
        name_map = fetch_entity_names(cur, list(neighbor_ids))
        name_map[entity_id] = ""  # placeholder for self

        # Get entity info from first edge join
        cur.execute("SELECT canonical_name, metadata FROM entity WHERE id = %s", (entity_id,))
        row = cur.fetchone()
        if not row:
            return None
        canonical_name, metadata = row
        mention_count = metadata.get("mention_count", 0) if metadata else 0

        edge_ids = [str(e["id"]) for e in edges]
        prompt_hash = _make_prompt_hash(entity_id, edge_ids)

        if insight_exists(cur, prompt_hash):
            log.info("Already inferred role for %s (%s), skipping", entity_id, canonical_name)
            return None

        edge_list = _build_edge_list(entity_id, edges, name_map)
        user_prompt = ROLE_USER_TEMPLATE.format(
            entity_id=entity_id,
            canonical_name=canonical_name,
            mention_count=mention_count,
            edge_list=edge_list,
        )

        result = call_claude_structured(
            ROLE_SYSTEM,
            user_prompt,
            tool_def=ROLE_TOOL,
            temperature=0.2,
            model=MODEL,
        )

        content = f"**Role: {result['role']}** (confidence: {result['confidence']:.2f})\n\n{result['rationale']}"
        evidence_refs = edge_ids
        scope = {"edge_count": len(edges), "mention_count": mention_count}

        insert_insight(
            cur,
            insight_type="role",
            subject=entity_id,
            content=content,
            model=MODEL,
            prompt_hash=prompt_hash,
            confidence=result["confidence"],
            evidence_refs=evidence_refs,
            scope=scope,
        )
        conn.commit()
        log.info("Role inferred for %s (%s): %s (%.2f)", entity_id, canonical_name, result["role"], result["confidence"])
        return result


def run_all(*, min_mentions: int = MIN_MENTIONS, limit: int | None = None) -> int:
    """Run role inference for all eligible persons. Returns count of new classifications."""
    conn = get_conn()
    persons = fetch_persons_with_min_mentions(conn.cursor(), min_mentions)
    if limit:
        persons = persons[:limit]

    log.info("Role inference: %d persons to process", len(persons))
    count = 0
    for i, person in enumerate(persons):
        eid = str(person["id"])
        try:
            result = infer_one(eid)
            if result:
                count += 1
        except Exception as exc:
            log.error("Failed to infer role for %s (%s): %s", eid, person["canonical_name"], exc)
            conn.rollback()
        if (i + 1) % 10 == 0:
            log.info("Progress: %d/%d processed, %d classified", i + 1, len(persons), count)

    log.info("Role inference complete: %d new classifications", count)
    return count


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else None
    run_all(limit=limit)
