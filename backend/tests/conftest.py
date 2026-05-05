"""Test fixtures: separate test DB, asyncpg pool, FastAPI test client."""

from __future__ import annotations

import asyncio
import os
import sys

import asyncpg
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

# Ensure backend package is importable
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from backend.config import settings
from backend.db import close_pool, init_pool, get_pool
from backend.main import app


TEST_DB_DSN = settings.test_database_url
TEST_SCHEMA = """
CREATE EXTENSION IF NOT EXISTS pg_trgm;

CREATE TABLE IF NOT EXISTS entity (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    canonical_name TEXT NOT NULL,
    aliases TEXT[] DEFAULT '{}',
    type TEXT NOT NULL CHECK (type IN ('person','organization','place','aircraft','shell_company','event','document')),
    slug TEXT UNIQUE NOT NULL,
    metadata JSONB DEFAULT '{}',
    derivation TEXT NOT NULL DEFAULT 'manual',
    status TEXT NOT NULL DEFAULT 'published' CHECK (status IN ('published','under_review','redacted_victim','takedown_requested')),
    named_in_docs BOOLEAN DEFAULT TRUE,
    accused BOOLEAN DEFAULT FALSE,
    convicted BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS document (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    title TEXT,
    path TEXT NOT NULL,
    source_category TEXT,
    doc_type TEXT,
    file_sha256 TEXT UNIQUE NOT NULL,
    page_count INT,
    ocr_status TEXT DEFAULT 'pending' CHECK (ocr_status IN ('pending','running','done','failed','not_needed')),
    entry_date_filed DATE,
    metadata JSONB DEFAULT '{}',
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS edge (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    src UUID NOT NULL REFERENCES entity(id) ON DELETE CASCADE,
    dst UUID NOT NULL REFERENCES entity(id) ON DELETE CASCADE,
    edge_type TEXT NOT NULL,
    confidence FLOAT NOT NULL DEFAULT 0.5 CHECK (confidence BETWEEN 0 AND 1),
    derivation TEXT NOT NULL DEFAULT 'direct_quote' CHECK (derivation IN ('direct_quote','co_occurrence_inferred','gnn_predicted','ai_hypothesis','manual')),
    event_date DATE,
    metadata JSONB DEFAULT '{}',
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS claim (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    subject UUID REFERENCES entity(id) ON DELETE CASCADE,
    predicate TEXT NOT NULL,
    object_entity UUID REFERENCES entity(id) ON DELETE SET NULL,
    object_text TEXT,
    confidence FLOAT DEFAULT 0.5,
    event_date DATE,
    source_doc_id UUID REFERENCES document(id) ON DELETE CASCADE,
    source_page INT,
    source_char_start INT,
    source_char_end INT,
    source_sha256 TEXT,
    source_quote TEXT,
    edge_id UUID REFERENCES edge(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS chunk (
    id BIGSERIAL PRIMARY KEY,
    document_id UUID REFERENCES document(id) ON DELETE CASCADE,
    page INT,
    char_start INT,
    char_end INT,
    text TEXT NOT NULL,
    entities UUID[] DEFAULT '{}',
    qdrant_id BIGINT
);

CREATE TABLE IF NOT EXISTS event (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    event_date DATE NOT NULL,
    event_type TEXT,
    title TEXT,
    description TEXT,
    location_entity_id UUID REFERENCES entity(id) ON DELETE SET NULL,
    participants UUID[] DEFAULT '{}',
    source_claims UUID[] DEFAULT '{}',
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS insight (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    insight_type TEXT NOT NULL CHECK (insight_type IN ('narrative','contradiction','gap','hypothesis','role','cluster_label','financial_flow','event_summary','bio')),
    subject UUID REFERENCES entity(id) ON DELETE CASCADE,
    scope JSONB DEFAULT '{}',
    content TEXT NOT NULL,
    model TEXT NOT NULL,
    prompt_hash TEXT DEFAULT '',
    confidence FLOAT,
    evidence_refs JSONB DEFAULT '[]',
    reviewed_by_human BOOLEAN DEFAULT FALSE,
    generated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS contradiction (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    topic UUID REFERENCES entity(id) ON DELETE CASCADE,
    claim_a_id UUID REFERENCES claim(id) ON DELETE CASCADE,
    claim_b_id UUID REFERENCES claim(id) ON DELETE CASCADE,
    nli_score FLOAT,
    summary TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS community (
    id SERIAL PRIMARY KEY,
    algorithm TEXT DEFAULT 'louvain',
    label TEXT,
    description TEXT,
    members UUID[] DEFAULT '{}',
    cohesion FLOAT,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS review_request (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    entity_id UUID REFERENCES entity(id) ON DELETE CASCADE,
    requester_email TEXT,
    reason TEXT,
    status TEXT DEFAULT 'pending' CHECK (status IN ('pending','accepted','denied')),
    created_at TIMESTAMPTZ DEFAULT NOW(),
    resolved_at TIMESTAMPTZ
);
"""

