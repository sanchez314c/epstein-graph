"""Contradiction synthesizer: reads contradiction table rows, groups by topic,
writes human-readable LLM summary as insight(insight_type='contradiction').

Placeholder until contradiction table is populated by pipeline script 10.
"""

from __future__ import annotations
import os

import hashlib
import json
import logging
import sys
from collections import defaultdict

from .claude_client import call_claude
from .db import (
    fetch_contradictions,
    fetch_entity_names,
    get_conn,
    insert_insight,
    insight_exists,
)
from ._prompts import CONTRADICTION_SYSTEM, CONTRADICTION_USER_TEMPLATE

log = logging.getLogger(__name__)

MODEL = os.environ.get("LLM_MODEL", "glm-5.1")


def _make_prompt_hash(topic_id: str, claim_ids: list[str]) -> str:
    payload = json.dumps({"topic_id": topic_id, "claim_ids": sorted(claim_ids)}, sort_keys=True)
    return hashlib.sha256(payload.encode()).hexdigest()


def synthesize_topic(topic_id: str, contradictions: list[dict]) -> str | None:
    """Synthesize one topic's contradictions. Returns insight ID or None."""
    conn = get_conn()
    with conn, conn.cursor() as cur:
        claim_ids = []
        claims_text = []
        for c in contradictions:
            a_id = str(c["claim_a_id"]) if c.get("claim_a_id") else "unknown"
            b_id = str(c["claim_b_id"]) if c.get("claim_b_id") else "unknown"
            claim_ids.extend([a_id, b_id])
            claims_text.append(
                f"  Claim A [{a_id}] (nli_score={c['nli_score']:.2f}): "
                f"{c.get('claim_a_predicate', '')} — {c.get('claim_a_text', '') or c.get('claim_a_quote', '')}\n"
                f"  Claim B [{b_id}]: "
                f"{c.get('claim_b_predicate', '')} — {c.get('claim_b_text', '') or c.get('claim_b_quote', '')}"
            )

        prompt_hash = _make_prompt_hash(topic_id, claim_ids)
        if insight_exists(cur, prompt_hash):
            log.info("Contradiction synthesis already exists for topic %s", topic_id)
            return None

        topic_entity_name = ""
        if topic_id:
            names = fetch_entity_names(cur, [topic_id])
            topic_entity_name = names.get(topic_id, topic_id)

        user_prompt = CONTRADICTION_USER_TEMPLATE.format(
            topic=topic_entity_name or topic_id,
            claims_list="\n\n".join(claims_text),
        )

        result = call_claude(
            CONTRADICTION_SYSTEM,
            user_prompt,
            temperature=0.2,
            model=MODEL,
        )

        content = result["text"] or ""
        evidence_refs = claim_ids

        insight_id = insert_insight(
            cur,
            insight_type="contradiction",
            subject=topic_id or None,
            content=content,
            model=MODEL,
            prompt_hash=prompt_hash,
            confidence=None,
            evidence_refs=evidence_refs,
            scope={"contradiction_count": len(contradictions)},
        )
        conn.commit()
        log.info("Contradiction synthesized for topic %s: %s", topic_id, insight_id)
        return insight_id


def run_all() -> int:
    """Group contradictions by topic, synthesize each. Returns count of new insights."""
    conn = get_conn()
    with conn, conn.cursor() as cur:
        contradictions = fetch_contradictions(cur)

    if not contradictions:
        log.info("No contradictions to synthesize")
        return 0

    by_topic: dict[str, list] = defaultdict(list)
    for c in contradictions:
        topic = str(c["topic"]) if c.get("topic") else "unknown"
        by_topic[topic].append(c)

    log.info("Contradiction synthesis: %d topics to process", len(by_topic))
    count = 0
    for topic_id, group in by_topic.items():
        try:
            result = synthesize_topic(topic_id, group)
            if result:
                count += 1
        except Exception as exc:
            log.error("Failed contradiction synthesis for topic %s: %s", topic_id, exc)

    log.info("Contradiction synthesis complete: %d new insights", count)
    return count


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    run_all()
