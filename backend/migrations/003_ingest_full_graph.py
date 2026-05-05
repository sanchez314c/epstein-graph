"""Ingest 08-output graph_resolved/nodes.json + edges.json into Postgres.

This replaces the initial 1,755-entity seed with the full 731,846-node graph
produced by the complete NER+08_graph_build pipeline.

Strategy:
  1. TRUNCATE entity, edge, claim, insight (CASCADE wipes rhowardstone seed)
  2. For each legacy ID in nodes.json, derive a UUIDv5 and insert into entity
  3. For each edge, look up src/dst UUIDs, insert into edge
  4. Store legacy_id + aliases + derivation in entity.metadata

Leaves: document, chunk, event, community, contradiction, review_request empty
(separate ingestion scripts will handle those).

Run:
  app_env/bin/python backend/migrations/003_ingest_full_graph.py
"""
from __future__ import annotations

import json
import os
import re
import sys
import uuid
from datetime import date
from pathlib import Path

import psycopg2
from psycopg2.extras import execute_batch

ROOT = Path("/home/user/RAID/Development/Projects/portfolio/00-WORKBENCH/epstein/epstein-graph")
NODES = ROOT / "graph" / "nodes.json"
EDGES = ROOT / "graph" / "edges.json"

DSN = os.environ.get(
    "DATABASE_URL",
    "postgresql://epstein:epstein_local_dev_only@127.0.0.1:5432/epstein_files",
)

TYPE_MAP = {
    "person": "person",
    "organization": "organization",
    "org": "organization",
    "place": "place",
    "location": "place",
    "aircraft": "aircraft",
    "shell_company": "shell_company",
    "event": "event",
    "document": "document",
}


def slugify(s: str, suffix: str = "") -> str:
    s = re.sub(r"[^\w\s-]", "", (s or "").lower()).strip()
    s = re.sub(r"[\s_-]+", "-", s)
    if suffix:
        s = f"{s}-{suffix}"
    return s[:80] or f"entity-{suffix or 'x'}"


def uuid_from_legacy(legacy_id: str) -> uuid.UUID:
    return uuid.uuid5(uuid.NAMESPACE_URL, f"epstein-files:{legacy_id}")


def parse_date(s):
    if not s or not isinstance(s, str):
        return None
    try:
        y, m, d = s.split("-")
        return date(int(y), int(m), int(d))
    except Exception:
        return None


def load_nodes():
    print(f"loading {NODES}...", file=sys.stderr)
    with open(NODES) as f:
        data = json.load(f)
    print(f"  got {len(data)} node records", file=sys.stderr)
    return data


def load_edges():
    print(f"loading {EDGES}...", file=sys.stderr)
    with open(EDGES) as f:
        data = json.load(f)
    print(f"  got {len(data)} edge records", file=sys.stderr)
    return data


def main():
    nodes = load_nodes()
    edges = load_edges()

    legacy_to_uuid: dict[str, uuid.UUID] = {}
    used_slugs: set[str] = set()
    entity_rows = []

    for n in nodes:
        # nodes from 08 have these field shapes (trimmed_nodes format):
        # {"id": "p:xxx", "n": "Name", "t": "person", "a": [...aliases], "tg": [tags], "mc": count, "nc": count, "d": derivation}
        legacy = n.get("id")
        if not legacy:
            continue
        u = uuid_from_legacy(legacy)
        legacy_to_uuid[legacy] = u

        name = n.get("n") or n.get("canonical_name") or "Unknown"
        aliases = n.get("a") or n.get("aliases") or []
        etype = TYPE_MAP.get(n.get("t") or n.get("type") or "person", "person")
        tags = n.get("tg") or []
        if isinstance(tags, dict):
            tags = [k for k, v in tags.items() if v]
        mc = n.get("mc") or n.get("mention_count") or 0
        nc = n.get("nc") or n.get("our_ner_mention_count") or 0
        derivation = n.get("d") or n.get("derivation") or "unknown"

        base_slug = slugify(name)
        slug = base_slug
        counter = 1
        while slug in used_slugs:
            counter += 1
            slug = f"{base_slug}-{counter}"
        used_slugs.add(slug)

        metadata = {
            "legacy_id": legacy,
            "tags": tags,
            "mention_count": mc,
            "ner_mention_count": nc,
        }

        entity_rows.append((
            str(u),
            name,
            aliases,
            etype,
            slug,
            json.dumps(metadata),
            derivation,
            "published",
            "named_in_docs" in tags,
            ("accused" in tags) or ("perpetrator" in tags),
            "convicted" in tags,
        ))

    edge_rows = []
    dropped = 0
    for e in edges:
        s_legacy = e.get("s") or e.get("source_id")
        t_legacy = e.get("t") or e.get("target_id")
        s = legacy_to_uuid.get(s_legacy)
        t = legacy_to_uuid.get(t_legacy)
        if not s or not t:
            dropped += 1
            continue
        edge_rows.append((
            str(s),
            str(t),
            e.get("r") or e.get("edge_type") or "associated_with",
            float(e.get("c") or e.get("confidence") or 0.5),
            "co_occurrence_inferred",
            parse_date(e.get("df") or e.get("event_date")),
            json.dumps({
                "weight": e.get("w") or e.get("weight"),
                "last_seen_date": e.get("dl") or e.get("date_last"),
            }),
        ))

    print(f"  built {len(entity_rows)} entity rows, {len(edge_rows)} edge rows "
          f"(dropped {dropped} edges w/ missing endpoints)", file=sys.stderr)

    conn = psycopg2.connect(DSN)
    conn.autocommit = False
    try:
        with conn.cursor() as cur:
            print("TRUNCATE entity, edge, claim, insight CASCADE...", file=sys.stderr)
            cur.execute("TRUNCATE entity, edge, claim, insight RESTART IDENTITY CASCADE;")

            print(f"inserting {len(entity_rows)} entities (batched)...", file=sys.stderr)
            execute_batch(
                cur,
                """INSERT INTO entity
                   (id, canonical_name, aliases, type, slug, metadata,
                    derivation, status, named_in_docs, accused, convicted)
                   VALUES (%s,%s,%s,%s,%s,%s::jsonb,%s,%s,%s,%s,%s)""",
                entity_rows,
                page_size=2000,
            )

            print(f"inserting {len(edge_rows)} edges (batched)...", file=sys.stderr)
            execute_batch(
                cur,
                """INSERT INTO edge
                   (src, dst, edge_type, confidence, derivation, event_date, metadata)
                   VALUES (%s,%s,%s,%s,%s,%s,%s::jsonb)""",
                edge_rows,
                page_size=2000,
            )

        conn.commit()
    except Exception as e:
        conn.rollback()
        raise
    finally:
        conn.close()

    print("done.", file=sys.stderr)


if __name__ == "__main__":
    main()
