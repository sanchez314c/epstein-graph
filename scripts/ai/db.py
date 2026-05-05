"""Database connection helper and query utilities for AI passes."""

from __future__ import annotations

import os
from typing import Any

import psycopg2

DSN = os.environ.get(
    "DATABASE_URL",
    "postgresql://epstein:epstein_local_dev_only@127.0.0.1:5432/epstein_files",
)

_conn: psycopg2.extensions.connection | None = None


def get_conn() -> psycopg2.extensions.connection:
    """Return a reusable connection (creates on first call)."""
    global _conn
    if _conn is None or _conn.closed:
        _conn = psycopg2.connect(DSN)
        _conn.autocommit = False
    return _conn


def close_conn() -> None:
    """Close the shared connection if open."""
    global _conn
    if _conn and not _conn.closed:
        _conn.close()
    _conn = None


def fetch_entity(cur: psycopg2.extensions.cursor, entity_id: str) -> dict[str, Any] | None:
    """Fetch a single entity by UUID string."""
    cur.execute(
        "SELECT id, canonical_name, aliases, type, slug, metadata, derivation, status "
        "FROM entity WHERE id = %s",
        (entity_id,),
    )
    row = cur.fetchone()
    if not row:
        return None
    cols = ["id", "canonical_name", "aliases", "type", "slug", "metadata", "derivation", "status"]
    return dict(zip(cols, row))


def fetch_entity_edges(
    cur: psycopg2.extensions.cursor,
    entity_id: str,
    *,
    limit: int = 20,
    order_by: str = "event_date DESC NULLS LAST",
) -> list[dict[str, Any]]:
    """Fetch edges involving an entity (as src or dst) with resolved neighbor names."""
    cur.execute(
        f"""
        SELECT
            e.id, e.src, e.dst, e.edge_type, e.confidence,
            e.derivation, e.event_date, e.metadata,
            src_e.canonical_name AS src_name,
            dst_e.canonical_name AS dst_name
        FROM edge e
        JOIN entity src_e ON e.src = src_e.id
        JOIN entity dst_e ON e.dst = dst_e.id
        WHERE e.src = %s OR e.dst = %s
        ORDER BY {order_by}
        LIMIT %s
        """,
        (entity_id, entity_id, limit),
    )
    cols = [
        "id", "src", "dst", "edge_type", "confidence",
        "derivation", "event_date", "metadata", "src_name", "dst_name",
    ]
    return [dict(zip(cols, row)) for row in cur.fetchall()]


def fetch_entity_claims(
    cur: psycopg2.extensions.cursor,
    entity_id: str,
    *,
    limit: int = 100,
) -> list[dict[str, Any]]:
    """Fetch claims where entity is subject or object."""
    cur.execute(
        """
        SELECT id, subject, predicate, object_entity, object_text,
               confidence, event_date, source_quote, edge_id
        FROM claim
        WHERE subject = %s OR object_entity = %s
        ORDER BY event_date ASC NULLS LAST
        LIMIT %s
        """,
        (entity_id, entity_id, limit),
    )
    cols = [
        "id", "subject", "predicate", "object_entity", "object_text",
        "confidence", "event_date", "source_quote", "edge_id",
    ]
    return [dict(zip(cols, row)) for row in cur.fetchall()]


def fetch_persons_with_min_mentions(
    cur: psycopg2.extensions.cursor,
    min_mentions: int = 5,
) -> list[dict[str, Any]]:
    """Fetch person entities with mention_count >= threshold."""
    cur.execute(
        """
        SELECT id, canonical_name, aliases, type, slug, metadata
        FROM entity
        WHERE type = 'person'
          AND (metadata->>'mention_count')::int >= %s
        ORDER BY (metadata->>'mention_count')::int DESC
        """,
        (min_mentions,),
    )
    cols = ["id", "canonical_name", "aliases", "type", "slug", "metadata"]
    return [dict(zip(cols, row)) for row in cur.fetchall()]