FIXTURE_DATA = """
INSERT INTO entity (canonical_name, type, slug, status, named_in_docs, accused, convicted, metadata)
VALUES
    ('Test Person', 'person', 'test-person', 'published', true, false, false, '{"nationality": "US"}'),
    ('Test Org', 'organization', 'test-org', 'published', true, true, false, '{"sector": "finance"}'),
    ('Test Place', 'place', 'test-place', 'published', true, false, false, '{"lat": 40.7, "lng": -74.0}')
ON CONFLICT (slug) DO NOTHING;

INSERT INTO document (title, path, source_category, doc_type, file_sha256, page_count, ocr_status)
VALUES
    ('Test Document', '/tmp/test.pdf', 'doj', 'deposition', 'abc123', 10, 'done')
ON CONFLICT (file_sha256) DO NOTHING;

INSERT INTO edge (src, dst, edge_type, confidence, derivation)
SELECT e1.id, e2.id, 'met_at', 0.9, 'direct_quote'
FROM entity e1, entity e2
WHERE e1.slug = 'test-person' AND e2.slug = 'test-org';

INSERT INTO insight (insight_type, subject, content, model, prompt_hash, confidence)
SELECT 'narrative', e.id, 'Test narrative content about Test Person.', 'claude-opus-4-7', 'hash123', 0.85
FROM entity e WHERE e.slug = 'test-person';

INSERT INTO insight (insight_type, subject, content, model, prompt_hash, confidence)
SELECT 'gap', e.id, 'Gap in timeline 2001-2005.', 'claude-opus-4-7', 'hash456', 0.7
FROM entity e WHERE e.slug = 'test-person';
"""


@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


async def _setup_test_db():
    """Create test database and apply schema + fixtures."""
    admin_dsn = TEST_DB_DSN.rsplit("/", 1)[0] + "/postgres"
    conn = await asyncpg.connect(admin_dsn)
    try:
        exists = await conn.fetchval(
            "SELECT 1 FROM pg_database WHERE datname = $1", "epstein_files_test"
        )
        if not exists:
            await conn.execute("CREATE DATABASE epstein_files_test")
    finally:
        await conn.close()

    conn = await asyncpg.connect(TEST_DB_DSN)
    try:
        for stmt in TEST_SCHEMA.split(";"):
            stmt = stmt.strip()
            if stmt:
                await conn.execute(stmt)
        for stmt in FIXTURE_DATA.split(";"):
            stmt = stmt.strip()
            if stmt:
                try:
                    await conn.execute(stmt)
                except asyncpg.UniqueViolationError:
                    pass
    finally:
        await conn.close()


async def _teardown_test_db():
    """Drop test data (keep DB for speed, truncate tables)."""
    conn = await asyncpg.connect(TEST_DB_DSN)
    try:
        tables = [
            "review_request", "contradiction", "insight", "claim",
            "chunk", "event", "edge", "document", "entity",
        ]
        for t in tables:
            await conn.execute(f"TRUNCATE TABLE {t} CASCADE")
    finally:
        await conn.close()


@pytest_asyncio.fixture(scope="session", autouse=True)
async def setup_db():
    """Session-scoped: create test DB, schema, fixtures."""
    await _setup_test_db()
    yield
    await _teardown_test_db()


@pytest_asyncio.fixture
async def db_pool():
    """Provide an asyncpg pool connected to the test DB."""
    pool = await init_pool(TEST_DB_DSN)
    yield pool
    await close_pool()


@pytest_asyncio.fixture
async def client(db_pool):
    """Provide an async HTTP test client with the test DB pool."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
