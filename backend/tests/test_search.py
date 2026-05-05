"""Tests for search endpoint."""

from __future__ import annotations

import pytest


pytestmark = pytest.mark.asyncio


async def test_literal_search(client):
    """POST /api/search with literal mode returns results."""
    resp = await client.post("/api/search", json={
        "q": "Test Person",
        "mode": "literal",
    })
    assert resp.status_code == 200
    data = resp.json()
    assert "chunks" in data
    assert "total" in data
    assert data["mode"] == "literal"


async def test_semantic_search(client):
    """POST /api/search with semantic mode returns results (may be empty if qdrant down)."""
    resp = await client.post("/api/search", json={
        "q": "Who is Test Person?",
        "mode": "semantic",
    })
    assert resp.status_code == 200
    data = resp.json()
    assert "chunks" in data
    assert data["mode"] == "semantic"


async def test_search_default_mode(client):
    """POST /api/search without mode defaults to literal."""
    resp = await client.post("/api/search", json={
        "q": "test query",
    })
    assert resp.status_code == 200
    assert resp.json()["mode"] == "literal"


async def test_search_with_filters(client):
    """POST /api/search passes filters through."""
    resp = await client.post("/api/search", json={
        "q": "test",
        "mode": "literal",
        "filters": {"type": "person"},
    })
    assert resp.status_code == 200


async def test_search_result_schema(client):
    """Search results have correct schema."""
    resp = await client.post("/api/search", json={
        "q": "test",
        "mode": "literal",
    })
    data = resp.json()
    if data["chunks"]:
        chunk = data["chunks"][0]
        assert "id" in chunk
        assert "text" in chunk
