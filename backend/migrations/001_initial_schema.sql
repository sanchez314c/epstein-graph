-- epstein-files initial schema
-- PG16 + pgvector 0.6+

CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pgcrypto;  -- gen_random_uuid
CREATE EXTENSION IF NOT EXISTS pg_trgm;   -- fuzzy search

-- ============ ENTITIES ============
CREATE TABLE entity (
  id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  canonical_name  TEXT NOT NULL,
  aliases         TEXT[] DEFAULT '{}',
  type            TEXT NOT NULL CHECK (type IN
                  ('person','organization','place','aircraft','shell_company','event','document')),
  slug            TEXT UNIQUE NOT NULL,
  metadata        JSONB NOT NULL DEFAULT '{}'::jsonb,
  embedding       VECTOR(768),
  derivation      TEXT NOT NULL DEFAULT 'manual',
  status          TEXT NOT NULL DEFAULT 'published' CHECK (status IN
                  ('published','under_review','redacted_victim','takedown_requested')),
  named_in_docs   BOOLEAN DEFAULT TRUE,
  accused         BOOLEAN DEFAULT FALSE,
  convicted       BOOLEAN DEFAULT FALSE,
  created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX entity_type_idx ON entity(type);
CREATE INDEX entity_slug_idx ON entity(slug);
CREATE INDEX entity_name_trgm_idx ON entity USING gin (canonical_name gin_trgm_ops);
CREATE INDEX entity_embedding_idx ON entity USING ivfflat (embedding vector_cosine_ops) WITH (lists = 100);

-- ============ EDGES ============
CREATE TABLE edge (
  id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  src             UUID NOT NULL REFERENCES entity(id) ON DELETE CASCADE,
  dst             UUID NOT NULL REFERENCES entity(id) ON DELETE CASCADE,
  edge_type       TEXT NOT NULL,
  confidence      FLOAT NOT NULL DEFAULT 0.5 CHECK (confidence BETWEEN 0 AND 1),
  derivation      TEXT NOT NULL DEFAULT 'direct_quote'
                  CHECK (derivation IN ('direct_quote','co_occurrence_inferred','gnn_predicted','ai_hypothesis','manual')),
  event_date      DATE,
  metadata        JSONB NOT NULL DEFAULT '{}'::jsonb,
  created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX edge_src_idx ON edge(src);
CREATE INDEX edge_dst_idx ON edge(dst);
CREATE INDEX edge_type_idx ON edge(edge_type);
CREATE INDEX edge_date_idx ON edge(event_date);

-- ============ DOCUMENTS ============
CREATE TABLE document (
  id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  title             TEXT,
  path              TEXT NOT NULL,
  source_category   TEXT,
  doc_type          TEXT,
  file_sha256       TEXT UNIQUE NOT NULL,
  page_count        INT,
  ocr_status        TEXT NOT NULL DEFAULT 'pending' CHECK (ocr_status IN
                    ('pending','running','done','failed','not_needed')),
  entry_date_filed  DATE,
  metadata          JSONB NOT NULL DEFAULT '{}'::jsonb,
  created_at        TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX document_source_cat_idx ON document(source_category);
CREATE INDEX document_sha_idx ON document(file_sha256);

-- ============ CLAIMS ============
CREATE TABLE claim (
  id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  subject             UUID REFERENCES entity(id) ON DELETE CASCADE,
  predicate           TEXT NOT NULL,
  object_entity       UUID REFERENCES entity(id) ON DELETE SET NULL,
  object_text         TEXT,
  confidence          FLOAT NOT NULL DEFAULT 0.5,
  event_date          DATE,
  source_doc_id       UUID REFERENCES document(id) ON DELETE CASCADE,
  source_page         INT,
  source_char_start   INT,
  source_char_end     INT,
  source_sha256       TEXT,
  source_quote        TEXT,
  edge_id             UUID REFERENCES edge(id) ON DELETE SET NULL,
  created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX claim_subject_idx ON claim(subject);
CREATE INDEX claim_object_idx ON claim(object_entity);
CREATE INDEX claim_doc_idx ON claim(source_doc_id);
CREATE INDEX claim_date_idx ON claim(event_date);

-- ============ CHUNKS (RAG) ============
CREATE TABLE chunk (
  id            BIGSERIAL PRIMARY KEY,
  document_id   UUID REFERENCES document(id) ON DELETE CASCADE,
  page          INT,
  char_start    INT,
  char_end      INT,
  text          TEXT NOT NULL,
  entities      UUID[] DEFAULT '{}',
  qdrant_id     BIGINT
);
CREATE INDEX chunk_doc_idx ON chunk(document_id);

-- ============ EVENTS ============
CREATE TABLE event (
  id                    UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  event_date            DATE NOT NULL,
  event_type            TEXT,
  title                 TEXT,
  description           TEXT,
  location_entity_id    UUID REFERENCES entity(id) ON DELETE SET NULL,
  participants          UUID[] DEFAULT '{}',
  source_claims         UUID[] DEFAULT '{}',
  created_at            TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX event_date_idx ON event(event_date);
CREATE INDEX event_loc_idx ON event(location_entity_id);

-- ============ INSIGHTS (AI outputs) ============
CREATE TABLE insight (
  id                    UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  insight_type          TEXT NOT NULL CHECK (insight_type IN
                        ('narrative','contradiction','gap','hypothesis','role',
                         'cluster_label','financial_flow','event_summary','bio')),
  subject               UUID REFERENCES entity(id) ON DELETE CASCADE,
  scope                 JSONB NOT NULL DEFAULT '{}'::jsonb,
  content               TEXT NOT NULL,
  model                 TEXT NOT NULL,
  prompt_hash           TEXT NOT NULL,
  confidence            FLOAT,
  evidence_refs         JSONB NOT NULL DEFAULT '[]'::jsonb,
  reviewed_by_human     BOOLEAN NOT NULL DEFAULT FALSE,
  generated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX insight_subject_type_idx ON insight(subject, insight_type);
CREATE INDEX insight_prompt_hash_idx ON insight(prompt_hash);

-- ============ CONTRADICTIONS ============
CREATE TABLE contradiction (
  id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  topic         UUID REFERENCES entity(id) ON DELETE CASCADE,
  claim_a_id    UUID REFERENCES claim(id) ON DELETE CASCADE,
  claim_b_id    UUID REFERENCES claim(id) ON DELETE CASCADE,
  nli_score     FLOAT,
  summary       TEXT,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX contradiction_topic_idx ON contradiction(topic);

-- ============ COMMUNITIES ============
CREATE TABLE community (
  id            SERIAL PRIMARY KEY,
  algorithm     TEXT NOT NULL DEFAULT 'louvain',
  label         TEXT,
  description   TEXT,
  members       UUID[] NOT NULL DEFAULT '{}',
  cohesion      FLOAT,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ============ REVIEW REQUESTS (takedown queue) ============
CREATE TABLE review_request (
  id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  entity_id         UUID REFERENCES entity(id) ON DELETE CASCADE,
  requester_email   TEXT,
  reason            TEXT,
  status            TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','accepted','denied')),
  created_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  resolved_at       TIMESTAMPTZ
);

-- ============ Updated-at trigger ============
CREATE OR REPLACE FUNCTION bump_updated_at() RETURNS TRIGGER AS $$
BEGIN NEW.updated_at := NOW(); RETURN NEW; END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER entity_bump_updated BEFORE UPDATE ON entity
  FOR EACH ROW EXECUTE FUNCTION bump_updated_at();
