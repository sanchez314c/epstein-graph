"""Health check endpoint — verifies DB and Qdrant connectivity."""

from __future__ import annotations

from fastapi import APIRouter

from backend.db import get_pool
from backend.models import HealthResponse
from backend.services.qdrant_client import is_available as qdrant_available

router = APIRouter(tags=["health"])


@router.get("/api/health", response_model=HealthResponse, summary="System health check")
async def health_check() -> HealthResponse:
    """Return system health status including DB and Qdrant connectivity."""
    pool = get_pool()
    try:
        async with pool.acquire() as conn:
            await conn.fetchval("SELECT 1")
        db_status = "ok"
    except Exception as e:
        db_status = f"error: {e}"

    qdrant_status = "ok" if qdrant_available() else "unavailable"

    return HealthResponse(
        status="ok" if db_status == "ok" else "degraded",
        db=db_status,
        qdrant=qdrant_status,
    )
