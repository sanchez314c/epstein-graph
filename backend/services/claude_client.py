"""Backend LLM client — Z.AI (GLM-5.1) via OpenAI-compatible SDK.

Async variants for FastAPI endpoints. Streaming supported via OpenAI's
async chat stream iterator.
"""

from __future__ import annotations

import json
import os
from typing import AsyncIterator

from openai import AsyncOpenAI

DEFAULT_MODEL = os.environ.get("LLM_MODEL", "glm-5.1")
DEFAULT_BASE_URL = os.environ.get("ZAI_BASE_URL", "https://api.z.ai/api/coding/paas/v4")


_SYSTEM_PROMPT_ASK = (
    "You are a research assistant for the Epstein document archive. "
    "Answer strictly from the provided document excerpts. Every factual "
    "statement must cite [doc_id:page]. If the excerpts do not contain "
    "enough information, say so. Never speculate or fabricate sources."
)

_SYSTEM_PROMPT_HYPOTHESIZE = (
    "You are an investigative research assistant. Given observations and "
    "evidence from document excerpts, generate ranked hypotheses explaining "
    "relationships between the selected entities. For each hypothesis "
    "provide: label, plausibility (weak/medium/strong), specific evidence "
    "citations, counter-evidence if any, and a falsifiable test. "
    "Respond with valid JSON matching the schema: "
    '{"hypotheses": [{"label": str, "plausibility": str, '
    '"evidence": [{"claim_id": str, "quote": str}], '
    '"counter_evidence": [{"claim_id": str, "quote": str}], '
    '"falsifiable_test": str}]}'
)


_client: AsyncOpenAI | None = None


def _get_client() -> AsyncOpenAI:
    global _client
    if _client is None:
        api_key = os.environ.get("ZAI_API_KEY", "")
        if not api_key:
            raise RuntimeError("ZAI_API_KEY not set")
        _client = AsyncOpenAI(api_key=api_key, base_url=DEFAULT_BASE_URL)
    return _client


async def stream_ask(
    question: str, context_chunks: list[dict]
) -> AsyncIterator[str]:
    """Stream an answer with RAG context. Yields text deltas."""
    client = _get_client()
    chunks_text = "\n\n".join(
        f"[{c.get('document_id', 'unknown')}:{c.get('page', '?')}] {c['text']}"
        for c in context_chunks
    )
    user_content = f"Question: {question}\n\nDocument excerpts:\n{chunks_text}"

    stream = await client.chat.completions.create(
        model=os.environ.get("LLM_MODEL", DEFAULT_MODEL),
        max_tokens=2048,
        stream=True,
        messages=[
            {"role": "system", "content": _SYSTEM_PROMPT_ASK},
            {"role": "user", "content": user_content},
        ],
    )
    async for chunk in stream:
        delta = chunk.choices[0].delta.content if chunk.choices else None
        if delta:
            yield delta


async def generate_hypotheses(
    entity_summaries: str, edge_data: str, chunk_data: str
) -> str:
    """Non-streaming hypothesis generation. Returns JSON string."""
    client = _get_client()
    user_content = (
        f"Entity summaries:\n{entity_summaries}\n\n"
        f"Relationship edges:\n{edge_data}\n\n"
        f"Relevant document excerpts:\n{chunk_data}"
    )
    resp = await client.chat.completions.create(
        model=os.environ.get("LLM_MODEL", DEFAULT_MODEL),
        max_tokens=4096,
        messages=[
            {"role": "system", "content": _SYSTEM_PROMPT_HYPOTHESIZE},
            {"role": "user", "content": user_content},
        ],
        response_format={"type": "json_object"},
    )
    content = resp.choices[0].message.content
    if content is None:
        return json.dumps({"hypotheses": []})
    return content
