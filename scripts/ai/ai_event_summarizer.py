"""Event summarizer: write 1-paragraph summaries for events.

For each event row: pull participants + source claims, ask Claude to
write a summary. Insert as insight(insight_type='event_summary').

Placeholder until event table is populated.
"""

from __future__ import annotations
import os

import hashlib
import json
import logging
import sys

from .claude_client import call_claude
from .db import (
    fetch_entity_names,
    fetch_events,
    get_conn,
    insert_insight,
    insight_exists,
)
from ._prompts import EVENT_SUMMARY_SYSTEM, EVENT_SUMMARY_USER_TEMPLATE

log = logging.getLogger(__name__)

MODEL = os.environ.get("LLM_MODEL", "glm-5.1")


def _make_prompt_hash(event_id: str, participant_ids: list[str], claim_ids: list[str]) -> str:
    payload = json.dumps({
        "event_id": event_id,
        "participants": sorted(participant_ids),
        "claims": sorted(claim_ids),
    }, sort_keys=True)
    return hashlib.sha256(payload.encode()).hexdigest()


def summarize_one(event: dict) -> str | None:
    """Summarize a single event. Returns insight ID or None."""
    event_id = str(event["id"])
    participant_ids = [str(p) for p in (event.get("participants") or [])]
    claim_ids = [str(c) for c in (event.get("source_claims") or [])]

    conn = get_conn()
    with conn, conn.cursor() as cur:
        prompt_hash = _make_prompt_hash(event_id, participant_ids, claim_ids)

        if insight_exists(cur, prompt_hash):
            log.info("Event summary already exists for %s", event_id)
            return None

        name_map = fetch_entity_names(cur, participant_ids)
        participant_names = [name_map.get(pid, pid) for pid in participant_ids]

        user_prompt = EVENT_SUMMARY_USER_TEMPLATE.format(
            event_id=event_id,
            event_date=event["event_date"].isoformat() if event.get("event_date") else "unknown",
            event_type=event.get("event_type", "unknown"),
            title=event.get("title") or "Untitled event",
            participants="\n".join(f"  - {n}" for n in participant_names) or "(none listed)",
            source_claims="\n".join(f"  - {cid}" for cid in claim_ids) or "(none listed)",
        )

        result = call_claude(
            EVENT_SUMMARY_SYSTEM,
            user_prompt,
            temperature=0.3,
            model=MODEL,
        )

        content = result["text"] or ""
        evidence_refs = claim_ids + participant_ids

        insight_id = insert_insight(
            cur,
            insight_type="event_summary",
            subject=None,
            content=content,
            model=MODEL,
            prompt_hash=prompt_hash,
            confidence=None,
            evidence_refs=evidence_refs,
            scope={"event_id": event_id, "participant_count": len(participant_ids)},
        )
        conn.commit()
        log.info("Event summarized: %s → %s", event_id, insight_id)
        return insight_id


def run_all() -> int:
    """Summarize all events. Returns count of new summaries."""
    conn = get_conn()
    with conn, conn.cursor() as cur:
        events = fetch_events(cur)

    if not events:
        log.info("No events to summarize")
        return 0

    log.info("Event summarization: %d events to process", len(events))
    count = 0
    for i, ev in enumerate(events):
        try:
            result = summarize_one(ev)
            if result:
                count += 1
        except Exception as exc:
            log.error("Failed event summary for %s: %s", ev["id"], exc)

    log.info("Event summarization complete: %d new summaries", count)
    return count


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    run_all()
