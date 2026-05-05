"""Smoke test for normalize_edge_types.py — mocks GLM, runs --dry-run, asserts exit 0."""
from __future__ import annotations

import json
import sys
import types
from io import StringIO
from unittest.mock import MagicMock, patch

import pytest

# ---------------------------------------------------------------------------
# Helpers to build a minimal fake DB connection
# ---------------------------------------------------------------------------

_STUB_PREDICATES = [
    ("owned by", 120),
    ("spouse", 80),
    ("place of birth", 45),
]

_STUB_MAPPING = {
    "owned by": "owns",
    "spouse": "spouse_of",
    "place of birth": "located_in",
}


def _make_fake_conn() -> MagicMock:
    """Return a mock psycopg2 connection that serves stub predicate rows."""
    conn = MagicMock()
    cursor = MagicMock()
    conn.cursor.return_value.__enter__ = MagicMock(return_value=cursor)
    conn.cursor.return_value.__exit__ = MagicMock(return_value=False)
    conn.cursor.return_value = cursor

    # We need cursor to behave contextmanager-style AND direct-call style
    # normalize_edge_types uses `with conn.cursor() as cur:` pattern
    ctx = MagicMock()
    ctx.__enter__ = MagicMock(return_value=cursor)
    ctx.__exit__ = MagicMock(return_value=False)
    conn.cursor.return_value = ctx

    # First fetchone → before count (201), second → after count (25)
    cursor.fetchone.side_effect = [(201,), (25,)]
    cursor.fetchall.return_value = _STUB_PREDICATES

    return conn


def _make_fake_glm_response() -> MagicMock:
    """Return a mock OpenAI completion mimicking GLM JSON output."""
    resp = MagicMock()
    msg = MagicMock()
    msg.content = json.dumps({"mapping": _STUB_MAPPING})
    choice = MagicMock()
    choice.message = msg
    resp.choices = [choice]
    return resp


# ---------------------------------------------------------------------------
# Smoke test
# ---------------------------------------------------------------------------

def test_dry_run_exits_zero_and_prints_table(capsys: pytest.CaptureFixture) -> None:
    fake_conn = _make_fake_conn()
    fake_resp = _make_fake_glm_response()

    fake_openai_client = MagicMock()
    fake_openai_client.chat.completions.create.return_value = fake_resp

    with (
        patch(
            "scripts.normalize_edge_types.psycopg2.connect",
            return_value=fake_conn,
        ),
        patch(
            "scripts.normalize_edge_types.OpenAI",
            return_value=fake_openai_client,
        ),
        patch.dict("os.environ", {"ZAI_API_KEY": "test-key"}),
    ):
        from scripts import normalize_edge_types  # noqa: PLC0415

        exit_code = normalize_edge_types.main(["--dry-run", "--top-n", "3"])

    assert exit_code == 0, f"Expected exit 0, got {exit_code}"

    captured = capsys.readouterr()
    output = captured.out

    # Table must contain at least one data row with a raw predicate
    assert any(pred in output for pred in ("owned by", "spouse", "place of birth")), (
        f"Expected at least one predicate in output table.\nOutput was:\n{output}"
    )
