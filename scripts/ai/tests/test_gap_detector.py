"""Tests for ai_gap_detector.py — temporal gap detection logic."""

import sys
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from scripts.ai.ai_gap_detector import (
    _extract_timeline,
    _find_gaps,
    detect_one,
    GAP_THRESHOLD_DAYS,
)


class TestExtractTimeline:
    def test_extracts_dated_edges(self):
        edges = [
            {"id": "e1", "event_date": date(1999, 1, 1)},
            {"id": "e2", "event_date": date(2000, 6, 15)},
            {"id": "e3", "event_date": None},  # should be skipped
        ]
        timeline = _extract_timeline(edges)
        assert len(timeline) == 2
        assert timeline[0] == (date(1999, 1, 1), "e1")
        assert timeline[1] == (date(2000, 6, 15), "e2")

    def test_sorted_by_date(self):
        edges = [
            {"id": "e2", "event_date": date(2000, 1, 1)},
            {"id": "e1", "event_date": date(1999, 1, 1)},
        ]
        timeline = _extract_timeline(edges)
        assert timeline[0][1] == "e1"

    def test_empty_edges(self):
        assert _extract_timeline([]) == []


class TestFindGaps:
    def test_no_gaps_under_threshold(self):
        timeline = [
            (date(1999, 1, 1), "e1"),
            (date(1999, 3, 1), "e2"),  # 59 days
        ]
        gaps = _find_gaps(timeline, threshold_days=180)
        assert len(gaps) == 0

    def test_finds_gap(self):
        timeline = [
            (date(1999, 1, 1), "e1"),
            (date(2000, 1, 1), "e2"),  # 365 days
        ]
        gaps = _find_gaps(timeline, threshold_days=180)
        assert len(gaps) == 1
        assert gaps[0]["days"] == 365
        assert gaps[0]["from"] == "1999-01-01"
        assert gaps[0]["to"] == "2000-01-01"

    def test_multiple_gaps(self):
        timeline = [
            (date(1999, 1, 1), "e1"),
            (date(1999, 2, 1), "e2"),  # 31 days - no gap
            (date(2000, 6, 1), "e3"),   # 486 days - gap
            (date(2000, 7, 1), "e4"),   # 30 days - no gap
            (date(2002, 1, 1), "e5"),   # 554 days - gap
        ]
        gaps = _find_gaps(timeline, threshold_days=180)
        assert len(gaps) == 2
        assert gaps[0]["days"] > 180
        assert gaps[1]["days"] > 180

    def test_single_entry_no_gaps(self):
        timeline = [(date(1999, 1, 1), "e1")]
        assert _find_gaps(timeline) == []

    def test_empty_timeline(self):
        assert _find_gaps([]) == []

    def test_default_threshold(self):
        assert GAP_THRESHOLD_DAYS == 180


class TestDetectOne:
    @patch("scripts.ai.ai_gap_detector.insight_exists", return_value=False)
    @patch("scripts.ai.ai_gap_detector.call_claude")
    @patch("scripts.ai.ai_gap_detector.fetch_entity_edges")
    @patch("scripts.ai.ai_gap_detector.get_conn")
    def test_finds_and_analyzes_gaps(self, mock_conn_fn, mock_edges, mock_claude, mock_exists):
        mock_conn = MagicMock()
        mock_cur = MagicMock()
        mock_conn.cursor.return_value.__enter__ = MagicMock(return_value=mock_cur)
        mock_conn.cursor.return_value.__exit__ = MagicMock(return_value=False)
        mock_conn_fn.return_value = mock_conn

        edges = [
            {"id": "e1", "src": "ent-1", "dst": "ent-2", "edge_type": "t",
             "confidence": 0.8, "derivation": "d", "event_date": date(1999, 1, 1), "metadata": {}},
            {"id": "e2", "src": "ent-1", "dst": "ent-3", "edge_type": "t",
             "confidence": 0.7, "derivation": "d", "event_date": date(2001, 1, 1), "metadata": {}},
        ]
        mock_edges.return_value = edges

        mock_cur.fetchone.side_effect = [
            ("John Doe",),     # entity query (detect_one line 86)
            ("gap-insight-1",),  # INSERT RETURNING (insert_insight)
        ]

        mock_claude.return_value = {
            "text": "Gap found: 1999-2001, possibly explained by employment change.",
            "tool_use": None,
            "usage": {"input_tokens": 300, "output_tokens": 100, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0},
        }

        result = detect_one("ent-1")
        assert result == "gap-insight-1"

    @patch("scripts.ai.ai_gap_detector.fetch_entity_edges")
    @patch("scripts.ai.ai_gap_detector.get_conn")
    def test_no_edges_with_dates(self, mock_conn_fn, mock_edges):
        mock_conn = MagicMock()
        mock_cur = MagicMock()
        mock_conn.cursor.return_value.__enter__ = MagicMock(return_value=mock_cur)
        mock_conn.cursor.return_value.__exit__ = MagicMock(return_value=False)
        mock_conn_fn.return_value = mock_conn

        mock_edges.return_value = [
            {"id": "e1", "event_date": None},  # no dates
        ]
        result = detect_one("ent-1")
        assert result is None
