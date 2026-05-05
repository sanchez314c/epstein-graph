"""Unit tests for Historian tool handlers.

Uses the test DB from conftest.py.
Tests: tool_search_text (Epstein resolves), tool_get_entity, tool_traverse_graph.
"""

from __future__ import annotations

import asyncio
import uuid

import asyncpg
import pytest
import pytest_asyncio

from backend.config import settings
from backend.db import init_pool, close_pool, get_pool
from backend.services.tools import (
    tool_search_text,
    tool_get_entity,
    tool_traverse_graph,
    tool_get_edges,
    tool_get_document,
    tool_get_contradictions,
    tool_get_community,
    execute_tool,
)

pytestmark = pytest.mark.asyncio

TEST_DB_DSN = settings.test_database_url


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest_asyncio.fixture
async def conn(db_pool):
    """Single asyncpg connection from the test pool for direct tool tests."""
    async with db_pool.acquire() as c:
        yield c


@pytest_asyncio.fixture
async def epstein_entity_id(conn):
    """Insert an 'Epstein' entity for testing and return its id. Cleaned up after."""
    eid = str(uuid.uuid4())
    await conn.execute(
        """
        INSERT INTO entity (id, canonical_name, aliases, type, slug, status)
        VALUES ($1, 'Jeffrey Epstein', ARRAY['Epstein', 'JPE'], 'person', $2, 'published')
        ON CONFLICT (slug) DO NOTHING
        """,
        eid,
        f"jeffrey-epstein-{eid[:8]}",
    )
    # Re-fetch actual id in case ON CONFLICT hit
    row = await conn.fetchrow(
        "SELECT id FROM entity WHERE canonical_name = 'Jeffrey Epstein' LIMIT 1"
    )
    yield str(row["id"])
    # cleanup handled by session teardown in conftest


@pytest_asyncio.fixture
async def epstein_with_edge(conn, epstein_entity_id):
    """Insert a second entity and an edge from Epstein to it."""
    eid2 = str(uuid.uuid4())
    await conn.execute(
        """
        INSERT INTO entity (id, canonical_name, type, slug, status)
        VALUES ($1, 'Ghislaine Maxwell', 'person', $2, 'published')
        ON CONFLICT (slug) DO NOTHING
        """,
        eid2,
        f"ghislaine-maxwell-{eid2[:8]}",
    )
    row2 = await conn.fetchrow(
        "SELECT id FROM entity WHERE canonical_name = 'Ghislaine Maxwell' LIMIT 1"
    )
    neighbor_id = str(row2["id"])

    edge_id = str(uuid.uuid4())
    await conn.execute(
        """
        INSERT INTO edge (id, src, dst, edge_type, confidence, derivation)
        VALUES ($1, $2, $3, 'associates_with', 0.95, 'direct_quote')
        """,
        edge_id,
        epstein_entity_id,
        neighbor_id,
    )
    return epstein_entity_id, neighbor_id, edge_id


# ---------------------------------------------------------------------------
# test_search_text
# ---------------------------------------------------------------------------


async def test_search_text_epstein_resolves(conn, epstein_entity_id):
    """'Jeffrey Epstein' fuzzy search resolves to the Epstein entity."""
    result = await tool_search_text(query="Jeffrey Epstein", conn=conn)
    assert "results" in result
    assert result["count"] >= 1
    ids = [r["entity_id"] for r in result["results"]]
    assert epstein_entity_id in ids


async def test_search_text_alias_resolves(conn, epstein_entity_id):
    """Alias 'Epstein' also resolves via pg_trgm."""
    result = await tool_search_text(query="Epstein", conn=conn)
    assert result["count"] >= 1


async def test_search_text_type_filter(conn, epstein_entity_id):
    """entity_type filter restricts results to that type."""
    result = await tool_search_text(query="Epstein", entity_type="person", conn=conn)
    for r in result["results"]:
        assert r["type"] == "person"


async def test_search_text_no_match(conn):
    """Totally unrelated query returns empty or low-sim results (no error)."""
    result = await tool_search_text(query="xyzqqqnonexistent", conn=conn)
    assert "results" in result
    assert "count" in result


