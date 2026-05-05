"""Shared fixtures for AI layer tests."""

import json
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

# Add scripts/ai parent to sys.path so imports work
AI_DIR = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = AI_DIR.parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))


@pytest.fixture
def mock_cursor():
    """A mock psycopg2 cursor that tracks calls."""
    cur = MagicMock()
    cur.fetchone.return_value = None
    cur.fetchall.return_value = []
    return cur


@pytest.fixture
def mock_conn(mock_cursor):
    """A mock psycopg2 connection with mock cursor."""
    conn = MagicMock()
    conn.cursor.return_value.__enter__ = MagicMock(return_value=mock_cursor)
    conn.cursor.return_value.__exit__ = MagicMock(return_value=False)
    conn.closed = False
    return conn


@pytest.fixture
def sample_entity_id():
    return "00000000-0000-0000-0000-000000000001"


@pytest.fixture
def sample_entity():
    return {
        "id": "00000000-0000-0000-0000-000000000001",
        "canonical_name": "John Doe",
        "aliases": ["J. Doe"],
        "type": "person",
        "slug": "john-doe",
        "metadata": {"mention_count": 50, "legacy_id": "person-1", "tags": []},
        "derivation": "secondary_extraction",
        "status": "published",
    }


@pytest.fixture
def sample_edges():
    from datetime import date
    return [
        {
            "id": "10000000-0000-0000-0000-000000000001",
            "src": "00000000-0000-0000-0000-000000000001",
            "dst": "00000000-0000-0000-0000-000000000002",
            "edge_type": "traveled_with",
            "confidence": 0.8,
            "derivation": "co_occurrence_inferred",
            "event_date": date(1999, 5, 15),
            "metadata": {"weight": 3},
            "src_name": "John Doe",
            "dst_name": "Jane Smith",
        },
        {
            "id": "10000000-0000-0000-0000-000000000002",
            "src": "00000000-0000-0000-0000-000000000003",
            "dst": "00000000-0000-0000-0000-000000000001",
            "edge_type": "employed_by",
            "confidence": 0.9,
            "derivation": "direct_quote",
            "event_date": date(2000, 1, 10),
            "metadata": {"weight": 1},
            "src_name": "John Doe",
            "dst_name": "Acme Corp",
        },
    ]


@pytest.fixture
def mock_claude_response_text():
    """A mock Claude response returning text content."""
    return {
        "text": "This is a test narrative with [^10000000-0000-0000-0000-000000000001] footnote.",
        "tool_use": None,
        "usage": {
            "input_tokens": 500,
            "output_tokens": 100,
            "cache_creation_input_tokens": 400,
            "cache_read_input_tokens": 0,
        },
    }


@pytest.fixture
def mock_claude_response_tool():
    """A mock Claude response returning tool_use content."""
    return {
        "text": None,
        "tool_use": {
            "id": "tool_123",
            "name": "classify_role",
            "input": {
                "role": "associate",
                "confidence": 0.75,
                "rationale": "Connected via traveled_with and employed_by edges.",
            },
        },
        "usage": {
            "input_tokens": 500,
            "output_tokens": 100,
            "cache_creation_input_tokens": 400,
            "cache_read_input_tokens": 0,
        },
    }
