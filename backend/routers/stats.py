"""Global stats endpoint for landing page."""

from __future__ import annotations

from fastapi import APIRouter

from backend.db import get_pool
from backend.models import Stats

router = APIRouter(tags=["stats"])


@router.get("/api/stats", response_model=Stats, summary="Global corpus statistics")
async def get_stats() -> Stats:
    """Return aggregate counts across all tables and entity type breakdown."""
    pool = get_pool()
    async with pool.acquire() as conn:
        counts = await conn.fetchrow(
            "SELECT "
            "(SELECT count(*) FROM entity) as entity_count, "
            "(SELECT count(*) FROM edge) as edge_count, "
            "(SELECT count(*) FROM claim) as claim_count, "
            "(SELECT count(*) FROM document) as document_count, "
            "(SELECT count(*) FROM event) as event_count, "
            "(SELECT count(*) FROM insight) as insight_count, "
            "(SELECT count(*) FROM community) as community_count"
        )
        type_rows = await conn.fetch(
            "SELECT type, count(*) as cnt FROM entity GROUP BY type ORDER BY cnt DESC"
        )
    entity_types = {r["type"]: r["cnt"] for r in type_rows}
    return Stats(
        entity_count=counts["entity_count"],
        edge_count=counts["edge_count"],
        claim_count=counts["claim_count"],
        document_count=counts["document_count"],
        event_count=counts["event_count"],
        insight_count=counts["insight_count"],
        community_count=counts["community_count"],
        entity_types=entity_types,
    )
