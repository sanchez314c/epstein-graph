"""Entity endpoints: list, profile, edges, timeline, documents, narrative, contradictions, gaps."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Query

from backend.db import get_pool
from backend.models import (
    Claim,
    Contradiction,
    Document,
    EdgeBrief,
    EdgeResult,
    EdgeWithNames,
    Entity,
    EntityBrief,
    EntityProfile,
    Insight,
    InsightBrief,
)

router = APIRouter(prefix="/api/entities", tags=["entities"])

_ENTITY_COLS = """
    id, canonical_name, aliases, type, slug, metadata, derivation,
    status, named_in_docs, accused, convicted, created_at, updated_at
"""

_ENTITY_BRIEF_COLS = """
    id, canonical_name, aliases, type, slug, status, named_in_docs, accused, convicted
"""


def _row_to_entity(row: Any) -> Entity:
    return Entity(**{k: row[k] for k in Entity.model_fields if k in row.keys()})


def _row_to_brief(row: Any) -> EntityBrief:
    return EntityBrief(**{k: row[k] for k in EntityBrief.model_fields if k in row.keys()})


@router.get("", response_model=list[EntityBrief], summary="List entities with optional filters")
async def list_entities(
    type: str | None = None,
    q: str | None = None,
    status: str | None = None,
    sort: str | None = None,
    slug: str | None = None,
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
) -> list[EntityBrief]:
    """List entities with optional type, name search, status, and slug filters."""
    pool = get_pool()
    conditions = []
    params: list[Any] = []
    idx = 1

    if slug:
        conditions.append(f"e.slug = ${idx}")
        params.append(slug)
        idx += 1
    if type:
        conditions.append(f"e.type = ${idx}")
        params.append(type)
        idx += 1
    if q:
        conditions.append(f"e.canonical_name ILIKE ${idx}")
        params.append(f"%{q}%")
        idx += 1
    if status:
        conditions.append(f"e.status = ${idx}")
        params.append(status)
        idx += 1

    where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
    if sort == "centrality":
        rows = await pool.fetch(
            f"SELECT {_ENTITY_BRIEF_COLS}, "
            f"(SELECT COUNT(*) FROM edge WHERE src = e.id OR dst = e.id) AS _edge_count "
            f"FROM entity e {where} "
            f"ORDER BY _edge_count DESC LIMIT ${idx} OFFSET ${idx+1}",
            *params, limit, offset,
        )
    else:
        rows = await pool.fetch(
            f"SELECT {_ENTITY_BRIEF_COLS} FROM entity e {where} "
            f"ORDER BY e.canonical_name LIMIT ${idx} OFFSET ${idx+1}",
            *params, limit, offset,
        )
    return [_row_to_brief(r) for r in rows]


@router.get("/by-slug/{slug}", response_model=Entity, summary="Lookup entity by slug")
async def get_entity_by_slug(slug: str) -> Entity:
    """Get full entity by its URL slug."""
    pool = get_pool()
    row = await pool.fetchrow(
        f"SELECT {_ENTITY_COLS} FROM entity WHERE slug = $1", slug
    )
    if not row:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Entity not found")
    return _row_to_entity(row)


@router.get("/{entity_id}", response_model=EntityProfile, summary="Full entity profile with claims and edges")
async def get_entity(entity_id: uuid.UUID) -> EntityProfile:
    """Get full entity profile including claims and connected edges."""
    pool = get_pool()
    entity_row = await pool.fetchrow(
        f"SELECT {_ENTITY_COLS} FROM entity WHERE id = $1", entity_id
    )
    if not entity_row:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Entity not found")

    entity = _row_to_entity(entity_row)

    claims = [
        Claim(**{k: r[k] for k in Claim.model_fields if k in r.keys()})
        for r in await pool.fetch(
            "SELECT * FROM claim WHERE subject = $1 ORDER BY event_date LIMIT 100", entity_id
        )
    ]

    edge_rows = await pool.fetch(
        "SELECT e.*, "
        "src_e.canonical_name as src_name, dst_e.canonical_name as dst_name "
        "FROM edge e "
        "JOIN entity src_e ON e.src = src_e.id "
        "JOIN entity dst_e ON e.dst = dst_e.id "
        "WHERE e.src = $1 OR e.dst = $1 "
        "ORDER BY e.confidence DESC "
        "LIMIT 100",
        entity_id,
    )
    edges = [
        EdgeBrief(
            id=r["id"], src=r["src"], dst=r["dst"], edge_type=r["edge_type"],
            confidence=r["confidence"], derivation=r["derivation"],
            event_date=r["event_date"], metadata=r["metadata"],
        )
        for r in edge_rows
    ]

    return EntityProfile(**entity.model_dump(), claims=claims, edges=edges)


@router.get("/{entity_id}/edges", response_model=EdgeResult, summary="Entity edges with neighbor names")
async def get_entity_edges(
    entity_id: uuid.UUID,
    depth: int = Query(1, ge=1, le=3),
    limit: int = Query(100, ge=1, le=500),
) -> EdgeResult:
    """Get edges for an entity, optionally expanding to N-depth neighbors."""
    pool = get_pool()
    rows = await pool.fetch(
        "SELECT e.*, "
        "src_e.canonical_name as src_name, dst_e.canonical_name as dst_name "
        "FROM edge e "
        "JOIN entity src_e ON e.src = src_e.id "
        "JOIN entity dst_e ON e.dst = dst_e.id "
        "WHERE e.src = $1 OR e.dst = $1 "
        "ORDER BY e.confidence DESC "
        "LIMIT $2",
        entity_id, limit,
    )
    collected = [
        EdgeWithNames(
            id=r["id"], src=r["src"], dst=r["dst"], edge_type=r["edge_type"],
            confidence=r["confidence"], derivation=r["derivation"],
            event_date=r["event_date"], metadata=r["metadata"],
            src_name=r["src_name"], dst_name=r["dst_name"],
        )
        for r in rows
    ]

    if depth > 1 and collected:
        next_ids = set()
        for e in collected:
            next_ids.add(e.src)
            next_ids.add(e.dst)
        next_ids.discard(entity_id)
        for _ in range(depth - 1):
            if not next_ids:
                break
            extra_rows = await pool.fetch(
                "SELECT e.*, "
                "src_e.canonical_name as src_name, dst_e.canonical_name as dst_name "
                "FROM edge e "
                "JOIN entity src_e ON e.src = src_e.id "
                "JOIN entity dst_e ON e.dst = dst_e.id "
                "WHERE e.src = ANY($1) OR e.dst = ANY($1) "
                "ORDER BY e.confidence DESC "
                "LIMIT $2",
                list(next_ids), limit,
            )
            seen_ids = {e.id for e in collected}
            new_next: set[uuid.UUID] = set()
            for r in extra_rows:
                if r["id"] not in seen_ids:
                    collected.append(EdgeWithNames(
                        id=r["id"], src=r["src"], dst=r["dst"], edge_type=r["edge_type"],
                        confidence=r["confidence"], derivation=r["derivation"],
                        event_date=r["event_date"], metadata=r["metadata"],
                        src_name=r["src_name"], dst_name=r["dst_name"],
                    ))
                new_next.add(r["src"])
                new_next.add(r["dst"])
            next_ids = new_next - {e.src for e in collected} - {e.dst for e in collected}

    entity_ids = set()
    for e in collected:
        entity_ids.add(e.src)
        entity_ids.add(e.dst)

    if entity_ids:
        ent_rows = await pool.fetch(
            f"SELECT {_ENTITY_BRIEF_COLS} FROM entity WHERE id = ANY($1)",
            list(entity_ids),
        )
        entities = [_row_to_brief(r) for r in ent_rows]
    else:
        entities = []

    return EdgeResult(edges=collected, entities=entities)


@router.get("/{entity_id}/timeline", summary="Timeline events for this entity (from dated edges)")
async def get_entity_timeline(entity_id: uuid.UUID) -> list[dict]:
    """Get dated edges involving this entity as timeline events."""
    pool = get_pool()
    rows = await pool.fetch(
        "SELECT ed.id, ed.event_date, ed.edge_type, "
        "src_e.canonical_name as src_name, dst_e.canonical_name as dst_name "
        "FROM edge ed "
        "JOIN entity src_e ON ed.src = src_e.id "
        "JOIN entity dst_e ON ed.dst = dst_e.id "
        "WHERE (ed.src = $1 OR ed.dst = $1) "
        "AND ed.event_date IS NOT NULL "
        "AND ed.event_date >= '1900-01-01' AND ed.event_date <= '2026-12-31' "
        "ORDER BY ed.event_date "
        "LIMIT 200",
        entity_id,
    )
    return [
        {
            "id": str(r["id"]),
            "event_date": r["event_date"].isoformat() if r["event_date"] else None,
            "event_type": r["edge_type"],
            "title": f"{(r['edge_type'] or '').replace('_', ' ')}: {r['src_name']} + {r['dst_name']}",
            "description": None,
        }
        for r in rows
    ]


@router.get("/{entity_id}/documents", response_model=list[Document], summary="Documents mentioning this entity")
async def get_entity_documents(entity_id: uuid.UUID) -> list[Document]:
    """Get documents whose chunks reference this entity."""
    pool = get_pool()
    rows = await pool.fetch(
        "SELECT DISTINCT d.* FROM document d "
        "JOIN chunk c ON c.document_id = d.id "
        "WHERE $1 = ANY(c.entities) "
        "ORDER BY d.created_at DESC",
        entity_id,
    )
    return [Document(**{k: r[k] for k in Document.model_fields if k in r.keys()}) for r in rows]


@router.get("/{entity_id}/narrative", response_model=Insight | None, summary="Cached AI narrative for entity")
async def get_entity_narrative(entity_id: uuid.UUID) -> Insight | None:
    """Get the cached AI-generated narrative for an entity, if available."""
    pool = get_pool()
    row = await pool.fetchrow(
        "SELECT * FROM insight WHERE subject = $1 AND insight_type = 'narrative' "
        "ORDER BY generated_at DESC LIMIT 1",
        entity_id,
    )
    if not row:
        return None
    return Insight(**{k: row[k] for k in Insight.model_fields if k in row.keys()})


@router.get("/{entity_id}/contradictions", response_model=list[Contradiction], summary="Contradictions involving entity")
async def get_entity_contradictions(entity_id: uuid.UUID) -> list[Contradiction]:
    """Get contradictions flagged for claims about this entity."""
    pool = get_pool()
    rows = await pool.fetch(
        "SELECT c.* FROM contradiction c "
        "JOIN claim ca ON c.claim_a_id = ca.id "
        "WHERE ca.subject = $1 "
        "ORDER BY c.nli_score DESC",
        entity_id,
    )
    return [Contradiction(**{k: r[k] for k in Contradiction.model_fields if k in r.keys()}) for r in rows]


@router.get("/{entity_id}/gaps", response_model=list[InsightBrief], summary="Detected knowledge gaps for entity")
async def get_entity_gaps(entity_id: uuid.UUID) -> list[InsightBrief]:
    """Get gap detection insights for an entity."""
    pool = get_pool()
    rows = await pool.fetch(
        "SELECT id, insight_type, subject, model, confidence, reviewed_by_human, generated_at "
        "FROM insight WHERE subject = $1 AND insight_type = 'gap' "
        "ORDER BY generated_at DESC",
        entity_id,
    )
    return [InsightBrief(**dict(r)) for r in rows]
