"""Tests for the Historian agent endpoint (/api/ask).

Mocks the Z.AI LLM call to return a canned tool-call response followed
by a canned final answer. Asserts that SSE events fire in the correct
order: round → result → answer → done.
"""

from __future__ import annotations

import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

pytestmark = pytest.mark.asyncio

# ---------------------------------------------------------------------------
# Helpers for building mock LLM responses
# ---------------------------------------------------------------------------


def _make_tool_call_response(tool_name: str, tool_args: dict, tool_call_id: str = "tc_001"):
    """Build a mock completions response that requests one tool call."""
    fn = MagicMock()
    fn.name = tool_name
    fn.arguments = json.dumps(tool_args)

    tc = MagicMock()
    tc.id = tool_call_id
    tc.function = fn

    msg = MagicMock()
    msg.tool_calls = [tc]
    msg.content = None
    msg.model_dump.return_value = {
        "role": "assistant",
        "tool_calls": [
            {
                "id": tool_call_id,
                "type": "function",
                "function": {"name": tool_name, "arguments": fn.arguments},
            }
        ],
    }

    usage = MagicMock()
    usage.prompt_tokens = 500
    usage.completion_tokens = 50

    choice = MagicMock()
    choice.message = msg

    resp = MagicMock()
    resp.choices = [choice]
    resp.usage = usage
    return resp


def _make_final_response(text: str):
    """Build a mock completions response with a plain text answer."""
    msg = MagicMock()
    msg.tool_calls = None
    msg.content = text
    msg.model_dump.return_value = {"role": "assistant", "content": text}

    usage = MagicMock()
    usage.prompt_tokens = 800
    usage.completion_tokens = 200

    choice = MagicMock()
    choice.message = msg

    resp = MagicMock()
    resp.choices = [choice]
    resp.usage = usage
    return resp


# ---------------------------------------------------------------------------
# Tests using FastAPI AsyncClient
# ---------------------------------------------------------------------------


async def test_ask_sse_event_order(client):
    """POST /api/ask returns SSE events in round→result→answer→done order."""
    tool_resp = _make_tool_call_response(
        "search_text",
        {"query": "Jeffrey Epstein"},
    )
    final_resp = _make_final_response(
        "Jeffrey Epstein was a financier. Evidence found in document search."
    )

    # Mock the LLM client to return tool_resp first, then final_resp
    call_count = 0

    async def mock_create(**kwargs):
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            return tool_resp
        return final_resp

    mock_client = MagicMock()
    mock_client.chat = MagicMock()
    mock_client.chat.completions = MagicMock()
    mock_client.chat.completions.create = mock_create

    # Mock execute_tool to return a canned result without hitting the DB
    async def mock_execute_tool(name, args, conn):
        return {
            "results": [
                {
                    "entity_id": "11111111-1111-1111-1111-111111111111",
                    "canonical_name": "Jeffrey Epstein",
                    "type": "person",
                    "slug": "jeffrey-epstein",
                    "similarity": 0.99,
                }
            ],
            "count": 1,
        }

    with (
        patch("backend.services.historian._get_client", return_value=mock_client),
        patch("backend.services.historian.execute_tool", side_effect=mock_execute_tool),
    ):
        resp = await client.post(
            "/api/ask",
            json={"question": "Who is Jeffrey Epstein?"},
            headers={"Accept": "text/event-stream"},
        )

    assert resp.status_code == 200
    assert "text/event-stream" in resp.headers.get("content-type", "")

    # Parse SSE events from response body
    events = _parse_sse(resp.text)
    event_types = [e["type"] for e in events]

    # Must contain all expected types
    assert "round" in event_types, f"Missing 'round' event. Got: {event_types}"
    assert "result" in event_types, f"Missing 'result' event. Got: {event_types}"
    assert "answer" in event_types, f"Missing 'answer' event. Got: {event_types}"
    assert "done" in event_types, f"Missing 'done' event. Got: {event_types}"

    # Order: round before result, answer before done
    idx_round = next(i for i, e in enumerate(events) if e["type"] == "round")
    idx_result = next(i for i, e in enumerate(events) if e["type"] == "result")
    idx_answer = next(i for i, e in enumerate(events) if e["type"] == "answer")
    idx_done = next(i for i, e in enumerate(events) if e["type"] == "done")

    assert idx_round < idx_result, "round must come before result"
    assert idx_answer < idx_done, "answer must come before done"
    assert idx_result < idx_answer, "result must come before answer"


