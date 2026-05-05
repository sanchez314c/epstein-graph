"""Backend LLM client — Z.AI (GLM-5.1) via OpenAI-compatible SDK.

Async variants for FastAPI endpoints. Streaming supported via OpenAI's
async chat stream iterator.
"""

from __future__ import annotations

import json
import os

from openai import AsyncOpenAI

DEFAULT_MODEL = os.environ.get("LLM_MODEL", "glm-5.1")
DEFAULT_BASE_URL = os.environ.get("ZAI_BASE_URL", "https://api.z.ai/api/coding/paas/v4")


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
