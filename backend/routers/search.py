"""Search endpoint — literal (PostgreSQL FTS) and semantic (Qdrant) search over chunks."""

from __future__ import annotations

from fastapi import APIRouter

from backend.db import get_pool
from backend.models import Chunk, SearchRequest, SearchResult
from backend.services.qdrant_client import search_chunks

router = APIRouter(tags=["search"])


async def _fts_search(query: str, limit: int = 50) -> list[dict]:
    """Search chunks using PostgreSQL full-text search."""
    pool = get_pool()
    rows = await pool.fetch(
        """
        SELECT id, document_id, page, char_start, char_end, text, entities, qdrant_id
        FROM chunk
        WHERE to_tsvector('english', text) @@ plainto_tsquery('english', $1)
        ORDER BY ts_rank(to_tsvector('english', text), plainto_tsquery('english', $1)) DESC
        LIMIT $2
        """,
        query, limit,
    )
    return [dict(r) for r in rows]


@router.post("/api/search", response_model=SearchResult, summary="Search document chunks")
async def search(req: SearchRequest) -> SearchResult:
    if req.mode == "semantic":
        from backend.services.retriever import embed_query
        vector = embed_query(req.q)
        raw = await search_chunks(vector, limit=50)
        chunks = [
            Chunk(
                id=0,
                document_id=r.get("document_id"),
                page=r.get("page"),
                text=r["text"],
                entities=r.get("entities", []),
                qdrant_id=r.get("id"),
            )
            for r in raw
        ]
        return SearchResult(chunks=chunks, total=len(chunks), mode="semantic")

    raw = await _fts_search(req.q)
    chunks = [Chunk(**r) for r in raw]
    return SearchResult(chunks=chunks, total=len(chunks), mode="literal")
