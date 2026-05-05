"""Hypothesize endpoint — generate ranked hypotheses via Claude tool-use."""

from __future__ import annotations

import json
import logging

from fastapi import APIRouter

from backend.db import get_pool
from backend.models import HypothesizeRequest, HypothesizeResponse, Hypothesis
from backend.services.claude_client import generate_hypotheses

logger = logging.getLogger(__name__)

router = APIRouter(tags=["hypothesize"])


@router.post("/api/hypothesize", response_model=HypothesizeResponse, summary="Generate hypotheses about entity relationships")
async def hypothesize(req: HypothesizeRequest) -> HypothesizeResponse:
    """Given a set of entity IDs, gather edges, events, and relevant chunks,
    then generate ranked hypotheses via Claude about relationships between them."""
    pool = get_pool()

    entity_rows = await pool.fetch(
        "SELECT id, canonical_name, type, metadata FROM entity WHERE id = ANY($1)",
        req.entity_ids,
    )
    summaries = "\n".join(
        f"- {r['canonical_name']} ({r['type']}): {json.dumps(r['metadata'])}"
        for r in entity_rows
    )

    edge_rows = await pool.fetch(
        "SELECT e.edge_type, e.confidence, e.derivation, e.event_date, "
        "src.canonical_name as src_name, dst.canonical_name as dst_name "
        "FROM edge e "
        "JOIN entity src ON e.src = src.id "
        "JOIN entity dst ON e.dst = dst.id "
        "WHERE e.src = ANY($1) OR e.dst = ANY($1)",
        req.entity_ids,
    )
    edge_data = "\n".join(
        f"- {r['src_name']} --[{r['edge_type']} ({r['confidence']:.2f}, {r['derivation']})]--> {r['dst_name']}"
        + (f" ({r['event_date']})" if r["event_date"] else "")
        for r in edge_rows
    )

    chunk_data = "No chunks available (Qdrant not running or no indexed data)."
    try:
        from backend.services.retriever import retrieve
        entity_names = [r["canonical_name"] for r in entity_rows]
        query = " ".join(entity_names)
        results = await retrieve(query, top_k=10)
        if results:
            chunk_data = "\n\n".join(
                f"[{c.get('document_id', '?')}:{c.get('page', '?')}] {c['text']}"
                for c in results
            )
    except Exception as exc:
        logger.warning("Chunk retrieval for hypothesize failed: %s", exc)

    raw = await generate_hypotheses(summaries, edge_data, chunk_data)
    try:
        parsed = json.loads(raw)
        return HypothesizeResponse(**parsed)
    except (json.JSONDecodeError, KeyError):
        return HypothesizeResponse(
            hypotheses=[Hypothesis(
                label="Parse error",
                plausibility="weak",
                evidence=[],
                counter_evidence=[],
                falsifiable_test=raw[:200],
            )]
        )