def fetch_top_entities_by_mentions(
    cur: psycopg2.extensions.cursor,
    limit: int = 100,
) -> list[dict[str, Any]]:
    """Fetch top N entities by mention count."""
    cur.execute(
        """
        SELECT id, canonical_name, aliases, type, slug, metadata
        FROM entity
        WHERE type = 'person'
        ORDER BY (metadata->>'mention_count')::int DESC
        LIMIT %s
        """,
        (limit,),
    )
    cols = ["id", "canonical_name", "aliases", "type", "slug", "metadata"]
    return [dict(zip(cols, row)) for row in cur.fetchall()]


def fetch_communities(cur: psycopg2.extensions.cursor) -> list[dict[str, Any]]:
    """Fetch all community rows with member details."""
    cur.execute(
        "SELECT id, algorithm, label, description, members, cohesion FROM community"
    )
    cols = ["id", "algorithm", "label", "description", "members", "cohesion"]
    return [dict(zip(cols, row)) for row in cur.fetchall()]


def fetch_contradictions(cur: psycopg2.extensions.cursor) -> list[dict[str, Any]]:
    """Fetch all contradiction rows with claim details."""
    cur.execute(
        """
        SELECT c.id, c.topic, c.claim_a_id, c.claim_b_id, c.nli_score, c.summary,
               ca.predicate AS claim_a_predicate, ca.object_text AS claim_a_text,
               ca.source_quote AS claim_a_quote,
               cb.predicate AS claim_b_predicate, cb.object_text AS claim_b_text,
               cb.source_quote AS claim_b_quote
        FROM contradiction c
        LEFT JOIN claim ca ON c.claim_a_id = ca.id
        LEFT JOIN claim cb ON c.claim_b_id = cb.id
        """
    )
    cols = [
        "id", "topic", "claim_a_id", "claim_b_id", "nli_score", "summary",
        "claim_a_predicate", "claim_a_text", "claim_a_quote",
        "claim_b_predicate", "claim_b_text", "claim_b_quote",
    ]
    return [dict(zip(cols, row)) for row in cur.fetchall()]


def fetch_events(cur: psycopg2.extensions.cursor) -> list[dict[str, Any]]:
    """Fetch all event rows."""
    cur.execute(
        "SELECT id, event_date, event_type, title, description, "
        "location_entity_id, participants, source_claims FROM event"
    )
    cols = [
        "id", "event_date", "event_type", "title", "description",
        "location_entity_id", "participants", "source_claims",
    ]
    return [dict(zip(cols, row)) for row in cur.fetchall()]


def fetch_entity_names(
    cur: psycopg2.extensions.cursor,
    entity_ids: list[str],
) -> dict[str, str]:
    """Fetch canonical_name for a list of entity IDs. Returns {id: name}."""
    if not entity_ids:
        return {}
    cur.execute(
        "SELECT id, canonical_name FROM entity WHERE id = ANY(%s::uuid[])",
        (entity_ids,),
    )
    return {str(row[0]): row[1] for row in cur.fetchall()}


def insert_insight(
    cur: psycopg2.extensions.cursor,
    *,
    insight_type: str,
    subject: str | None,
    content: str,
    model: str,
    prompt_hash: str,
    confidence: float | None,
    evidence_refs: list | None = None,
    scope: dict | None = None,
) -> str:
    """Insert an insight row. Returns the inserted insight ID."""
    import json as _json
    evidence_refs = evidence_refs or []
    scope = scope or {}
    cur.execute(
        """
        INSERT INTO insight
            (insight_type, subject, scope, content, model, prompt_hash,
             confidence, evidence_refs)
        VALUES (%s, %s, %s::jsonb, %s, %s, %s, %s, %s::jsonb)
        RETURNING id
        """,
        (insight_type, subject, _json.dumps(scope), content, model, prompt_hash,
         confidence, _json.dumps(evidence_refs)),
    )
    row = cur.fetchone()
    assert row is not None, "INSERT RETURNING id returned no rows"
    return str(row[0])


def insight_exists(cur: psycopg2.extensions.cursor, prompt_hash: str) -> bool:
    """Check if an insight with this prompt_hash already exists."""
    cur.execute(
        "SELECT 1 FROM insight WHERE prompt_hash = %s LIMIT 1",
        (prompt_hash,),
    )
    return cur.fetchone() is not None
