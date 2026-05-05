"""Tests for ai_narrative_generator.py — narrative generation logic."""

import sys
from datetime import date
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from scripts.ai.ai_narrative_generator import (
    _build_evidence_list,
    _make_prompt_hash,
    generate_one,
    MIN_EDGES,
)


class TestBuildEvidenceList:
    def test_chronological_format(self):
        edges = [
            {
                "id": "e1", "src": "ent-1", "dst": "ent-2",
                "edge_type": "traveled_with", "confidence": 0.8,
                "derivation": "co_occurrence_inferred",
                "event_date": date(1999, 1, 1), "metadata": {},
            },
            {
                "id": "e2", "src": "ent-3", "dst": "ent-1",
                "edge_type": "employed_by", "confidence": 0.9,
                "derivation": "direct_quote",
                "event_date": date(2000, 6, 15), "metadata": {},
            },
        ]
        name_map = {"ent-2": "Jane Smith", "ent-3": "Acme Corp"}
        result = _build_evidence_list("ent-1", edges, name_map)

        assert "[^e1]" in result
        assert "[^e2]" in result
        assert "Jane Smith" in result
        assert "Acme Corp" in result
        assert "1999-01-01" in result
        assert "2000-06-15" in result
        assert "→" in result  # outgoing
        assert "←" in result  # incoming

    def test_undated_edges(self):
        edges = [{
            "id": "e3", "src": "ent-1", "dst": "ent-2",
            "edge_type": "associated_with", "confidence": 0.5,
            "derivation": "co_occurrence_inferred",
            "event_date": None, "metadata": {},
        }]
        result = _build_evidence_list("ent-1", edges, {"ent-2": "Bob"})
        assert "undated" in result


class TestPromptHash:
    def test_deterministic(self):
        h1 = _make_prompt_hash("ent-1", ["e1", "e2"])
        h2 = _make_prompt_hash("ent-1", ["e1", "e2"])
        assert h1 == h2

    def test_order_independent(self):
        h1 = _make_prompt_hash("ent-1", ["e1", "e2"])
        h2 = _make_prompt_hash("ent-1", ["e2", "e1"])
        assert h1 == h2


class TestGenerateOne:
    @patch("scripts.ai.ai_narrative_generator.insight_exists", return_value=False)
    @patch("scripts.ai.ai_narrative_generator.call_claude")
    @patch("scripts.ai.ai_narrative_generator.fetch_entity_names")
    @patch("scripts.ai.ai_narrative_generator.fetch_entity_edges")
    @patch("scripts.ai.ai_narrative_generator.get_conn")
    def test_full_flow(self, mock_conn_fn, mock_edges, mock_names, mock_claude, mock_exists):
        mock_conn = MagicMock()
        mock_cur = MagicMock()
        mock_conn.cursor.return_value.__enter__ = MagicMock(return_value=mock_cur)
        mock_conn.cursor.return_value.__exit__ = MagicMock(return_value=False)
        mock_conn_fn.return_value = mock_conn

        edges = [
            {
                "id": f"e{i}", "src": "ent-1", "dst": f"ent-{i+2}",
                "edge_type": "traveled_with", "confidence": 0.8,
                "derivation": "co_occurrence_inferred",
                "event_date": date(1999 + i, 1, 1), "metadata": {},
                "src_name": "John", "dst_name": f"Person {i}",
            }
            for i in range(5)
        ]
        mock_edges.return_value = edges
        mock_names.return_value = {f"ent-{i+2}": f"Person {i}" for i in range(5)}

        # fetchone side_effect: entity query → INSERT RETURNING
        mock_cur.fetchone.side_effect = [
            ("John Doe", "person"),  # entity query
            ("insight-id-123",),      # INSERT RETURNING
        ]

        mock_claude.return_value = {
            "text": "## Biographical Summary\n\nIn 1999, John traveled with Person 0 [^e0].",
            "tool_use": None,
            "usage": {"input_tokens": 500, "output_tokens": 200, "cache_creation_input_tokens": 400, "cache_read_input_tokens": 0},
        }

        result = generate_one("ent-1")
        assert result == "insight-id-123"

    @patch("scripts.ai.ai_narrative_generator.fetch_entity_edges")
    @patch("scripts.ai.ai_narrative_generator.get_conn")
    def test_below_min_edges_skips(self, mock_conn_fn, mock_edges):
        mock_conn = MagicMock()
        mock_cur = MagicMock()
        mock_conn.cursor.return_value.__enter__ = MagicMock(return_value=mock_cur)
        mock_conn.cursor.return_value.__exit__ = MagicMock(return_value=False)
        mock_conn_fn.return_value = mock_conn

        mock_edges.return_value = [
            {"id": "e1", "src": "ent-1", "dst": "ent-2", "edge_type": "t", "confidence": 0.5,
             "derivation": "d", "event_date": None, "metadata": {}, "src_name": "A", "dst_name": "B"},
        ]
        result = generate_one("ent-1")
        assert result is None

    def test_min_edges_constant(self):
        assert MIN_EDGES == 5
