#!/usr/bin/env python3
"""
12_community_detection.py — Community detection on the entity graph via python-louvain.

Loads entity + edge from Postgres into networkx. Runs Louvain community detection.
Inserts communities into `community` table with algorithm='louvain',
members=[uuid,...], cohesion=<modularity contribution>.

Skips communities with < 3 members.
Idempotent: clears previous louvain communities before inserting new ones.
"""

import argparse
import os
import logging

import networkx as nx
import psycopg2
from community import best_partition

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("12_community_detection")

DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    "postgresql://epstein:epstein_local_dev_only@127.0.0.1:5432/epstein_files",
)
MIN_MEMBERS = 3


def get_connection():
    return psycopg2.connect(DATABASE_URL)


def load_graph(cur):
    """Load entity nodes + edges from Postgres into a networkx Graph."""
    cur.execute("SELECT id FROM entity")
    node_ids = [str(r[0]) for r in cur.fetchall()]

    cur.execute("SELECT src, dst, confidence FROM edge")
    edges = [(str(r[0]), str(r[1]), float(r[2])) for r in cur.fetchall()]

    G = nx.Graph()
    G.add_nodes_from(node_ids)
    for src, dst, weight in edges:
        G.add_edge(src, dst, weight=weight)

    return G, node_ids


def detect_communities(G):
    """Run Louvain community detection. Returns partition dict {node_id: community_id}."""
    partition = best_partition(G, weight="weight")
    return partition


def compute_modularity_contribution(G, partition, community_id):
    """Compute modularity contribution for a single community."""
    members = {n for n, c in partition.items() if c == community_id}
    if not members:
        return 0.0

    m = G.size(weight="weight")
    if m == 0:
        return 0.0

    # Sum of internal edges
    lc = sum(G[u][v].get("weight", 1.0) for u, v in G.subgraph(members).edges())

    # Sum of degrees
    dc = sum(G.degree(n, weight="weight") for n in members)

    return (lc / (2 * m)) - (dc / (2 * m)) ** 2


def insert_communities(cur, partition, G, dry_run, min_members=MIN_MEMBERS):
    """Insert communities into the DB. Returns count of inserted communities."""
    # Group by community
    from collections import defaultdict
    groups = defaultdict(list)
    for node_id, comm_id in partition.items():
        groups[comm_id].append(node_id)

    # Filter small communities
    valid = {cid: members for cid, members in groups.items() if len(members) >= min_members}
    log.info(f"Communities found: {len(groups)}, valid (>={min_members} members): {len(valid)}")

    if not valid:
        return 0

    # Clear existing louvain communities for idempotency
    if not dry_run:
        cur.execute("DELETE FROM community WHERE algorithm = 'louvain'")
        log.info("Cleared previous louvain communities")

    inserted = 0
    for comm_id, members in sorted(valid.items(), key=lambda x: -len(x[1])):
        cohesion = compute_modularity_contribution(G, partition, comm_id)

        if dry_run:
            log.info(f"[DRY RUN] Community {comm_id}: {len(members)} members, cohesion={cohesion:.4f}")
            inserted += 1
            continue

        cur.execute(
            """
            INSERT INTO community (algorithm, members, cohesion)
            VALUES ('louvain', %s::uuid[], %s)
            """,
            (members, cohesion),
        )
        inserted += 1

    return inserted


def main():
    ap = argparse.ArgumentParser(description="Community detection via Louvain")
    ap.add_argument("--dry-run", action="store_true", help="Skip writes to DB")
    ap.add_argument("--min-members", type=int, default=MIN_MEMBERS,
                    help="Minimum community size to record")
    args = ap.parse_args()

    conn = get_connection()
    cur = conn.cursor()

    G, node_ids = load_graph(cur)
    log.info(f"Graph: {G.number_of_nodes()} nodes, {G.number_of_edges()} edges")

    if G.number_of_edges() < 1:
        log.info("No edges in graph — exiting")
        cur.close()
        conn.close()
        return

    log.info("Running Louvain community detection...")
    partition = detect_communities(G)

    num_communities = len(set(partition.values()))
    log.info(f"Detected {num_communities} communities")

    inserted = insert_communities(cur, partition, G, args.dry_run, min_members=args.min_members)

    if not args.dry_run:
        conn.commit()

    # Log top 10 communities by size
    from collections import Counter
    sizes = Counter(partition.values())
    log.info("Top 10 communities by size:")
    for cid, count in sizes.most_common(10):
        log.info(f"  Community {cid}: {count} members")

    log.info(f"Inserted: {inserted} communities")

    cur.close()
    conn.close()
    log.info("Done")


if __name__ == "__main__":
    main()
