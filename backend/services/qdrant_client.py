"""Qdrant client wrapper with lazy init and graceful failure."""

from __future__ import annotations

from typing import Any

from qdrant_client import QdrantClient
from qdrant_client.http.exceptions import UnexpectedResponse

from backend.config import settings

_client: QdrantClient | None = None
_available: bool | None = None


def get_qdrant() -> QdrantClient | None:
    """Return Qdrant client if available, None otherwise."""
    global _client, _available
    if _available is False:
        return None
    if _client is not None:
        return _client
    try:
        _client = QdrantClient(url=settings.qdrant_url, timeout=5)
        _client.get_collections()
        _available = True
        return _client
    except Exception:
        _available = False
        return None


def is_available() -> bool:
    """Check if Qdrant is reachable."""
    return get_qdrant() is not None


async def search_chunks(query_vector: list[float], limit: int = 20) -> list[dict[str, Any]]:
    """Search for similar chunks by embedding vector."""
    client = get_qdrant()
    if client is None:
        return []
    try:
        results = client.search(
            collection_name="chunks",
            query_vector=query_vector,
            limit=limit,
        )
        return [
            {
                "id": str(r.id),
                "score": r.score,
                "text": r.payload.get("text", ""),
                "document_id": r.payload.get("document_id"),
                "page": r.payload.get("page"),
                "entities": r.payload.get("entities", []),
            }
            for r in results
        ]
    except Exception:
        return []
