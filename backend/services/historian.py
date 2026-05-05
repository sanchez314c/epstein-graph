"""Historian agent — tool-calling loop for investigative Q&A.

Replaces classical RAG with a GLM-5.1 agent that iterates over
graph + document tools for up to 10 rounds before producing a
cited final answer.
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any, Callable, Awaitable

import asyncpg

from backend.services.claude_client import _get_client
from backend.services.tools import TOOL_SCHEMAS, execute_tool
from backend.db import get_pool

logger = logging.getLogger(__name__)

_MODEL = "glm-5.1"
_MAX_ROUNDS = 10
_MAX_TOKENS = 4096
_TRUNCATE_AT = 2000
_TRUNCATE_MARKER = "...[truncated, call get_document for full text]"

_CITATION_RE = re.compile(r"\[([a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}):(\d+)\]")

SYSTEM_PROMPT = (
    "You are an investigative research assistant on the Epstein files. "
    "Use tools to gather evidence. NEVER state a fact without calling "
    "get_document or citing an edge/claim id. Iterate: start broad "
    "(search_semantic or search_text), narrow to entities, pull docs "
    "for quotes. If evidence conflicts, call get_contradictions. Stop "
    "when you have enough to answer or hit round 10. "
    "Cite sources inline as [doc_id:page] whenever quoting document text."
)

# Event callback type: async (event_type: str, data: dict) -> None
EventCallback = Callable[[str, dict], Awaitable[None]]


def _truncate(text: str) -> str:
    """Truncate serialized tool result to 2000 chars."""
    if len(text) <= _TRUNCATE_AT:
        return text
    return text[:_TRUNCATE_AT] + _TRUNCATE_MARKER


def _serialize_result(result: dict) -> str:
    try:
        raw = json.dumps(result, default=str)
    except Exception:
        raw = str(result)
    return _truncate(raw)


async def _resolve_citations(
    text: str, conn: asyncpg.Connection
) -> list[dict[str, Any]]:
    """Extract [doc_id:page] markers from answer text, resolve to titles."""
    citations = []
    seen: set[str] = set()

    for match in _CITATION_RE.finditer(text):
        doc_id = match.group(1)
        page = int(match.group(2))
        key = f"{doc_id}:{page}"
        if key in seen:
            continue
        seen.add(key)

        try:
            row = await conn.fetchrow(
                "SELECT title, path, source_category FROM document WHERE id = $1",
                doc_id,
            )
        except Exception:
            row = None

        citations.append(
            {
                "doc_id": doc_id,
                "page": page,
                "title": row["title"] if row else None,
                "path": row["path"] if row else None,
                "source_category": row["source_category"] if row else None,
            }
        )

    return citations


class Historian:
    """Agent that answers investigative questions via a tool-calling loop."""

    async def ask(
        self,
        question: str,
        on_event: EventCallback,
    ) -> dict[str, Any]:
        """
        Run the agent loop.

        Fires on_event(type, data) for each SSE event:
          - 'round'  : {n, tool, args}
          - 'result' : {n, summary}
          - 'answer' : {text, citations}
          - 'done'   : {rounds, tokens_in, tokens_out}

        Returns the final summary dict (same as 'done' payload).
        """
        client = _get_client()
        pool = get_pool()

        messages: list[dict] = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": question},
        ]

        tokens_in = 0
        tokens_out = 0
        rounds_used = 0
        final_text = ""
        degraded = False

        async with pool.acquire() as conn:
            for round_n in range(1, _MAX_ROUNDS + 1):
                rounds_used = round_n

                # Force final answer on last round
                if round_n == _MAX_ROUNDS:
                    messages.append(
                        {
                            "role": "user",
                            "content": "You've hit the round limit. Answer with what you have now.",
                        }
                    )

                try:
                    resp = await client.chat.completions.create(
                        model=_MODEL,
                        messages=messages,
                        tools=TOOL_SCHEMAS,
                        tool_choice="auto",
                        max_tokens=_MAX_TOKENS,
                        stream=False,
                    )
                except Exception as exc:
                    logger.error("LLM call failed round %d: %s", round_n, exc)
                    if round_n == 1:
                        degraded = True
                        final_text = (
                            f"The investigative agent encountered an error and could not "
                            f"retrieve evidence. Error: {exc}"
                        )
                        break
                    # On later rounds, break with what we have
                    final_text = (
                        "The agent encountered an error during tool retrieval. "
                        "Partial answer may be available in prior rounds."
                    )
                    break

                # Track token usage
                if resp.usage:
                    tokens_in += resp.usage.prompt_tokens or 0
                    tokens_out += resp.usage.completion_tokens or 0

                choice = resp.choices[0]
                msg = choice.message

                # Append assistant message to history
                messages.append(msg.model_dump(exclude_unset=True))

                # Check for tool calls
                if msg.tool_calls:
                    for tc in msg.tool_calls:
                        tool_name = tc.function.name
                        try:
                            tool_args = json.loads(tc.function.arguments or "{}")
                        except json.JSONDecodeError:
                            tool_args = {}

                        await on_event("round", {"n": round_n, "tool": tool_name, "args": tool_args})

                        # Execute tool — degrade gracefully on error
                        try:
                            result = await execute_tool(tool_name, tool_args, conn)
                        except Exception as exc:
                            logger.warning("Tool %s failed: %s", tool_name, exc)
                            result = {"error": str(exc)}
                            if round_n == 1:
                                degraded = True

                        serialized = _serialize_result(result)

                        # Summary for UI: first 120 chars of result
                        summary = serialized[:120].replace("\n", " ")
                        await on_event("result", {"n": round_n, "summary": summary})

                        # Append tool result to message history
                        messages.append(
                            {
                                "role": "tool",
                                "tool_call_id": tc.id,
                                "content": serialized,
                            }
                        )
                else:
                    # Final answer — no tool calls
                    final_text = msg.content or ""
                    break

        # Resolve citations in final text
        citations: list[dict] = []
        try:
            async with pool.acquire() as conn:
                citations = await _resolve_citations(final_text, conn)
        except Exception as exc:
            logger.warning("Citation resolution failed: %s", exc)

        await on_event(
            "answer",
            {
                "text": final_text,
                "citations": citations,
                "degraded": degraded,
            },
        )

        done_payload = {
            "rounds": rounds_used,
            "tokens_in": tokens_in,
            "tokens_out": tokens_out,
            "degraded": degraded,
        }
        await on_event("done", done_payload)
        return done_payload
