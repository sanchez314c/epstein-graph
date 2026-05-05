"""Single event detail endpoint."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, HTTPException

from backend.db import get_pool
from backend.models import Event

router = APIRouter(tags=["events"])


@router.get("/api/events/{event_id}", response_model=Event, summary="Event detail by ID")
async def get_event(event_id: uuid.UUID) -> Event:
    """Get full details for a single event."""
    pool = get_pool()
    row = await pool.fetchrow("SELECT * FROM event WHERE id = $1", event_id)
    if not row:
        raise HTTPException(status_code=404, detail="Event not found")
    return Event(**{k: row[k] for k in Event.model_fields if k in row.keys()})
