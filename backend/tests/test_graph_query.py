"""Tests for graph query endpoint."""

from __future__ import annotations

import pytest


pytestmark = pytest.mark.asyncio


async def test_graph_basic(client):
    """GET /api/graph returns nodes and edges."""
    resp = await client.get("/api/graph?limit=50")
    assert resp.status_code == 200
    data = resp.json()
    assert "nodes" in data
    assert "edges" in data
    assert isinstance(data["nodes"], list)
    assert isinstance(data["edges"], list)
    assert len(data["nodes"]) >= 1


async def test_graph_with_depth(client):
    """GET /api/graph?depth=2 expands from seeds."""
    list_resp = await client.get("/api/entities?limit=2")
    entities = list_resp.json()
    seeds = ",".join(e["id"] for e in entities)
    resp = await client.get(f"/api/graph?seeds={seeds}&depth=2")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["nodes"]) >= 2
    assert all("id" in n for n in data["nodes"])
    assert all("label" in n for n in data["nodes"])
    assert all("type" in n for n in data["nodes"])


async def test_graph_node_schema(client):
    """Graph nodes have required fields."""
    resp = await client.get("/api/graph?limit=5")
    data = resp.json()
    if data["nodes"]:
        node = data["nodes"][0]
        assert "id" in node
        assert "label" in node
        assert "type" in node
        assert "status" in node


async def test_graph_edge_schema(client):
    """Graph edges have required fields."""
    resp = await client.get("/api/graph?limit=50")
    data = resp.json()
    if data["edges"]:
        edge = data["edges"][0]
        assert "id" in edge
        assert "source" in edge
        assert "target" in edge
        assert "edge_type" in edge
        assert "confidence" in edge
        assert "derivation" in edge


async def test_graph_confidence_filter(client):
    """GET /api/graph?min_confidence=0.8 filters edges."""
    resp = await client.get("/api/graph?limit=50&min_confidence=0.8")
    assert resp.status_code == 200
    data = resp.json()
    for edge in data["edges"]:
        assert edge["confidence"] >= 0.8


async def test_graph_type_filter(client):
    """GET /api/graph?type=person returns only person nodes (no seeds)."""
    resp = await client.get("/api/graph?type=person&limit=10")
    assert resp.status_code == 200
    data = resp.json()
    for node in data["nodes"]:
        assert node["type"] == "person"


async def test_graph_depth_limit(client):
    """depth > 4 is rejected (or clamped)."""
    resp = await client.get("/api/graph?depth=5&limit=10")
    assert resp.status_code == 422


async def test_graph_empty_seeds(client):
    """Empty seeds returns all entities up to limit."""
    resp = await client.get("/api/graph?seeds=&limit=5")
    assert resp.status_code == 200
