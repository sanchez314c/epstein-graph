"""Historian agent tools — 8 async handlers + dispatcher.

Each handler returns a raw dict; truncation to 2000 chars is done by
historian.py before feeding results back to the LLM.
"""

from __future__ import annotations

import logging
from collections import deque
from typing import Any

import asyncpg

from backend.services import qdrant_client as _qdrant

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Tool schemas (OpenAI function-calling format)
# ---------------------------------------------------------------------------

TOOL_SCHEMAS: list[dict] = [
    {
        "type": "function",
        "function": {
            "name": "search_semantic",
            "description": (
                "Vector search over 1.55M document chunks. Use for open-ended "
                "'who/what/where' questions before you know which entity to focus on. "
                "Returns chunks with doc_id, page, and entity mentions."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string"},
                    "top_k": {"type": "integer", "default": 15, "maximum": 40},
                    "entity_filter": {
                        "type": "string",
                        "description": "Optional: restrict to chunks mentioning this entity UUID.",
                    },
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_text",
            "description": (
                "Postgres full-text + pg_trgm fuzzy search over entity names and aliases. "
                "Use to resolve a name ('Jeffrey Epstein', 'JPM', 'Little Saint James') "
                "to an entity UUID before graph queries."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string"},
                    "entity_type": {
                        "type": "string",
                        "enum": [
                            "person",
                            "organization",
                            "place",
                            "shell_company",
                            "aircraft",
                            "event",
                            "document",
                        ],
                    },
                    "limit": {"type": "integer", "default": 10},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_entity",
            "description": (
                "Fetch full entity profile: canonical_name, aliases, type, tags, "
                "mention_count, centrality scores, top 20 neighbors by edge confidence."
            ),
            "parameters": {
                "type": "object",
                "properties": {"entity_id": {"type": "string", "format": "uuid"}},
                "required": ["entity_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_edges",
            "description": (
                "List edges for an entity. Filter by direction (out/in/both), "
                "edge_type, min_confidence. Returns up to 50 edges sorted by confidence."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "entity_id": {"type": "string", "format": "uuid"},
                    "direction": {
                        "type": "string",
                        "enum": ["out", "in", "both"],
                        "default": "both",
                    },
                    "edge_type": {
                        "type": "string",
                        "description": "Optional canonical type e.g. 'met_with', 'traveled_with', 'owns'.",
                    },
                    "min_confidence": {"type": "number", "default": 0.5},
                    "limit": {"type": "integer", "default": 50},
                },
                "required": ["entity_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "traverse_graph",
            "description": (
                "BFS walk from an entity up to depth N, returning a subgraph "
                "(nodes + edges). Use for 'who connects X to Y' style questions. Max depth 3."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "seed_entity_id": {"type": "string", "format": "uuid"},
                    "depth": {"type": "integer", "default": 2, "maximum": 3},
                    "edge_types": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Optional filter to specific canonical types.",
                    },
                    "target_entity_id": {
                        "type": "string",
                        "format": "uuid",
                        "description": "Optional: if set, returns shortest path instead of full subgraph.",
                    },
                },
                "required": ["seed_entity_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_document",
            "description": (
                "Fetch document metadata + a specific page/chunk text for quoting. "
                "Always call this before quoting a document — never quote from the "
                "search_semantic snippet alone (snippets are truncated)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "doc_id": {"type": "string", "format": "uuid"},
                    "page": {"type": "integer"},
                    "chunk_id": {"type": "string", "format": "uuid"},
                },
                "required": ["doc_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_contradictions",
            "description": (
                "Return NLI-flagged contradictions involving an entity (claims that "
                "contradict each other per roberta-large-mnli). Essential before "
                "asserting a contested fact."
            ),
            "parameters": {
                "type": "object",
                "properties": {"entity_id": {"type": "string", "format": "uuid"}},
                "required": ["entity_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_community",
            "description": (
                "Return a community's members + LLM-generated label + cohesion. "
                "Useful for 'who's in X's inner circle' questions."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "community_id": {"type": "integer"},
                    "entity_id": {
                        "type": "string",
                        "format": "uuid",
                        "description": "Alternative: look up community by a member entity.",
                    },
                },
            },
        },
    },
]

# ---------------------------------------------------------------------------
# Dispatcher
# ---------------------------------------------------------------------------


async def execute_tool(
    name: str, args: dict[str, Any], conn: asyncpg.Connection
) -> dict[str, Any]:
    """Route tool call to the correct handler and return a raw dict."""
    handlers = {
        "search_semantic": _wrap_search_semantic,
        "search_text": _wrap_search_text,
        "get_entity": _wrap_get_entity,
        "get_edges": _wrap_get_edges,
        "traverse_graph": _wrap_traverse_graph,
        "get_document": _wrap_get_document,
        "get_contradictions": _wrap_get_contradictions,
        "get_community": _wrap_get_community,
    }
    handler = handlers.get(name)
    if handler is None:
        return {"error": f"Unknown tool: {name}"}
    try:
        return await handler(args, conn)
    except Exception as exc:
        logger.exception("Tool %s failed: %s", name, exc)
        return {"error": str(exc)}


# ---------------------------------------------------------------------------
# Handler wrappers (parse args then call typed handlers)
# ---------------------------------------------------------------------------


async def _wrap_search_semantic(args: dict, conn: asyncpg.Connection) -> dict:
    return await tool_search_semantic(
        query=args["query"],
        top_k=int(args.get("top_k", 15)),
        entity_filter=args.get("entity_filter"),
    )


async def _wrap_search_text(args: dict, conn: asyncpg.Connection) -> dict:
    return await tool_search_text(
        query=args["query"],
        entity_type=args.get("entity_type"),
        limit=int(args.get("limit", 10)),
        conn=conn,
    )


async def _wrap_get_entity(args: dict, conn: asyncpg.Connection) -> dict:
    return await tool_get_entity(entity_id=args["entity_id"], conn=conn)


async def _wrap_get_edges(args: dict, conn: asyncpg.Connection) -> dict:
    return await tool_get_edges(
        entity_id=args["entity_id"],
        direction=args.get("direction", "both"),
        edge_type=args.get("edge_type"),
        min_confidence=float(args.get("min_confidence", 0.5)),
        limit=int(args.get("limit", 50)),
        conn=conn,
    )


async def _wrap_traverse_graph(args: dict, conn: asyncpg.Connection) -> dict:
    return await tool_traverse_graph(
        seed_entity_id=args["seed_entity_id"],
        depth=min(int(args.get("depth", 2)), 3),
        edge_types=args.get("edge_types"),
        target_entity_id=args.get("target_entity_id"),
        conn=conn,
    )


async def _wrap_get_document(args: dict, conn: asyncpg.Connection) -> dict:
    return await tool_get_document(
        doc_id=args["doc_id"],
        page=args.get("page"),
        chunk_id=args.get("chunk_id"),
        conn=conn,
    )


async def _wrap_get_contradictions(args: dict, conn: asyncpg.Connection) -> dict:
    return await tool_get_contradictions(entity_id=args["entity_id"], conn=conn)


async def _wrap_get_community(args: dict, conn: asyncpg.Connection) -> dict:
    return await tool_get_community(
        community_id=args.get("community_id"),
        entity_id=args.get("entity_id"),
        conn=conn,
    )


# ---------------------------------------------------------------------------
# Typed tool handlers
# ---------------------------------------------------------------------------


async def tool_search_semantic(
    query: str,
    top_k: int = 15,
    entity_filter: str | None = None,
) -> dict[str, Any]:
    """Vector search via Qdrant. Gracefully returns empty if Qdrant unreachable."""
    # We need an embedding to query Qdrant. Attempt to get one from the embed
    # service. If unavailable, return empty hits — caller handles degraded mode.
    try:
        import httpx
        from backend.config import settings

        async with httpx.AsyncClient(timeout=5.0) as http:
            resp = await http.post(
                f"http://127.0.0.1:{settings.embed_svc_port}/embed",
                json={"text": query},
            )
            resp.raise_for_status()
            vector: list[float] = resp.json()["embedding"]
    except Exception as exc:
        logger.warning("Embed service unavailable for search_semantic: %s", exc)
        return {"hits": [], "note": "Qdrant/embed unavailable — no vector results"}

    raw = await _qdrant.search_chunks(query_vector=vector, limit=top_k)

    hits = []
    for r in raw:
        # Apply entity_filter if provided
        entities: list[str] = r.get("entities", [])
        if entity_filter and str(entity_filter) not in [str(e) for e in entities]:
            continue
        hits.append(
            {
                "doc_id": r.get("document_id"),
                "page": r.get("page"),
                "text": r.get("text", ""),
                "score": r.get("score"),
                "entity_ids": entities,
            }
        )

    return {"hits": hits}


async def tool_search_text(
    query: str,
    entity_type: str | None = None,
    limit: int = 10,
    conn: asyncpg.Connection | None = None,
) -> dict[str, Any]:
    """pg_trgm fuzzy match over entity canonical_name + aliases."""
    assert conn is not None

    if entity_type:
        rows = await conn.fetch(
            """
            SELECT id, canonical_name, type, slug,
                   similarity(canonical_name, $1::text) AS sim
            FROM entity
            WHERE type = $3
              AND (canonical_name % $1::text OR $1::text = ANY(aliases))
            ORDER BY sim DESC
            LIMIT $2
            """,
            query,
            limit,
            entity_type,
        )
    else:
        rows = await conn.fetch(
            """
            SELECT id, canonical_name, type, slug,
                   similarity(canonical_name, $1::text) AS sim
            FROM entity
            WHERE canonical_name % $1::text OR $1::text = ANY(aliases)
            ORDER BY sim DESC
            LIMIT $2
            """,
            query,
            limit,
        )

    results = [
        {
            "entity_id": str(r["id"]),
            "canonical_name": r["canonical_name"],
            "type": r["type"],
            "slug": r["slug"],
            "similarity": round(float(r["sim"]), 4),
        }
        for r in rows
    ]
    return {"results": results, "count": len(results)}


async def tool_get_entity(
    entity_id: str,
    conn: asyncpg.Connection,
) -> dict[str, Any]:
    """Full entity row + top 20 edges by confidence."""
    row = await conn.fetchrow(
        "SELECT id, canonical_name, aliases, type, slug, metadata, derivation, "
        "status, named_in_docs, accused, convicted, created_at, updated_at "
        "FROM entity WHERE id = $1",
        entity_id,
    )
    if row is None:
        return {"error": f"Entity {entity_id} not found"}

    entity: dict[str, Any] = {
        "id": str(row["id"]),
        "canonical_name": row["canonical_name"],
        "aliases": list(row["aliases"] or []),
        "type": row["type"],
        "slug": row["slug"],
        "metadata": dict(row["metadata"] or {}),
        "derivation": row["derivation"],
        "status": row["status"],
        "named_in_docs": row["named_in_docs"],
        "accused": row["accused"],
        "convicted": row["convicted"],
    }

    # Top 20 neighbours by confidence
    edges = await conn.fetch(
        """
        SELECT e.id, e.src, e.dst, e.edge_type, e.confidence, e.event_date,
               src_ent.canonical_name AS src_name,
               dst_ent.canonical_name AS dst_name
        FROM edge e
        JOIN entity src_ent ON src_ent.id = e.src
        JOIN entity dst_ent ON dst_ent.id = e.dst
        WHERE e.src = $1 OR e.dst = $1
        ORDER BY e.confidence DESC
        LIMIT 20
        """,
        entity_id,
    )

    entity["top_edges"] = [
        {
            "id": str(r["id"]),
            "src": str(r["src"]),
            "src_name": r["src_name"],
            "dst": str(r["dst"]),
            "dst_name": r["dst_name"],
            "edge_type": r["edge_type"],
            "confidence": float(r["confidence"]),
            "event_date": str(r["event_date"]) if r["event_date"] else None,
        }
        for r in edges
    ]
    return entity


async def tool_get_edges(
    entity_id: str,
    direction: str = "both",
    edge_type: str | None = None,
    min_confidence: float = 0.5,
    limit: int = 50,
    conn: asyncpg.Connection | None = None,
) -> dict[str, Any]:
    """Edges for an entity, filtered by direction/type/confidence."""
    assert conn is not None

    # Build WHERE clause for direction
    if direction == "out":
        dir_clause = "e.src = $1"
    elif direction == "in":
        dir_clause = "e.dst = $1"
    else:
        dir_clause = "(e.src = $1 OR e.dst = $1)"

    params: list[Any] = [entity_id, min_confidence, limit]
    type_clause = ""
    if edge_type:
        params.insert(2, edge_type)  # becomes $3, push limit to $4
        type_clause = "AND e.edge_type = $3"
        # Rebuild param positions
        query = f"""
            SELECT e.id, e.src, e.dst, e.edge_type, e.confidence, e.derivation,
                   e.event_date, e.metadata,
                   src_ent.canonical_name AS src_name,
                   dst_ent.canonical_name AS dst_name
            FROM edge e
            JOIN entity src_ent ON src_ent.id = e.src
            JOIN entity dst_ent ON dst_ent.id = e.dst
            WHERE {dir_clause}
              AND e.confidence >= $2
              {type_clause}
            ORDER BY e.confidence DESC
            LIMIT $4
        """
        rows = await conn.fetch(query, entity_id, min_confidence, edge_type, limit)
    else:
        query = f"""
            SELECT e.id, e.src, e.dst, e.edge_type, e.confidence, e.derivation,
                   e.event_date, e.metadata,
                   src_ent.canonical_name AS src_name,
                   dst_ent.canonical_name AS dst_name
            FROM edge e
            JOIN entity src_ent ON src_ent.id = e.src
            JOIN entity dst_ent ON dst_ent.id = e.dst
            WHERE {dir_clause}
              AND e.confidence >= $2
            ORDER BY e.confidence DESC
            LIMIT $3
        """
        rows = await conn.fetch(query, entity_id, min_confidence, limit)

    edges = [
        {
            "id": str(r["id"]),
            "src": str(r["src"]),
            "src_name": r["src_name"],
            "dst": str(r["dst"]),
            "dst_name": r["dst_name"],
            "edge_type": r["edge_type"],
            "confidence": float(r["confidence"]),
            "derivation": r["derivation"],
            "event_date": str(r["event_date"]) if r["event_date"] else None,
        }
        for r in rows
    ]
    return {"entity_id": entity_id, "direction": direction, "edges": edges, "count": len(edges)}


async def tool_traverse_graph(
    seed_entity_id: str,
    depth: int = 2,
    edge_types: list[str] | None = None,
    target_entity_id: str | None = None,
    conn: asyncpg.Connection | None = None,
) -> dict[str, Any]:
    """BFS up to depth 3. Returns subgraph or shortest path."""
    assert conn is not None
    depth = min(depth, 3)

    # BFS state
    visited_nodes: set[str] = {seed_entity_id}
    collected_edges: list[dict] = []
    queue: deque[tuple[str, int]] = deque([(seed_entity_id, 0)])
    # For shortest-path: track parent
    parent: dict[str, str | None] = {seed_entity_id: None}
    found_target = False

    while queue:
        current_id, current_depth = queue.popleft()
        if current_depth >= depth:
            continue

        # Fetch neighbors
        type_filter = ""
        fetch_args: list[Any] = [current_id]
        if edge_types:
            type_filter = "AND e.edge_type = ANY($2::text[])"
            fetch_args.append(edge_types)

        rows = await conn.fetch(
            f"""
            SELECT e.id, e.src, e.dst, e.edge_type, e.confidence, e.event_date,
                   src_ent.canonical_name AS src_name,
                   dst_ent.canonical_name AS dst_name
            FROM edge e
            JOIN entity src_ent ON src_ent.id = e.src
            JOIN entity dst_ent ON dst_ent.id = e.dst
            WHERE (e.src = $1 OR e.dst = $1)
              {type_filter}
            ORDER BY e.confidence DESC
            LIMIT 100
            """,
            *fetch_args,
        )

        for row in rows:
            edge_dict = {
                "id": str(row["id"]),
                "src": str(row["src"]),
                "src_name": row["src_name"],
                "dst": str(row["dst"]),
                "dst_name": row["dst_name"],
                "edge_type": row["edge_type"],
                "confidence": float(row["confidence"]),
                "event_date": str(row["event_date"]) if row["event_date"] else None,
            }

            neighbor_id = str(row["dst"]) if str(row["src"]) == current_id else str(row["src"])

            if edge_dict["id"] not in {e["id"] for e in collected_edges}:
                collected_edges.append(edge_dict)

            if neighbor_id not in visited_nodes:
                visited_nodes.add(neighbor_id)
                parent[neighbor_id] = current_id
                queue.append((neighbor_id, current_depth + 1))

                if target_entity_id and neighbor_id == target_entity_id:
                    found_target = True

        if found_target:
            break

    # If target requested, reconstruct path
    if target_entity_id:
        if target_entity_id not in parent:
            return {"path": None, "note": "No path found within depth limit"}
        path: list[str] = []
        node = target_entity_id
        while node is not None:
            path.append(node)
            node = parent.get(node)  # type: ignore[assignment]
        path.reverse()
        return {"path": path, "length": len(path) - 1}

    # Return subgraph
    node_ids = list(visited_nodes)
    # Fetch canonical names for all nodes
    node_rows = await conn.fetch(
        "SELECT id, canonical_name, type FROM entity WHERE id = ANY($1::uuid[])",
        node_ids,
    )
    nodes = [
        {"id": str(r["id"]), "canonical_name": r["canonical_name"], "type": r["type"]}
        for r in node_rows
    ]
    return {
        "nodes": nodes,
        "edges": collected_edges,
        "node_count": len(nodes),
        "edge_count": len(collected_edges),
    }


async def tool_get_document(
    doc_id: str,
    page: int | None = None,
    chunk_id: str | None = None,
    conn: asyncpg.Connection | None = None,
) -> dict[str, Any]:
    """Document metadata + optional page text."""
    assert conn is not None

    doc_row = await conn.fetchrow(
        "SELECT id, title, path, source_category, doc_type, page_count, "
        "ocr_status, entry_date_filed, metadata FROM document WHERE id = $1",
        doc_id,
    )
    if doc_row is None:
        return {"error": f"Document {doc_id} not found"}

    result: dict[str, Any] = {
        "doc_id": str(doc_row["id"]),
        "title": doc_row["title"],
        "path": doc_row["path"],
        "source_category": doc_row["source_category"],
        "doc_type": doc_row["doc_type"],
        "page_count": doc_row["page_count"],
        "ocr_status": doc_row["ocr_status"],
        "entry_date_filed": str(doc_row["entry_date_filed"]) if doc_row["entry_date_filed"] else None,
    }

    # Fetch page text
    if chunk_id is not None:
        chunk_row = await conn.fetchrow(
            "SELECT page, text FROM chunk WHERE id = $1 AND document_id = $2",
            int(chunk_id) if chunk_id.isdigit() else chunk_id,
            doc_id,
        )
        if chunk_row:
            result["page"] = chunk_row["page"]
            result["text"] = chunk_row["text"]
    elif page is not None:
        # Concatenate all chunks for this page
        chunk_rows = await conn.fetch(
            "SELECT text FROM chunk WHERE document_id = $1 AND page = $2 ORDER BY char_start",
            doc_id,
            page,
        )
        result["page"] = page
        result["text"] = " ".join(r["text"] for r in chunk_rows)

    return result


async def tool_get_contradictions(
    entity_id: str,
    conn: asyncpg.Connection | None = None,
) -> dict[str, Any]:
    """NLI-flagged contradictions where entity is the topic or claim subject/object."""
    assert conn is not None

    rows = await conn.fetch(
        """
        SELECT c.id, c.topic, c.claim_a_id, c.claim_b_id, c.nli_score, c.summary,
               ca.predicate AS pred_a, ca.source_quote AS quote_a,
               cb.predicate AS pred_b, cb.source_quote AS quote_b
        FROM contradiction c
        LEFT JOIN claim ca ON ca.id = c.claim_a_id
        LEFT JOIN claim cb ON cb.id = c.claim_b_id
        WHERE c.topic = $1
           OR ca.subject = $1
           OR cb.subject = $1
           OR ca.object_entity = $1
           OR cb.object_entity = $1
        ORDER BY c.nli_score DESC NULLS LAST
        LIMIT 20
        """,
        entity_id,
    )

    contradictions = [
        {
            "id": str(r["id"]),
            "topic_entity_id": str(r["topic"]) if r["topic"] else None,
            "claim_a_id": str(r["claim_a_id"]) if r["claim_a_id"] else None,
            "claim_b_id": str(r["claim_b_id"]) if r["claim_b_id"] else None,
            "nli_score": float(r["nli_score"]) if r["nli_score"] is not None else None,
            "summary": r["summary"],
            "predicate_a": r["pred_a"],
            "quote_a": r["quote_a"],
            "predicate_b": r["pred_b"],
            "quote_b": r["quote_b"],
        }
        for r in rows
    ]
    return {"entity_id": entity_id, "contradictions": contradictions, "count": len(contradictions)}


async def tool_get_community(
    community_id: int | None = None,
    entity_id: str | None = None,
    conn: asyncpg.Connection | None = None,
) -> dict[str, Any]:
    """Community record + members. Look up by community_id or by member entity."""
    assert conn is not None

    if community_id is not None:
        row = await conn.fetchrow(
            "SELECT id, algorithm, label, description, members, cohesion "
            "FROM community WHERE id = $1",
            community_id,
        )
    elif entity_id is not None:
        row = await conn.fetchrow(
            "SELECT id, algorithm, label, description, members, cohesion "
            "FROM community WHERE $1::uuid = ANY(members) LIMIT 1",
            entity_id,
        )
    else:
        return {"error": "Provide community_id or entity_id"}

    if row is None:
        return {"error": "Community not found"}

    member_ids = [str(m) for m in (row["members"] or [])]

    # Fetch member names (cap at 50 for response size)
    member_rows = await conn.fetch(
        "SELECT id, canonical_name, type FROM entity WHERE id = ANY($1::uuid[]) LIMIT 50",
        member_ids[:50],
    )

    return {
        "community_id": row["id"],
        "algorithm": row["algorithm"],
        "label": row["label"],
        "description": row["description"],
        "cohesion": float(row["cohesion"]) if row["cohesion"] is not None else None,
        "member_count": len(member_ids),
        "members": [
            {"id": str(r["id"]), "canonical_name": r["canonical_name"], "type": r["type"]}
            for r in member_rows
        ],
    }
