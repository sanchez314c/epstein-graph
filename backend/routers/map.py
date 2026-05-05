"""Map endpoint — geographic points from entities with location data."""

from __future__ import annotations

from datetime import date
from typing import Any

from fastapi import APIRouter, HTTPException

from backend.db import get_pool
from backend.models import MapPoint, MapResponse

router = APIRouter(tags=["map"])


@router.get("/api/map", response_model=MapResponse, summary="Geographic data for map visualization")
async def get_map(
    bounds: str | None = None,
    from_date: date | None = None,
    to_date: date | None = None,
) -> MapResponse:
    """Return place entities with coordinates for map display.

    Entities of type 'place' with lat/lng in metadata are returned as map points.
    Bounds format: 'sw_lat,sw_lng,ne_lat,ne_lng'.
    """
    pool = get_pool()
    conditions = ["e.type = 'place'", "e.metadata->>'lat' IS NOT NULL", "e.metadata->>'lng' IS NOT NULL"]
    params: list[Any] = []
    idx = 1

    if bounds:
        try:
            parts = [float(x) for x in bounds.split(",")]
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid bounds format, expected: sw_lat,sw_lng,ne_lat,ne_lng")
        if len(parts) == 4:
            conditions.extend([
                f"(e.metadata->>'lat')::float >= ${idx}",
                f"(e.metadata->>'lat')::float <= ${idx+1}",
                f"(e.metadata->>'lng')::float >= ${idx+2}",
                f"(e.metadata->>'lng')::float <= ${idx+3}",
            ])
            params.extend(parts)
            idx += 4

    where = f"WHERE {' AND '.join(conditions)}"

    rows = await pool.fetch(
        f"SELECT e.id, e.canonical_name, e.type, e.metadata, "
        f"(SELECT count(*) FROM event ev WHERE ev.location_entity_id = e.id) as event_count "
        f"FROM entity e {where}",
        *params,
    )
    points = [
        MapPoint(
            entity_id=r["id"],
            name=r["canonical_name"],
            type=r["type"],
            lat=r["metadata"].get("lat"),
            lng=r["metadata"].get("lng"),
            event_count=r["event_count"],
        )
        for r in rows
    ]
    return MapResponse(points=points)
