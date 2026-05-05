"""Tests for health and stats endpoints."""

from __future__ import annotations

import pytest


pytestmark = pytest.mark.asyncio


async def test_health(client):
    """GET /api/health returns status."""
    resp = await client.get("/api/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] in ("ok", "degraded")
    assert data["db"] == "ok"


async def test_health_schema(client):
    """Health response has required fields."""
    resp = await client.get("/api/health")
    data = resp.json()
    assert "status" in data
    assert "db" in data
    assert "qdrant" in data


async def test_stats(client):
    """GET /api/stats returns aggregate counts."""
    resp = await client.get("/api/stats")
    assert resp.status_code == 200
    data = resp.json()
    assert data["entity_count"] >= 3
    assert data["edge_count"] >= 1
    assert data["claim_count"] >= 0
    assert data["document_count"] >= 1
    assert "entity_types" in data
    assert isinstance(data["entity_types"], dict)


async def test_stats_entity_types(client):
    """Stats include entity type breakdown."""
    resp = await client.get("/api/stats")
    data = resp.json()
    types = data["entity_types"]
    assert "person" in types
    assert types["person"] >= 1
