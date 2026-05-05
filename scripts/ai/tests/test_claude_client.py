"""Tests for claude_client.py — Z.AI (GLM) wrapper, retry logic, tool-use."""

import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from scripts.ai.claude_client import (  # noqa: E402
    DEFAULT_MODEL,
    call_claude,
    call_claude_structured,
)


def _mock_response(text=None, tool_name=None, tool_args=None,
                   prompt_tokens=100, completion_tokens=50):
    """Shape a mock response that looks like an OpenAI ChatCompletion."""
    msg = SimpleNamespace(content=text, tool_calls=None)
    if tool_name is not None:
        import json as _json
        tc = SimpleNamespace(
            id="tool_123",
            function=SimpleNamespace(
                name=tool_name,
                arguments=_json.dumps(tool_args) if tool_args is not None else "{}",
            ),
        )
        msg.tool_calls = [tc]
        msg.content = None
    choice = SimpleNamespace(message=msg)
    usage = SimpleNamespace(prompt_tokens=prompt_tokens,
                            completion_tokens=completion_tokens)
    return SimpleNamespace(choices=[choice], usage=usage)


class TestCallClaude:
    @patch("scripts.ai.claude_client._client")
    def test_basic_text_response(self, mock_client_fn):
        mc = MagicMock()
        mock_client_fn.return_value = mc
        mc.chat.completions.create.return_value = _mock_response(text="Hello from GLM")

        result = call_claude("system prompt", "user prompt")

        assert result["text"] == "Hello from GLM"
        assert result["tool_use"] is None
        assert result["usage"]["input_tokens"] == 100
        assert result["usage"]["output_tokens"] == 50
        # Cache fields stubbed to 0 for Z.AI
        assert result["usage"]["cache_creation_input_tokens"] == 0
        assert result["usage"]["cache_read_input_tokens"] == 0

        # Verify OpenAI-shaped call: messages has system + user
        call_kwargs = mc.chat.completions.create.call_args[1]
        msgs = call_kwargs["messages"]
        assert msgs[0] == {"role": "system", "content": "system prompt"}
        assert msgs[1] == {"role": "user", "content": "user prompt"}

    @patch("scripts.ai.claude_client._client")
    def test_tool_use_response(self, mock_client_fn):
        mc = MagicMock()
        mock_client_fn.return_value = mc
        mc.chat.completions.create.return_value = _mock_response(
            tool_name="classify_role",
            tool_args={"role": "associate", "confidence": 0.8, "rationale": "test"},
            prompt_tokens=200, completion_tokens=30,
        )

        result = call_claude(
            "system", "user",
            tools=[{"name": "classify_role",
                    "description": "x",
                    "input_schema": {"type": "object"}}],
        )

        assert result["text"] is None
        assert result["tool_use"]["name"] == "classify_role"
        assert result["tool_use"]["input"]["role"] == "associate"
        assert result["usage"]["input_tokens"] == 200

    @patch("scripts.ai.claude_client._client")
    def test_retry_on_rate_limit(self, mock_client_fn):
        from openai import RateLimitError
        mc = MagicMock()
        mock_client_fn.return_value = mc

        ok = _mock_response(text="ok")
        err = RateLimitError(
            message="rate limited",
            response=SimpleNamespace(request=None, status_code=429, headers={}),
            body=None,
        )
        mc.chat.completions.create.side_effect = [err, ok]

        with patch("scripts.ai.claude_client.time"):
            result = call_claude("sys", "user")

        assert result["text"] == "ok"
        assert mc.chat.completions.create.call_count == 2

    @patch("scripts.ai.claude_client._client")
    def test_exhausted_retries_raises(self, mock_client_fn):
        from openai import RateLimitError
        mc = MagicMock()
        mock_client_fn.return_value = mc

        mc.chat.completions.create.side_effect = RateLimitError(
            message="rate limited",
            response=SimpleNamespace(request=None, status_code=429, headers={}),
            body=None,
        )

        with patch("scripts.ai.claude_client.time"):
            with pytest.raises(RuntimeError, match="failed after 3 retries"):
                call_claude("sys", "user", max_retries=3)

    def test_default_model_is_glm(self):
        assert DEFAULT_MODEL == "glm-5.1"


class TestCallClaudeStructured:
    @patch("scripts.ai.claude_client.call_claude")
    def test_structured_output_parsed(self, mock_call):
        mock_call.return_value = {
            "text": None,
            "tool_use": {
                "id": "tool_456",
                "name": "classify_role",
                "input": {"role": "enabler", "confidence": 0.9, "rationale": "test"},
            },
            "usage": {"input_tokens": 100, "output_tokens": 50,
                      "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0},
        }

        result = call_claude_structured(
            "system", "user",
            tool_def={"name": "classify_role", "input_schema": {}},
        )

        assert result["role"] == "enabler"
        assert result["confidence"] == 0.9
        call_kwargs = mock_call.call_args[1]
        # call_claude is invoked with Anthropic-style tool_choice shape;
        # the wrapper translates to OpenAI shape internally
        assert call_kwargs["tool_choice"]["type"] == "tool"
        assert call_kwargs["tool_choice"]["name"] == "classify_role"

    @patch("scripts.ai.claude_client.call_claude")
    def test_structured_no_tool_use_raises(self, mock_call):
        mock_call.return_value = {
            "text": "plain text response",
            "tool_use": None,
            "usage": {"input_tokens": 100, "output_tokens": 50,
                      "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0},
        }

        with pytest.raises(ValueError, match="did not return structured tool output"):
            call_claude_structured(
                "system", "user",
                tool_def={"name": "test", "input_schema": {}},
            )
