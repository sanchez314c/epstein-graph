"""Z.AI (GLM) LLM client wrapper. OpenAI-compatible API.

Keeps the public function names `call_claude` and `call_claude_structured`
so existing AI scripts don't need refactoring. Internally routes to Z.AI's
coding endpoint with GLM-5.1 by default.

Env vars:
  ZAI_API_KEY       — required, from ~/.bashrc
  ZAI_BASE_URL      — default https://api.z.ai/api/coding/paas/v4
  LLM_MODEL         — default glm-5.1
"""

from __future__ import annotations

import json
import logging
import os
import time
from typing import Any

from openai import APIError, APITimeoutError, OpenAI, RateLimitError

log = logging.getLogger(__name__)

DEFAULT_MODEL = os.environ.get("LLM_MODEL", "glm-5.1")
DEFAULT_BASE_URL = os.environ.get("ZAI_BASE_URL", "https://api.z.ai/api/coding/paas/v4")


def _client() -> OpenAI:
    api_key = os.environ.get("ZAI_API_KEY")
    if not api_key:
        raise RuntimeError("ZAI_API_KEY not set in environment")
    return OpenAI(api_key=api_key, base_url=DEFAULT_BASE_URL)


def _anthropic_tool_to_openai(tool: dict) -> dict:
    """Convert Anthropic {name, description, input_schema} → OpenAI function tool."""
    return {
        "type": "function",
        "function": {
            "name": tool["name"],
            "description": tool.get("description", ""),
            "parameters": tool.get("input_schema", tool.get("parameters", {})),
        },
    }


def call_claude(
    system_prompt: str,
    user_prompt: str,
    *,
    model: str | None = None,
    temperature: float = 0.2,
    max_tokens: int = 4096,
    tools: list[dict] | None = None,
    tool_choice: dict | None = None,
    max_retries: int = 5,
) -> dict[str, Any]:
    """Call GLM via Z.AI. Returns same shape as the old Anthropic wrapper.

    Response dict:
      - text: str | None
      - tool_use: {"id", "name", "input"} | None
      - usage: {"input_tokens", "output_tokens",
                "cache_creation_input_tokens", "cache_read_input_tokens"}
    """
    client = _client()
    model = model or DEFAULT_MODEL

    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]

    kwargs: dict[str, Any] = {
        "model": model,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "messages": messages,
    }

    if tools:
        kwargs["tools"] = [_anthropic_tool_to_openai(t) for t in tools]
    if tool_choice and tool_choice.get("type") == "tool":
        kwargs["tool_choice"] = {
            "type": "function",
            "function": {"name": tool_choice["name"]},
        }
    elif tool_choice:
        kwargs["tool_choice"] = tool_choice

    last_exc = None
    resp = None
    for attempt in range(max_retries):
        try:
            resp = client.chat.completions.create(**kwargs)
            break
        except (RateLimitError, APITimeoutError) as exc:
            last_exc = exc
            wait = 30 * (2 ** attempt)
            log.warning(
                "GLM retry %d/%d after %.0fs: %s",
                attempt + 1,
                max_retries,
                wait,
                exc,
            )
            time.sleep(wait)
        except APIError as exc:
            status = getattr(exc, "status_code", 0) or 0
            if status in (429, 529, 500, 502, 503, 504):
                last_exc = exc
                wait = 30 * (2 ** attempt)
                log.warning(
                    "GLM retry %d/%d (status %d) after %.0fs",
                    attempt + 1,
                    max_retries,
                    status,
                    wait,
                )
                time.sleep(wait)
            else:
                raise
    if resp is None:
        raise RuntimeError(f"GLM API failed after {max_retries} retries") from last_exc

    choice = resp.choices[0]
    msg = choice.message
    usage = resp.usage

    result: dict[str, Any] = {
        "text": msg.content,
        "tool_use": None,
        "usage": {
            "input_tokens": getattr(usage, "prompt_tokens", 0),
            "output_tokens": getattr(usage, "completion_tokens", 0),
            "cache_creation_input_tokens": 0,  # Z.AI doesn't expose explicit caching
            "cache_read_input_tokens": 0,
        },
    }

    tool_calls = getattr(msg, "tool_calls", None)
    if tool_calls:
        tc = tool_calls[0]
        raw_args = tc.function.arguments
        try:
            parsed = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
        except json.JSONDecodeError as exc:
            raise ValueError(
                f"GLM tool_use returned invalid JSON arguments: {raw_args[:200]}"
            ) from exc
        result["tool_use"] = {
            "id": tc.id,
            "name": tc.function.name,
            "input": parsed,
        }

    return result


def call_claude_structured(
    system_prompt: str,
    user_prompt: str,
    *,
    tool_def: dict,
    temperature: float = 0.2,
    model: str | None = None,
    max_tokens: int = 4096,
) -> dict:
    """Force-tool-use call. Returns parsed tool input dict."""
    result = call_claude(
        system_prompt,
        user_prompt,
        model=model,
        temperature=temperature,
        max_tokens=max_tokens,
        tools=[tool_def],
        tool_choice={"type": "tool", "name": tool_def["name"]},
    )
    if not result["tool_use"]:
        raise ValueError("GLM did not return structured tool output")
    return result["tool_use"]["input"]
