"""Ask endpoint — Historian agent loop via SSE streaming."""

# NOTE: No 'from __future__ import annotations' here — FastAPI's Annotated/Body
# resolution requires runtime-evaluated type hints (PEP 563 stringifies them in
# a way that breaks Body() metadata extraction in some FastAPI versions).

import json
import asyncio
from typing import Annotated

from fastapi import APIRouter, Body, Request
from fastapi.responses import StreamingResponse
from slowapi import Limiter
from slowapi.util import get_remote_address

from backend.services.historian import Historian

router = APIRouter(tags=["ask"])

_limiter = Limiter(key_func=get_remote_address)


@router.post("/api/ask", summary="Ask a question about the corpus (Historian agent, SSE)")
@_limiter.limit("20/minute")
async def ask_question(
    request: Request,
    question: Annotated[str, Body(embed=True)],
):
    """Submit a question and receive a streaming SSE response from the Historian agent.

    Body: {"question": "..."}

    Event types:
      - round  : {"n": int, "tool": str, "args": {...}}
      - result : {"n": int, "summary": str}
      - answer : {"text": str, "citations": [...], "degraded": bool}
      - done   : {"rounds": int, "tokens_in": int, "tokens_out": int}
    """
    queue: asyncio.Queue = asyncio.Queue()

    async def on_event(event_type: str, data: dict) -> None:
        await queue.put((event_type, data))

    async def run_historian() -> None:
        historian = Historian()
        try:
            await historian.ask(question, on_event)
        except Exception as exc:
            await queue.put(("error", {"message": str(exc)}))
        finally:
            await queue.put(None)  # sentinel

    async def event_generator():
        task = asyncio.create_task(run_historian())
        try:
            while True:
                item = await queue.get()
                if item is None:
                    break
                event_type, data = item
                payload = json.dumps(data, default=str)
                yield f"event: {event_type}\ndata: {payload}\n\n"
        finally:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )
