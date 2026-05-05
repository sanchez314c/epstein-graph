"""Insights endpoints — AI-generated analysis results."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, HTTPException, Query

from backend.db import get_pool
from backend.models import Insight, InsightBrief

router = APIRouter(prefix="/api/insights", tags=["insights"])


@router.get("", response_model=list[InsightBrief], summary="List insights with optional filters")
async def list_insights(
    type: str | None = None,
    subject: uuid.UUID | None = None,
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
) -> list[InsightBrief]:
    """Return AI-generated insights filtered by type and subject entity."""
    pool = get_pool()
    conditions = []
    params: list = []
    idx = 1

    if type:
        conditions.append(f"insight_type = ${idx}")
        params.append(type)
        idx += 1
    if subject:
        conditions.append(f"subject = ${idx}")
        params.append(subject)
        idx += 1

    where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
    rows = await pool.fetch(
        f"SELECT id, insight_type, subject, model, confidence, reviewed_by_human, generated_at "
        f"FROM insight {where} ORDER BY generated_at DESC LIMIT ${idx} OFFSET ${idx+1}",
        *params, limit, offset,
    )
    return [InsightBrief(**dict(r)) for r in rows]


@router.get("/{insight_id}", response_model=Insight, summary="Insight detail by ID")
async def get_insight(insight_id: uuid.UUID) -> Insight:
    """Get full insight including content and evidence references."""
    pool = get_pool()
    row = await pool.fetchrow("SELECT * FROM insight WHERE id = $1", insight_id)
    if not row:
        raise HTTPException(status_code=404, detail="Insight not found")
    return Insight(**{k: row[k] for k in Insight.model_fields if k in row.keys()})
