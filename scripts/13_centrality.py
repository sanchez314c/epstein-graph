#!/usr/bin/env python3
"""
13_centrality.py — Compute centrality metrics and write to entity.metadata.

Loads entity + edge from Postgres into networkx. Computes PageRank, betweenness,
and eigenvector centrality. Merges results into entity.metadata.centrality as
JSONB: {"pagerank": float, "betweenness": float, "eigenvector": float}.

Uses JSONB merge so existing metadata keys are preserved.
Idempotent: overwrites centrality sub-key each run.
"""

import argparse
import os
import logging

import networkx as nx
import psycopg2

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("13_centrality")

DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    "postgresql://epstein:epstein_local_dev_only@127.0.0.1:5432/epstein_files",
)


def get_connection():
    return psycopg2.connect(DATABASE_URL)


def load_graph(cur):
    """Load entity + edge into networkx Graph. Returns (G, id_set)."""
    cur.execute("SELECT id FROM entity")
    node_ids = [str(r[0]) for r in cur.fetchall()]
    id_set = set(node_ids)

    cur.execute("SELECT src, dst FROM edge")
    edges = [(str(r[0]), str(r[1])) for r in cur.fetchall()
             if str(r[0]) in id_set and str(r[1]) in id_set]

    G = nx.Graph()
    G.add_nodes_from(node_ids)
    G.add_edges_from(edges)
    return G, id_set


def compute_centralities(G):
    """Compute PageRank, betweenness, and eigenvector centrality."""
    log.info("Computing PageRank...")
    pagerank = nx.pagerank(G, max_iter=200)

    log.info("Computing betweenness centrality (sampled k=500 for speed)...")
    k = min(500, G.number_of_nodes())
    betweenness = nx.betweenness_centrality(G, k=k, seed=42)

    log.info("Computing eigenvector centrality...")
    try:
        eigenvector = nx.eigenvector_centrality(G, max_iter=500)
    except nx.PowerIterationFailedConvergence:
        log.warning("Eigenvector centrality did not converge — using approximate")
        eigenvector = nx.eigenvector_centrality_numpy(G)

    return pagerank, betweenness, eigenvector


def write_centralities(cur, pagerank, betweenness, eigenvector, dry_run):
    """Merge centrality metrics into entity.metadata JSONB."""
    import json
    updated = 0
    for node_id in pagerank:
        centrality = {
            "pagerank": round(pagerank[node_id], 6),
            "betweenness": round(betweenness[node_id], 6),
            "eigenvector": round(eigenvector.get(node_id, 0.0), 6),
        }
        if dry_run:
            if updated < 10:
                log.info(f"[DRY RUN] Would update {node_id[:8]}... centrality={centrality}")
            updated += 1
            continue

        cur.execute(
            """
            UPDATE entity
            SET metadata = COALESCE(metadata, '{}'::jsonb)
                         || jsonb_build_object('centrality', %s::jsonb),
                updated_at = NOW()
            WHERE id = %s
            """,
            (json.dumps(centrality), node_id),
        )
        updated += 1

    return updated


def main():
    ap = argparse.ArgumentParser(description="Compute centrality metrics for entities")
    ap.add_argument("--dry-run", action="store_true", help="Skip writes to DB")
    args = ap.parse_args()

    conn = get_connection()
    cur = conn.cursor()

    G, id_set = load_graph(cur)
    log.info(f"Graph: {G.number_of_nodes()} nodes, {G.number_of_edges()} edges")

    if G.number_of_edges() < 1:
        log.info("No edges — nothing to compute")
        cur.close()
        conn.close()
        return

    pagerank, betweenness, eigenvector = compute_centralities(G)

    # Log top 20 by PageRank
    top_pr = sorted(pagerank.items(), key=lambda x: -x[1])[:20]
    log.info("Top 20 entities by PageRank:")
    for nid, score in top_pr:
        cur.execute("SELECT canonical_name FROM entity WHERE id = %s", (nid,))
        row = cur.fetchone()
        name = row[0] if row else nid[:8]
        log.info(f"  {score:.6f} {name}")

    updated = write_centralities(cur, pagerank, betweenness, eigenvector, args.dry_run)

    if not args.dry_run:
        conn.commit()

    log.info(f"Updated centrality for {updated} entities")

    cur.close()
    conn.close()
    log.info("Done")


if __name__ == "__main__":
    main()
