"""Tests for entity API endpoints."""

from __future__ import annotations

import pytest


pytestmark = pytest.mark.asyncio


async def test_list_entities(client):
    """GET /api/entities returns list of entities."""
    resp = await client.get("/api/entities")
    assert resp.status_code == 200
    data = resp.json()
    assert isinstance(data, list)
    assert len(data) >= 3
    assert data[0]["canonical_name"] in ("Test Person", "Test Org", "Test Place")


async def test_list_entities_filter_type(client):
    """GET /api/entities?type=person returns only persons."""
    resp = await client.get("/api/entities?type=person")
    assert resp.status_code == 200
    data = resp.json()
    assert all(e["type"] == "person" for e in data)
    assert any(e["slug"] == "test-person" for e in data)


async def test_list_entities_search(client):
    """GET /api/entities?q=Org filters by name."""
    resp = await client.get("/api/entities?q=Org")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) >= 1
    assert any("Org" in e["canonical_name"] for e in data)


async def test_list_entities_limit(client):
    """GET /api/entities?limit=1 returns at most 1 entity."""
    resp = await client.get("/api/entities?limit=1")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) <= 1


async def test_get_entity_by_id(client):
    """GET /api/entities/{id} returns full profile."""
    list_resp = await client.get("/api/entities?limit=1")
    entity_id = list_resp.json()[0]["id"]
    resp = await client.get(f"/api/entities/{entity_id}")
    assert resp.status_code == 200
    data = resp.json()
    assert data["id"] == entity_id
    assert "canonical_name" in data
    assert "claims" in data
    assert "edges" in data


async def test_get_entity_not_found(client):
    """GET /api/entities/{bad_id} returns 404."""
    resp = await client.get("/api/entities/00000000-0000-0000-0000-000000000000")
    assert resp.status_code == 404


async def test_get_entity_edges(client):
    """GET /api/entities/{id}/edges returns edges with names."""
    list_resp = await client.get("/api/entities?slug=test-person")
    entities = list_resp.json()
    if not entities:
        pytest.skip("No test-person entity")
    entity_id = entities[0]["id"]
    resp = await client.get(f"/api/entities/{entity_id}/edges")
    assert resp.status_code == 200
    data = resp.json()
    assert isinstance(data, list)
    if data:
        assert "src_name" in data[0]
        assert "dst_name" in data[0]


async def test_get_entity_timeline(client):
    """GET /api/entities/{id}/timeline returns events."""
    list_resp = await client.get("/api/entities?limit=1")
    entity_id = list_resp.json()[0]["id"]
    resp = await client.get(f"/api/entities/{entity_id}/timeline")
    assert resp.status_code == 200
    assert isinstance(resp.json(), list)


async def test_get_entity_documents(client):
    """GET /api/entities/{id}/documents returns docs."""
    list_resp = await client.get("/api/entities?limit=1")
    entity_id = list_resp.json()[0]["id"]
    resp = await client.get(f"/api/entities/{entity_id}/documents")
    assert resp.status_code == 200
    assert isinstance(resp.json(), list)


async def test_get_entity_narrative(client):
    """GET /api/entities/{id}/narrative returns cached insight or null."""
    list_resp = await client.get("/api/entities?type=person&limit=1")
    entity_id = list_resp.json()[0]["id"]
    resp = await client.get(f"/api/entities/{entity_id}/narrative")
    assert resp.status_code == 200


async def test_get_entity_contradictions(client):
    """GET /api/entities/{id}/contradictions returns list."""
    list_resp = await client.get("/api/entities?limit=1")
    entity_id = list_resp.json()[0]["id"]
    resp = await client.get(f"/api/entities/{entity_id}/contradictions")
    assert resp.status_code == 200
    assert isinstance(resp.json(), list)


async def test_get_entity_gaps(client):
    """GET /api/entities/{id}/gaps returns gap insights."""
    list_resp = await client.get("/api/entities?type=person&limit=1")
    entity_id = list_resp.json()[0]["id"]
    resp = await client.get(f"/api/entities/{entity_id}/gaps")
    assert resp.status_code == 200
    assert isinstance(resp.json(), list)


async def test_list_entities_status_filter(client):
    """GET /api/entities?status=published returns only published entities."""
    resp = await client.get("/api/entities?status=published")
    assert resp.status_code == 200
    data = resp.json()
    assert all(e["status"] == "published" for e in data)
