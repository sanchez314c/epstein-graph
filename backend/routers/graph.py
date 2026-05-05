"""Graph endpoint — returns Cytoscape-compatible nodes + edges for visualization."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, HTTPException, Query

from backend.db import get_pool
from backend.models import GraphData, GraphEdge, GraphNode

router = APIRouter(tags=["graph"])


@router.get("/api/graph", response_model=GraphData, summary="Graph data for Cytoscape visualization")
async def get_graph(
    seeds: str | None = None,
    depth: int = Query(1, ge=1, le=4),
    type: str | None = None,
    min_confidence: float = Query(0.0, ge=0.0, le=1.0),
    limit: int = Query(200, ge=1, le=2000),
) -> GraphData:
    """Return graph nodes and edges for visualization.

    Without seeds, auto-selects the most connected entities and returns
    edges between them (no neighbor expansion).
    """
    pool = get_pool()
    seed_ids: list[uuid.UUID] = []
    node_ids: set[uuid.UUID] = set()
    edge_list: list[GraphEdge] = []

    if seeds:
        try:
            seed_ids = [uuid.UUID(s.strip()) for s in seeds.split(",") if s.strip()]
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid UUID in seeds parameter")
        node_ids.update(seed_ids)
    else:
        type_filter = ""
        type_params: list[Any] = []
        idx = 1

        if type:
            type_filter = f"WHERE e.type = ${idx}"
            type_params.append(type)
            idx += 1

        rows = await pool.fetch(
            f"WITH edge_counts AS ("
            f"  SELECT entity_id, SUM(cnt) as edge_count FROM ("
            f"    SELECT src as entity_id, COUNT(*) as cnt FROM edge GROUP BY src"
            f"    UNION ALL"
            f"    SELECT dst as entity_id, COUNT(*) as cnt FROM edge GROUP BY dst"
            f"  ) sub GROUP BY entity_id ORDER BY edge_count DESC LIMIT ${idx}"
            f") "
            f"SELECT e.id FROM entity e "
            f"JOIN edge_counts ec ON ec.entity_id = e.id "
            f"{type_filter}",
            *type_params, limit,
        )
        seed_ids = [r["id"] for r in rows]
        node_ids.update(seed_ids)
        depth = 0

    if seeds:
        for _ in range(depth):
            if not node_ids:
                break
            id_list = list(node_ids)
            rows = await pool.fetch(
                "SELECT id, src, dst, edge_type, confidence, derivation, event_date "
                "FROM edge WHERE (src = ANY($1) OR dst = ANY($1)) AND confidence >= $2 "
                "ORDER BY confidence DESC LIMIT 2000",
                id_list,
                min_confidence,
            )
            seen_edge_ids = {e.id for e in edge_list}
            for r in rows:
                eid = str(r["id"])
                if eid not in seen_edge_ids:
                    edge_list.append(GraphEdge(
                        id=eid,
                        source=str(r["src"]),
                        target=str(r["dst"]),
                        edge_type=r["edge_type"],
                        label=r["edge_type"].replace("_", " "),
                        confidence=r["confidence"],
                        derivation=r["derivation"],
                        event_date=r["event_date"],
                    ))
                    seen_edge_ids.add(eid)
                node_ids.add(r["src"])
                node_ids.add(r["dst"])

    if seed_ids and not seeds:
        id_list = list(node_ids)
        rows = await pool.fetch(
            "SELECT id, src, dst, edge_type, confidence, derivation, event_date "
            "FROM edge "
            "WHERE src = ANY($1) AND dst = ANY($1) AND confidence >= $2 "
            "ORDER BY confidence DESC LIMIT 2000",
            id_list,
            min_confidence,
        )
        for r in rows:
            edge_list.append(GraphEdge(
                id=str(r["id"]),
                source=str(r["src"]),
                target=str(r["dst"]),
                edge_type=r["edge_type"],
                label=r["edge_type"].replace("_", " "),
                confidence=r["confidence"],
                derivation=r["derivation"],
                event_date=r["event_date"],
            ))

    if not node_ids:
        return GraphData(nodes=[], edges=[])

    final_ids = list(node_ids)[:limit]
    node_rows = await pool.fetch(
        "SELECT id, canonical_name, type, slug, status FROM entity WHERE id = ANY($1)",
        final_ids,
    )
    nodes = [
        GraphNode(
            id=str(r["id"]),
            label=r["canonical_name"],
            type=r["type"],
            slug=r["slug"] or "",
            status=r["status"],
        )
        for r in node_rows
    ]

    node_id_set = {n.id for n in nodes}
    filtered_edges = [e for e in edge_list if e.source in node_id_set and e.target in node_id_set]

    return GraphData(nodes=nodes, edges=filtered_edges)
