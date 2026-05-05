"""Tests for db.py — database helper functions."""

import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from scripts.ai.db import (
    fetch_entity,
    fetch_entity_edges,
    fetch_entity_names,
    insert_insight,
    insight_exists,
)


class TestFetchEntity:
    def test_found(self):
        cur = MagicMock()
        cur.fetchone.return_value = (
            "uuid-1", "John Doe", ["J. Doe"], "person",
            "john-doe", {"mention_count": 50}, "manual", "published",
        )
        result = fetch_entity(cur, "uuid-1")
        assert result is not None
        assert result["canonical_name"] == "John Doe"
        assert result["type"] == "person"

    def test_not_found(self):
        cur = MagicMock()
        cur.fetchone.return_value = None
        assert fetch_entity(cur, "nonexistent") is None


class TestFetchEntityEdges:
    def test_returns_list_of_dicts(self):
        cur = MagicMock()
        cur.fetchall.return_value = [
            ("e1", "s1", "d1", "traveled_with", 0.8, "direct_quote",
             None, {}, "John", "Jane"),
        ]
        result = fetch_entity_edges(cur, "ent-1")
        assert len(result) == 1
        assert result[0]["edge_type"] == "traveled_with"
        assert result[0]["src_name"] == "John"


class TestFetchEntityNames:
    def test_maps_ids_to_names(self):
        cur = MagicMock()
        cur.fetchall.return_value = [("uuid-1", "John"), ("uuid-2", "Jane")]
        result = fetch_entity_names(cur, ["uuid-1", "uuid-2"])
        assert result == {"uuid-1": "John", "uuid-2": "Jane"}

    def test_empty_list(self):
        cur = MagicMock()
        result = fetch_entity_names(cur, [])
        assert result == {}
        cur.execute.assert_not_called()


class TestInsertInsight:
    def test_insert_returns_id(self):
        cur = MagicMock()
        cur.fetchone.return_value = ("new-insight-id",)
        result = insert_insight(
            cur,
            insight_type="role",
            subject="entity-1",
            content="test content",
            model="claude-opus-4-7",
            prompt_hash="abc123",
            confidence=0.9,
            evidence_refs=["e1", "e2"],
        )
        assert result == "new-insight-id"
        # Verify INSERT was called
        call_args = cur.execute.call_args
        assert "INSERT INTO insight" in call_args[0][0]
        assert "role" in call_args[0][1]


class TestInsightExists:
    def test_exists(self):
        cur = MagicMock()
        cur.fetchone.return_value = (1,)
        assert insight_exists(cur, "hash123") is True

    def test_not_exists(self):
        cur = MagicMock()
        cur.fetchone.return_value = None
        assert insight_exists(cur, "hash123") is False
