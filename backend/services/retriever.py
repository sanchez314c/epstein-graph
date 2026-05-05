"""Retriever: embed query, search Qdrant, rerank, return top chunks with citations."""

from __future__ import annotations

from typing import Any

from backend.services.qdrant_client import search_chunks

_embedder = None
_reranker = None


def _get_embedder():
    global _embedder
    if _embedder is None:
        from sentence_transformers import SentenceTransformer
        _embedder = SentenceTransformer("sentence-transformers/all-mpnet-base-v2")
    return _embedder


def _get_reranker():
    global _reranker
    if _reranker is None:
        from sentence_transformers import CrossEncoder
        _reranker = CrossEncoder("cross-encoder/ms-marco-MiniLM-L-6-v2")
    return _reranker


def embed_query(question: str) -> list[float]:
    """Embed a question using the same model as the corpus."""
    model = _get_embedder()
    return model.encode(question, normalize_embeddings=True).tolist()


def rerank(query: str, results: list[dict[str, Any]], top_k: int = 8) -> list[dict[str, Any]]:
    """Rerank search results using cross-encoder."""
    if not results:
        return []
    reranker = _get_reranker()
    pairs = [(query, r["text"]) for r in results]
    scores = reranker.predict(pairs)
    scored = list(zip(results, scores))
    scored.sort(key=lambda x: x[1], reverse=True)
    return [r for r, _ in scored[:top_k]]


async def retrieve(question: str, top_k: int = 8) -> list[dict[str, Any]]:
    """Full retrieval pipeline: embed -> Qdrant search -> rerank -> top-k."""
    vector = embed_query(question)
    candidates = await search_chunks(vector, limit=20)
    if not candidates:
        return []
    return rerank(question, candidates, top_k=top_k)
