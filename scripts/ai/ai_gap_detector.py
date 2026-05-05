"""Gap detector: find temporal gaps >180 days in entity timelines.

For major people (top 100 by mention_count):
  - Extract active timeline from edges with dates
  - Find gaps > 180 days
  - Ask Claude to speculate cause using public knowledge with confidence labels
  - Insert as insight(insight_type='gap')
"""

from __future__ import annotations
import os

import hashlib
import json
import logging
import sys
from datetime import date, timedelta
from typing import Any

from .claude_client import call_claude
from .db import (
    fetch_entity_edges,
    fetch_entity_names,
    fetch_top_entities_by_mentions,
    get_conn,
    insert_insight,
    insight_exists,
)
from ._prompts import GAP_SYSTEM, GAP_USER_TEMPLATE

log = logging.getLogger(__name__)

MODEL = os.environ.get("LLM_MODEL", "glm-5.1")
TOP_N = 100
GAP_THRESHOLD_DAYS = 180


def _extract_timeline(edges: list[dict[str, Any]]) -> list[tuple[date, str]]:
    """Extract (date, edge_id) pairs sorted by date."""
    timeline = []
    for e in edges:
        if e.get("event_date"):
            timeline.append((e["event_date"], str(e["id"])))
    timeline.sort(key=lambda x: x[0])
    return timeline


def _find_gaps(timeline: list[tuple[date, str]], threshold_days: int = GAP_THRESHOLD_DAYS) -> list[dict]:
    """Find gaps > threshold between consecutive timeline entries."""
    if len(timeline) < 2:
        return []
    gaps = []
    for i in range(1, len(timeline)):
        prev_date = timeline[i - 1][0]
        curr_date = timeline[i][0]
        delta = (curr_date - prev_date).days
        if delta > threshold_days:
            gaps.append({
                "from": prev_date.isoformat(),
                "to": curr_date.isoformat(),
                "days": delta,
                "edge_before": timeline[i - 1][1],
                "edge_after": timeline[i][1],
            })
    return gaps


def _make_prompt_hash(entity_id: str, gap_signatures: list[str]) -> str:
    payload = json.dumps({"entity_id": entity_id, "gaps": sorted(gap_signatures)}, sort_keys=True)
    return hashlib.sha256(payload.encode()).hexdigest()


def detect_one(entity_id: str) -> str | None:
    """Detect and analyze gaps for one entity. Returns insight ID or None."""
    conn = get_conn()
    with conn, conn.cursor() as cur:
        edges = fetch_entity_edges(cur, entity_id, limit=200)
        timeline = _extract_timeline(edges)

        if len(timeline) < 2:
            return None

        gaps = _find_gaps(timeline)
        if not gaps:
            return None

        cur.execute("SELECT canonical_name FROM entity WHERE id = %s", (entity_id,))
        row = cur.fetchone()
        if not row:
            return None
        canonical_name = row[0]

        gap_sigs = [f"{g['from']}:{g['to']}:{g['days']}" for g in gaps]
        prompt_hash = _make_prompt_hash(entity_id, gap_sigs)

        if insight_exists(cur, prompt_hash):
            log.info("Gap analysis already exists for %s (%s)", entity_id, canonical_name)
            return None

        timeline_text = "\n".join(f"  {d.isoformat()} [^{eid}]" for d, eid in timeline)
        gaps_text = "\n".join(
            f"  {g['from']} → {g['to']} ({g['days']} days) "
            f"[^{g['edge_before']}] → [^{g['edge_after']}]"
            for g in gaps
        )

        user_prompt = GAP_USER_TEMPLATE.format(
            entity_id=entity_id,
            canonical_name=canonical_name,
            timeline=timeline_text,
            gaps=gaps_text,
        )

        result = call_claude(
            GAP_SYSTEM,
            user_prompt,
            temperature=0.3,
            model=MODEL,
        )

        content = result["text"] or ""
        evidence_refs = [eid for _, eid in timeline]

        insight_id = insert_insight(
            cur,
            insight_type="gap",
            subject=entity_id,
            content=content,
            model=MODEL,
            prompt_hash=prompt_hash,
            confidence=None,
            evidence_refs=evidence_refs,
            scope={"gap_count": len(gaps), "timeline_span_days": (timeline[-1][0] - timeline[0][0]).days},
        )
        conn.commit()
        log.info("Gap analysis for %s (%s): %d gaps found", entity_id, canonical_name, len(gaps))
        return insight_id


def run_all(*, top_n: int = TOP_N, limit: int | None = None) -> int:
    """Run gap detection for top entities."""
    conn = get_conn()
    with conn, conn.cursor() as cur:
        entities = fetch_top_entities_by_mentions(cur, top_n)

    if limit:
        entities = entities[:limit]

    log.info("Gap detection: %d entities to process", len(entities))
    count = 0
    for i, ent in enumerate(entities):
        try:
            result = detect_one(str(ent["id"]))
            if result:
                count += 1
        except Exception as exc:
            log.error("Failed gap detection for %s (%s): %s", ent["id"], ent["canonical_name"], exc)
        if (i + 1) % 10 == 0:
            log.info("Progress: %d/%d processed", i + 1, len(entities))

    log.info("Gap detection complete: %d new gap analyses", count)
    return count


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    run_all()