async def test_ask_round_event_fields(client):
    """round event has n, tool, args fields."""
    tool_resp = _make_tool_call_response("search_text", {"query": "test"}, "tc_xyz")
    final_resp = _make_final_response("Test answer.")

    call_count = 0

    async def mock_create(**kwargs):
        nonlocal call_count
        call_count += 1
        return tool_resp if call_count == 1 else final_resp

    mock_client = MagicMock()
    mock_client.chat.completions.create = mock_create

    async def mock_execute_tool(name, args, conn):
        return {"results": [], "count": 0}

    with (
        patch("backend.services.historian._get_client", return_value=mock_client),
        patch("backend.services.historian.execute_tool", side_effect=mock_execute_tool),
    ):
        resp = await client.post("/api/ask", json={"question": "test"})

    events = _parse_sse(resp.text)
    round_events = [e for e in events if e["type"] == "round"]
    assert len(round_events) >= 1
    re0 = round_events[0]["data"]
    assert "n" in re0
    assert "tool" in re0
    assert "args" in re0
    assert re0["tool"] == "search_text"


async def test_ask_answer_event_fields(client):
    """answer event has text and citations fields."""
    final_resp = _make_final_response("Direct answer, no tools needed.")
    # No tool calls in first response → immediate final answer
    final_resp.choices[0].message.tool_calls = None

    async def mock_create(**kwargs):
        return final_resp

    mock_client = MagicMock()
    mock_client.chat.completions.create = mock_create

    with patch("backend.services.historian._get_client", return_value=mock_client):
        resp = await client.post("/api/ask", json={"question": "Simple question."})

    events = _parse_sse(resp.text)
    answer_events = [e for e in events if e["type"] == "answer"]
    assert len(answer_events) == 1
    ans = answer_events[0]["data"]
    assert "text" in ans
    assert "citations" in ans
    assert isinstance(ans["citations"], list)


async def test_ask_done_event_fields(client):
    """done event has rounds, tokens_in, tokens_out."""
    final_resp = _make_final_response("Done.")
    final_resp.choices[0].message.tool_calls = None

    async def mock_create(**kwargs):
        return final_resp

    mock_client = MagicMock()
    mock_client.chat.completions.create = mock_create

    with patch("backend.services.historian._get_client", return_value=mock_client):
        resp = await client.post("/api/ask", json={"question": "Anything."})

    events = _parse_sse(resp.text)
    done_events = [e for e in events if e["type"] == "done"]
    assert len(done_events) == 1
    done = done_events[0]["data"]
    assert "rounds" in done
    assert "tokens_in" in done
    assert "tokens_out" in done


async def test_ask_rate_limit_header(client):
    """Endpoint accepts valid request (rate limit not triggered in test)."""
    final_resp = _make_final_response("Short answer.")
    final_resp.choices[0].message.tool_calls = None

    async def mock_create(**kwargs):
        return final_resp

    mock_client = MagicMock()
    mock_client.chat.completions.create = mock_create

    with patch("backend.services.historian._get_client", return_value=mock_client):
        resp = await client.post("/api/ask", json={"question": "Quick test."})

    assert resp.status_code == 200


# ---------------------------------------------------------------------------
# SSE parser
# ---------------------------------------------------------------------------


def _parse_sse(body: str) -> list[dict]:
    """Parse SSE text into list of {'type': str, 'data': dict}."""
    events = []
    current_event: dict = {}
    for line in body.splitlines():
        if line.startswith("event:"):
            current_event["type"] = line[6:].strip()
        elif line.startswith("data:"):
            raw = line[5:].strip()
            try:
                current_event["data"] = json.loads(raw)
            except json.JSONDecodeError:
                current_event["data"] = raw
        elif line == "" and current_event:
            if "type" in current_event:
                events.append(current_event)
            current_event = {}
    if current_event and "type" in current_event:
        events.append(current_event)
    return events
