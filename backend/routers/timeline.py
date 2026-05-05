"""Timeline endpoint — derives temporal events from dated edges (event/claim tables lack dates)."""

from __future__ import annotations

import uuid
from datetime import date
from html import escape as html_escape
from typing import Any

from fastapi import APIRouter, HTTPException, Query

from backend.db import get_pool

router = APIRouter(tags=["timeline"])


@router.get("/api/timeline", summary="Timeline events derived from dated edges")
async def get_timeline(
    entities: str | None = None,
    from_date: date | None = Query(None, alias="from"),
    to_date: date | None = Query(None, alias="to"),
    limit: int = Query(500, ge=1, le=2000),
    offset: int = Query(0, ge=0),
) -> dict:
    """Return vis-timeline compatible events from edges with dates."""
    pool = get_pool()
    conditions = [
        "ed.event_date IS NOT NULL",
        "ed.event_date >= '1900-01-01'",
        "ed.event_date <= '2026-12-31'",
    ]
    params: list[Any] = []
    idx = 1

    if entities:
        try:
            entity_ids = [uuid.UUID(e.strip()) for e in entities.split(",") if e.strip()]
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid UUID in entities parameter")
        conditions.append(f"(ed.src = ANY(${idx}) OR ed.dst = ANY(${idx}))")
        params.append(entity_ids)
        idx += 1

    if from_date:
        conditions.append(f"ed.event_date >= ${idx}")
        params.append(from_date)
        idx += 1
    if to_date:
        conditions.append(f"ed.event_date <= ${idx}")
        params.append(to_date)
        idx += 1

    where = f"WHERE {' AND '.join(conditions)}"

    rows = await pool.fetch(
        f"SELECT ed.id, ed.event_date, ed.edge_type, ed.confidence, "
        f"src_e.canonical_name as src_name, src_e.type as src_type, "
        f"dst_e.canonical_name as dst_name, dst_e.type as dst_type "
        f"FROM edge ed "
        f"JOIN entity src_e ON ed.src = src_e.id "
        f"JOIN entity dst_e ON ed.dst = dst_e.id "
        f"{where} "
        f"ORDER BY ed.event_date "
        f"LIMIT ${idx} OFFSET ${idx+1}",
        *params, limit, offset,
    )

    events = []
    for r in rows:
        edge_type = html_escape((r["edge_type"] or "").replace("_", " "))
        content = f"<b>{html_escape(r['src_name'])}</b> {edge_type} <b>{html_escape(r['dst_name'])}</b>"

        events.append({
            "id": str(r["id"]),
            "start": r["event_date"].isoformat(),
            "content": content,
            "group": r["src_type"] or "person",
            "type": "box",
            "className": f"timeline-{r['src_type'] or 'person'}",
        })

    return {"events": events}
