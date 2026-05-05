"""Tests for ai_role_inference.py — role classification logic."""

import hashlib
import json
import sys
from datetime import date
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from scripts.ai.ai_role_inference import (
    _build_edge_list,
    _make_prompt_hash,
    infer_one,
    run_all,
    MODEL,
)


class TestBuildEdgeList:
    def test_outgoing_edge(self):
        edges = [{
            "id": "e1", "src": "ent-1", "dst": "ent-2",
            "edge_type": "traveled_with", "confidence": 0.8,
            "event_date": date(1999, 6, 1),
        }]
        result = _build_edge_list("ent-1", edges, {"ent-2": "Jane Smith"})
        assert "→" in result
        assert "Jane Smith" in result
        assert "traveled_with" in result
        assert "1999-06-01" in result

    def test_incoming_edge(self):
        edges = [{
            "id": "e2", "src": "ent-3", "dst": "ent-1",
            "edge_type": "employed_by", "confidence": 0.9,
            "event_date": date(2000, 1, 1),
        }]
        result = _build_edge_list("ent-1", edges, {"ent-3": "Acme Corp"})
        assert "←" in result
        assert "Acme Corp" in result

    def test_no_date_shows_unknown(self):
        edges = [{
            "id": "e3", "src": "ent-1", "dst": "ent-2",
            "edge_type": "associated_with", "confidence": 0.5,
            "event_date": None,
        }]
        result = _build_edge_list("ent-1", edges, {"ent-2": "Bob"})
        assert "unknown date" in result


class TestPromptHash:
    def test_deterministic(self):
        h1 = _make_prompt_hash("ent-1", ["e1", "e2"])
        h2 = _make_prompt_hash("ent-1", ["e1", "e2"])
        assert h1 == h2

    def test_order_independent(self):
        h1 = _make_prompt_hash("ent-1", ["e1", "e2"])
        h2 = _make_prompt_hash("ent-1", ["e2", "e1"])
        assert h1 == h2

    def test_different_inputs_different_hash(self):
        h1 = _make_prompt_hash("ent-1", ["e1"])
        h2 = _make_prompt_hash("ent-1", ["e2"])
        assert h1 != h2

    def test_sha256_length(self):
        h = _make_prompt_hash("ent-1", ["e1"])
        assert len(h) == 64


class TestInferOne:
    @patch("scripts.ai.ai_role_inference.insight_exists", return_value=False)
    @patch("scripts.ai.ai_role_inference.call_claude_structured")
    @patch("scripts.ai.ai_role_inference.fetch_entity_names")
    @patch("scripts.ai.ai_role_inference.fetch_entity_edges")
    @patch("scripts.ai.ai_role_inference.get_conn")
    def test_full_flow(self, mock_conn_fn, mock_edges, mock_names, mock_claude, mock_exists):
        mock_conn = MagicMock()
        mock_cur = MagicMock()
        mock_conn.cursor.return_value.__enter__ = MagicMock(return_value=mock_cur)
        mock_conn.cursor.return_value.__exit__ = MagicMock(return_value=False)
        mock_conn_fn.return_value = mock_conn

        mock_edges.return_value = [{
            "id": "e1", "src": "ent-1", "dst": "ent-2",
            "edge_type": "traveled_with", "confidence": 0.8,
            "derivation": "co_occurrence_inferred",
            "event_date": date(1999, 6, 1), "metadata": {},
            "src_name": "John Doe", "dst_name": "Jane Smith",
        }]
        mock_names.return_value = {"ent-2": "Jane Smith"}

        # fetchone side_effect: entity query → INSERT RETURNING
        mock_cur.fetchone.side_effect = [
            ("John Doe", {"mention_count": 50}),  # entity query
            ("insight-uuid-123",),                  # INSERT RETURNING
        ]

        mock_claude.return_value = {
            "role": "associate",
            "confidence": 0.75,
            "rationale": "Connected via traveled_with edges.",
        }

        result = infer_one("ent-1")

        assert result is not None
        assert result["role"] == "associate"
        assert result["confidence"] == 0.75
        # Verify insert_insight was called
        insert_call = mock_cur.execute.call_args_list[-1]
        assert "INSERT INTO insight" in str(insert_call)
        assert "role" in str(insert_call)

    @patch("scripts.ai.ai_role_inference.fetch_entity_edges", return_value=[])
    @patch("scripts.ai.ai_role_inference.get_conn")
    def test_no_edges_skips(self, mock_conn_fn, mock_edges):
        mock_conn = MagicMock()
        mock_cur = MagicMock()
        mock_conn.cursor.return_value.__enter__ = MagicMock(return_value=mock_cur)
        mock_conn.cursor.return_value.__exit__ = MagicMock(return_value=False)
        mock_conn_fn.return_value = mock_conn

        result = infer_one("ent-1")
        assert result is None

    @patch("scripts.ai.ai_role_inference.insight_exists", return_value=True)
    @patch("scripts.ai.ai_role_inference.fetch_entity_edges")
    @patch("scripts.ai.ai_role_inference.get_conn")
    def test_idempotent_skip(self, mock_conn_fn, mock_edges, mock_exists):
        mock_conn = MagicMock()
        mock_cur = MagicMock()
        mock_conn.cursor.return_value.__enter__ = MagicMock(return_value=mock_cur)
        mock_conn.cursor.return_value.__exit__ = MagicMock(return_value=False)
        mock_conn_fn.return_value = mock_conn

        mock_edges.return_value = [{
            "id": "e1", "src": "ent-1", "dst": "ent-2",
            "edge_type": "traveled_with", "confidence": 0.8,
            "derivation": "co_occurrence_inferred",
            "event_date": date(1999, 6, 1), "metadata": {},
            "src_name": "John", "dst_name": "Jane",
        }]

        # Set up fetchone for entity query, then insight_exists returns True
        mock_cur.fetchone.side_effect = [("John Doe", {"mention_count": 50})]

        result = infer_one("ent-1")
        assert result is None


class TestModelConstant:
    def test_model_is_opus(self):
        assert MODEL == "claude-opus-4-7"