# ---------------------------------------------------------------------------
# test_get_entity
# ---------------------------------------------------------------------------


async def test_get_entity_returns_row(conn, epstein_entity_id):
    """get_entity returns the full row for a valid entity."""
    result = await tool_get_entity(entity_id=epstein_entity_id, conn=conn)
    assert "error" not in result
    assert result["id"] == epstein_entity_id
    assert result["canonical_name"] == "Jeffrey Epstein"
    assert result["type"] == "person"
    assert "aliases" in result
    assert "top_edges" in result


async def test_get_entity_includes_edges(conn, epstein_with_edge):
    """get_entity top_edges includes edges when they exist."""
    epstein_id, neighbor_id, edge_id = epstein_with_edge
    result = await tool_get_entity(entity_id=epstein_id, conn=conn)
    assert "top_edges" in result
    edge_ids = [e["id"] for e in result["top_edges"]]
    assert edge_id in edge_ids


async def test_get_entity_missing(conn):
    """Non-existent entity returns error dict."""
    fake_id = str(uuid.uuid4())
    result = await tool_get_entity(entity_id=fake_id, conn=conn)
    assert "error" in result


# ---------------------------------------------------------------------------
# test_traverse_graph
# ---------------------------------------------------------------------------


async def test_traverse_graph_depth1_returns_nodes(conn, epstein_with_edge):
    """BFS depth=1 from Epstein returns node list including the neighbor."""
    epstein_id, neighbor_id, edge_id = epstein_with_edge
    result = await tool_traverse_graph(
        seed_entity_id=epstein_id, depth=1, conn=conn
    )
    assert "nodes" in result
    assert "edges" in result
    node_ids = [n["id"] for n in result["nodes"]]
    assert epstein_id in node_ids
    assert neighbor_id in node_ids


async def test_traverse_graph_returns_edge(conn, epstein_with_edge):
    """BFS returns the edge connecting seed to neighbor."""
    epstein_id, neighbor_id, edge_id = epstein_with_edge
    result = await tool_traverse_graph(
        seed_entity_id=epstein_id, depth=1, conn=conn
    )
    edge_ids = [e["id"] for e in result["edges"]]
    assert edge_id in edge_ids


async def test_traverse_graph_depth_cap(conn, epstein_entity_id):
    """depth > 3 is silently capped to 3 (no error)."""
    result = await tool_traverse_graph(
        seed_entity_id=epstein_entity_id, depth=99, conn=conn
    )
    assert "nodes" in result


async def test_traverse_graph_target_path(conn, epstein_with_edge):
    """With target_entity_id set, returns a path instead of subgraph."""
    epstein_id, neighbor_id, edge_id = epstein_with_edge
    result = await tool_traverse_graph(
        seed_entity_id=epstein_id,
        depth=2,
        target_entity_id=neighbor_id,
        conn=conn,
    )
    assert "path" in result
    assert epstein_id in result["path"]
    assert neighbor_id in result["path"]


async def test_traverse_graph_no_path(conn, epstein_entity_id):
    """Unreachable target returns path=None without error."""
    fake_target = str(uuid.uuid4())
    result = await tool_traverse_graph(
        seed_entity_id=epstein_entity_id,
        depth=2,
        target_entity_id=fake_target,
        conn=conn,
    )
    assert "path" in result
    assert result["path"] is None


# ---------------------------------------------------------------------------
# execute_tool dispatcher
# ---------------------------------------------------------------------------


async def test_execute_tool_unknown_name(conn):
    """Unknown tool name returns error dict without raising."""
    result = await execute_tool("nonexistent_tool", {}, conn)
    assert "error" in result


async def test_execute_tool_search_text(conn, epstein_entity_id):
    """execute_tool dispatches search_text correctly. Uses epstein_entity_id fixture."""
    result = await execute_tool("search_text", {"query": "Jeffrey Epstein"}, conn)
    assert "results" in result
    assert result["count"] >= 1
