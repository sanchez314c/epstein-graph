"""Seed entity + edge tables from graph_resolved/{nodes,edges}.json.

Field map (input -> entity):
  id -> metadata.legacy_id + slug
  n  -> canonical_name
  t  -> type
  a  -> aliases
  tg -> metadata.tags (and sets named_in_docs/accused/convicted bools)
  mc -> metadata.mention_count
  d  -> derivation

Field map (input -> edge):
  s  -> src (via legacy_id -> uuid lookup)
  t  -> dst
  r  -> edge_type
  c  -> confidence
  df -> event_date (first seen)
  dl -> metadata.last_seen_date
  w  -> metadata.weight
"""
import json
import os
import re
import sys
import uuid
from datetime import date
import psycopg2
from psycopg2.extras import execute_batch

ROOT = "/home/user/RAID/Development/Projects/portfolio/00-WORKBENCH/epstein/epstein-graph"
NODES_PATH = f"{ROOT}/graph_resolved/nodes.json"
EDGES_PATH = f"{ROOT}/graph_resolved/edges.json"

DSN = os.environ.get("DATABASE_URL",
    "postgresql://epstein:epstein_local_dev_only@127.0.0.1:5432/epstein_files")

TYPE_MAP = {
    "person":"person", "organization":"organization", "org":"organization",
    "place":"place", "location":"place", "aircraft":"aircraft",
    "shell_company":"shell_company", "event":"event", "document":"document",
}


def slugify(s, suffix=""):
    s = re.sub(r"[^\w\s-]", "", s.lower()).strip()
    s = re.sub(r"[\s_-]+", "-", s)
    if suffix:
        s = f"{s}-{suffix}"
    return s[:80] or f"entity-{suffix or 'x'}"


def make_uuid_from_legacy(legacy_id: str) -> uuid.UUID:
    # Deterministic UUIDv5 from legacy ID -> stable on re-seed
    return uuid.uuid5(uuid.NAMESPACE_URL, f"epstein-files:{legacy_id}")


def load_nodes():
    with open(NODES_PATH) as f:
        return json.load(f)


def load_edges():
    with open(EDGES_PATH) as f:
        return json.load(f)


def parse_date(s):
    if not s or not isinstance(s, str):
        return None
    try:
        y, m, d = s.split("-")
        return date(int(y), int(m), int(d))
    except Exception:
        return None


def main():
    nodes = load_nodes()
    edges = load_edges()
    print(f"[seed] {len(nodes)} nodes, {len(edges)} edges to insert", file=sys.stderr)

    legacy_to_uuid = {}
    used_slugs = set()

    entity_rows = []
    for n in nodes:
        legacy = n["id"]
        u = make_uuid_from_legacy(legacy)
        legacy_to_uuid[legacy] = u

        tags = n.get("tg", []) or []
        metadata = {
            "legacy_id": legacy,
            "tags": tags,
            "mention_count": n.get("mc", 0),
            "merged_from": n.get("_merged_from", []),
        }

        # slug — unique
        base_slug = slugify(n["n"])
        slug = base_slug
        counter = 1
        while slug in used_slugs:
            counter += 1
            slug = f"{base_slug}-{counter}"
        used_slugs.add(slug)

        entity_rows.append((
            str(u),
            n["n"],
            n.get("a", []) or [],
            TYPE_MAP.get(n.get("t", "person"), "person"),
            slug,
            json.dumps(metadata),
            n.get("d", "secondary_extraction"),
            "published",
            "named_in_docs" in tags,
            "accused" in tags or "perpetrator" in tags,
            "convicted" in tags,
        ))

    edge_rows = []
    for e in edges:
        s = legacy_to_uuid.get(e["s"])
        t = legacy_to_uuid.get(e["t"])
        if not s or not t:
            continue
        metadata = {
            "weight": e.get("w"),
            "last_seen_date": e.get("dl"),
        }
        edge_rows.append((
            str(s),
            str(t),
            e["r"],
            float(e.get("c", 0.5)),
            "co_occurrence_inferred",
            parse_date(e.get("df")),
            json.dumps(metadata),
        ))

    conn = psycopg2.connect(DSN)
    with conn, conn.cursor() as cur:
        print("[seed] truncating entity, edge", file=sys.stderr)
        cur.execute("TRUNCATE entity, edge RESTART IDENTITY CASCADE;")
        print(f"[seed] inserting {len(entity_rows)} entities...", file=sys.stderr)
        execute_batch(cur,
            """INSERT INTO entity
               (id, canonical_name, aliases, type, slug, metadata,
                derivation, status, named_in_docs, accused, convicted)
               VALUES (%s,%s,%s,%s,%s,%s::jsonb,%s,%s,%s,%s,%s)""",
            entity_rows, page_size=500)
        print(f"[seed] inserting {len(edge_rows)} edges...", file=sys.stderr)
        execute_batch(cur,
            """INSERT INTO edge
               (src, dst, edge_type, confidence, derivation, event_date, metadata)
               VALUES (%s,%s,%s,%s,%s,%s,%s::jsonb)""",
            edge_rows, page_size=500)
    conn.close()

    print("[seed] done.", file=sys.stderr)


if __name__ == "__main__":
    main()
