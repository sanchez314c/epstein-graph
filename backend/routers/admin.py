"""Admin endpoints — review requests, content moderation."""

from __future__ import annotations

from fastapi import APIRouter

from backend.db import get_pool
from backend.models import ReviewRequestCreate, ReviewRequestOut

router = APIRouter(tags=["admin"])


@router.post("/api/review-request", response_model=ReviewRequestOut, summary="Submit a review/takedown request")
async def create_review_request(req: ReviewRequestCreate) -> ReviewRequestOut:
    """Submit a review or takedown request for an entity.

    Requests are inserted into the review queue with 'pending' status
    and are reviewed by administrators within 48 hours.
    """
    pool = get_pool()
    row = await pool.fetchrow(
        "INSERT INTO review_request (entity_id, requester_email, reason) "
        "VALUES ($1, $2, $3) RETURNING *",
        req.entity_id, req.email, req.reason,
    )
    return ReviewRequestOut(**{k: row[k] for k in ReviewRequestOut.model_fields if k in row.keys()})
