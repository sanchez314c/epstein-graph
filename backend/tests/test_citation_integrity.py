"""Tests for citation integrity — every claim should have valid source spans."""

from __future__ import annotations

import pytest


pytestmark = pytest.mark.asyncio


async def test_claims_have_sources(db_pool):
    """All claims in the DB have source_doc_id populated."""
    rows = await db_pool.fetch(
        "SELECT id FROM claim WHERE source_doc_id IS NULL LIMIT 100"
    )
    assert len(rows) == 0, f"Found {len(rows)} claims without source_doc_id"


async def test_claims_confidence_range(db_pool):
    """All claims have confidence between 0 and 1."""
    rows = await db_pool.fetch(
        "SELECT id, confidence FROM claim WHERE confidence < 0 OR confidence > 1 LIMIT 100"
    )
    assert len(rows) == 0, f"Found {len(rows)} claims with out-of-range confidence"


async def test_edges_have_valid_entities(db_pool):
    """All edges reference existing entities."""
    rows = await db_pool.fetch(
        "SELECT e.id FROM edge e "
        "LEFT JOIN entity src ON e.src = src.id "
        "LEFT JOIN entity dst ON e.dst = dst.id "
        "WHERE src.id IS NULL OR dst.id IS NULL LIMIT 100"
    )
    assert len(rows) == 0, f"Found {len(rows)} edges with missing entity references"


async def test_entities_have_valid_status(db_pool):
    """All entities have a valid status value."""
    valid_statuses = {"published", "under_review", "redacted_victim", "takedown_requested"}
    rows = await db_pool.fetch("SELECT DISTINCT status FROM entity")
    statuses = {r["status"] for r in rows}
    assert statuses.issubset(valid_statuses), f"Invalid statuses found: {statuses - valid_statuses}"


async def test_entity_slugs_unique(db_pool):
    """Entity slugs are unique in the database."""
    row = await db_pool.fetchrow(
        "SELECT count(*) as total, count(DISTINCT slug) as unique_slugs FROM entity"
    )
    assert row["total"] == row["unique_slugs"], "Duplicate slugs found in entity table"
