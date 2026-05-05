"""Community detection results endpoints."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from backend.db import get_pool
from backend.models import Community, CommunityDetail, EntityBrief

router = APIRouter(prefix="/api/communities", tags=["communities"])


@router.get("", response_model=list[Community], summary="List all communities")
async def list_communities() -> list[Community]:
    """Return all detected communities with member lists."""
    pool = get_pool()
    rows = await pool.fetch("SELECT * FROM community ORDER BY id")
    return [Community(**{k: r[k] for k in Community.model_fields if k in r.keys()}) for r in rows]


@router.get("/{community_id}", response_model=CommunityDetail, summary="Community detail with member entities")
async def get_community(community_id: int) -> CommunityDetail:
    """Get community details including resolved member entities."""
    pool = get_pool()
    row = await pool.fetchrow("SELECT * FROM community WHERE id = $1", community_id)
    if not row:
        raise HTTPException(status_code=404, detail="Community not found")

    community = Community(**{k: row[k] for k in Community.model_fields if k in row.keys()})
    members = community.members

    if members:
        entity_rows = await pool.fetch(
            "SELECT id, canonical_name, aliases, type, slug, status, named_in_docs, accused, convicted "
            "FROM entity WHERE id = ANY($1)",
            members,
        )
        member_entities = [EntityBrief(**dict(r)) for r in entity_rows]
    else:
        member_entities = []

    return CommunityDetail(
        **community.model_dump(),
        member_entities=member_entities,
    )
