# IMPLEMENT.md — Epstein Archive

**Status**: planning complete, awaiting green light to execute.
**Scope**: full system. No MVP subset. No incremental weeks. Build everything in parallel tracks.

---

## 1. PROJECT OVERVIEW

A public investigative knowledge graph over every public document concerning Jeffrey Epstein, associates, and the network around him. Raw data + AI reasoning + public web interface.

**What it is**: web application (browser-accessed). Local dev = `localhost:3000`. Prod = subdomain on existing Cloudflare tunnel.

**What it does**:
1. Displays 6 synchronized views over one dataset: graph, timeline, map, entity profile, document search, narrative book.
2. Runs AI reasoning continuously on top: role classification, bio generation, contradiction surfacing, gap detection, link prediction, community clustering with LLM labels, hypothesis generation on demand, RAG Q&A.
3. Every claim is cited back to `(doc_id, page, char_start, char_end, sha256)`. Every AI output labeled with confidence + evidence.

**What makes it different from existing archives**: nothing like this exists publicly. OCCRP Aleph handles generic leak search; Bellingcat publishes narratives; there's no unified graph+timeline+map+search+AI-reasoning over Epstein primary sources.

**Users**: journalists, researchers, lawyers, public. Single web URL, no install.

---

## 2. COMPLETE ARCHITECTURE

```
┌───────────────────────────────────────────────────────────────────────────┐
│  SOURCE CORPUS (463 GB on RAID)                                           │
│  raw/{doj,ddosecrets,courtlistener,fbi-vault,house-oversight,misc,...}   │
└─────────────┬─────────────────────────────────────────────────────────────┘
              │
              ▼
┌───────────────────────────────────────────────────────────────────────────┐
│  PIPELINE (background workers — systemd + apscheduler)                    │
│                                                                           │
│  01 unpack → 02 OCR (ocrmypdf+tesseract, GPU) → 03 chunk (langchain)      │
│  → 04 NER (spaCy en_core_web_trf) → 05 coref (fastcoref)                  │
│  → 06 relations (REBEL HF) → 07 entity-resolution (dedupe+rapidfuzz)      │
│  → 08 graph-build → 09 embed (sentence-transformers, GPU)                 │
│  → 10 NLI-contradictions (roberta-large-mnli)                             │
│  → 11 link-prediction (PyTorch Geometric GraphSAGE)                       │
│  → 12 community-detection (python-louvain)                                │
│  → 13 centrality (networkx)                                               │
│                                                                           │
│  AI passes (Claude via claude-proxy:17870, prompt-cached):                │
│  → ai_role_inference → ai_narrative_gen → ai_contradiction_synth          │
│  → ai_gap_detection → ai_cluster_labels → ai_financial_flow               │
└───────┬──────────────────────────────┬─────────────────────┬──────────────┘
        │                              │                     │
        ▼                              ▼                     ▼
┌─────────────────┐          ┌───────────────────┐  ┌──────────────────┐
│  PostgreSQL 16  │          │  Qdrant           │  │  SQLite FTS5     │
│  entities,      │          │  chunk embeds     │  │  literal search  │
│  edges, claims, │          │  (768-d mpnet)    │  │  over chunks     │
│  events,        │          │  port 6333        │  │  /data/search.db │
│  insights,      │          └───────────────────┘  └──────────────────┘
│  narratives     │                    ▲                     ▲
│  :5432          │                    │                     │
└────────┬────────┘                    │                     │
         │                             │                     │
         └─────────────┬───────────────┴─────────────────────┘
                       │
                       ▼
┌───────────────────────────────────────────────────────────────────────────┐
│  BACKEND API — FastAPI, uvicorn, port 18900                               │
│                                                                           │
│  /api/entities/:id    /api/graph         /api/timeline    /api/map        │
│  /api/search          /api/ask           /api/hypothesize                 │
│  /api/insights/*      /api/doc/:id       /api/narrative/:id               │
│  /api/contradictions  /api/gaps          /api/communities                 │
└───────────────────────┬───────────────────────────────────────────────────┘
                        │
                        ▼
┌───────────────────────────────────────────────────────────────────────────┐
│  FRONTEND — Next.js 14 + TypeScript + Tailwind + shadcn/ui + port 3000    │
│                                                                           │
│  app/page.tsx          app/graph/page.tsx      app/timeline/page.tsx      │
│  app/map/page.tsx      app/search/page.tsx     app/insights/page.tsx      │
│  app/person/[slug]     app/org/[slug]          app/place/[slug]           │
│  app/event/[slug]      app/doc/[id]            app/narrative/[id]         │
│  app/hypothesis/page.tsx                                                  │
│                                                                           │
│  Libs: Cytoscape.js (graph), vis-timeline, Leaflet, PDF.js,               │
│        shadcn/ui components, Zustand state, SWR data fetching             │
└───────────────────────┬───────────────────────────────────────────────────┘
                        │
                        ▼
┌───────────────────────────────────────────────────────────────────────────┐
│  PUBLIC DEPLOY                                                            │
│  Cloudflare tunnel ingress in /etc/cloudflared/config.yml:                │
│    archive.jasonpaulmichaels.co → http://localhost:3000                   │
│                                                                           │
│  Disaster-recovery mirror: `next export` static → GitHub Pages / R2       │
└───────────────────────────────────────────────────────────────────────────┘
```

---

## 3. DATA MODEL (PostgreSQL schema)

```sql
-- Core graph
CREATE TABLE entity (
  id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  canonical_name  TEXT NOT NULL,
  aliases     TEXT[],
  type        TEXT NOT NULL CHECK (type IN
              ('person','organization','place','aircraft','shell_company','event','document')),
  slug        TEXT UNIQUE NOT NULL,
  metadata    JSONB,    -- birth, death, nationality, role classifications, etc
  embedding   VECTOR(768),  -- pgvector for entity-level similarity
  derivation  TEXT,     -- 'persons_registry' | 'secondary_extraction' | 'ner_auto' | 'manual'
  status      TEXT DEFAULT 'published' CHECK (status IN
              ('published','under_review','redacted_victim','takedown_requested')),
  created_at  TIMESTAMPTZ DEFAULT NOW(),
  updated_at  TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX entity_type_idx ON entity(type);
CREATE INDEX entity_slug_idx ON entity(slug);
CREATE INDEX entity_embedding_idx ON entity USING ivfflat (embedding vector_cosine_ops);

-- Edges, typed
CREATE TABLE edge (
  id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  src         UUID NOT NULL REFERENCES entity(id),
  dst         UUID NOT NULL REFERENCES entity(id),
  edge_type   TEXT NOT NULL,  -- traveled_with, owned_by, communicated_with, victim_of,
                              -- employed_by, met_at, paid_by, recruited_by, represented_by,
                              -- funded_by, related_to, attended_with
  confidence  FLOAT NOT NULL CHECK (confidence BETWEEN 0 AND 1),
  derivation  TEXT NOT NULL,  -- 'direct_quote' | 'co_occurrence_inferred' | 'gnn_predicted'
  event_date  DATE,           -- when the edge happened (nullable)
  metadata    JSONB
);

CREATE INDEX edge_src_idx ON edge(src);
CREATE INDEX edge_dst_idx ON edge(dst);
CREATE INDEX edge_type_idx ON edge(edge_type);

-- Claims: every atomic fact with citations
CREATE TABLE claim (
  id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  subject     UUID REFERENCES entity(id),
  predicate   TEXT NOT NULL,
  object_entity UUID REFERENCES entity(id),
  object_text   TEXT,           -- for non-entity objects (dates, amounts, quotes)
  confidence  FLOAT,
  event_date  DATE,
  source_doc_id  UUID REFERENCES document(id),
  source_page  INT,
  source_char_start INT,
  source_char_end   INT,
  source_sha256 TEXT,
  source_quote  TEXT,            -- verbatim snippet
  edge_id     UUID REFERENCES edge(id)  -- which edge this claim backs, if any
);

-- Documents in the corpus
CREATE TABLE document (
  id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  title       TEXT,
  path        TEXT NOT NULL,     -- absolute path on disk
  source_category TEXT,           -- doj, ddosecrets, courtlistener, ...
  doc_type    TEXT,               -- deposition, email, flight_log, court_order, ...
  file_sha256 TEXT UNIQUE NOT NULL,
  page_count  INT,
  ocr_status  TEXT DEFAULT 'pending' CHECK (ocr_status IN
              ('pending','running','done','failed','not_needed')),
  entry_date_filed DATE,
  metadata    JSONB,
  created_at  TIMESTAMPTZ DEFAULT NOW()
);

-- Chunks for RAG
CREATE TABLE chunk (
  id          BIGSERIAL PRIMARY KEY,
  document_id UUID REFERENCES document(id),
  page        INT,
  char_start  INT,
  char_end    INT,
  text        TEXT NOT NULL,
  entities    UUID[],     -- entity IDs mentioned
  qdrant_id   BIGINT      -- links to Qdrant point
);

-- Events (temporal anchors)
CREATE TABLE event (
  id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  event_date  DATE NOT NULL,
  event_type  TEXT,       -- flight, meeting, court_filing, deposition, etc
  title       TEXT,
  description TEXT,
  location_entity_id UUID REFERENCES entity(id),
  participants UUID[],    -- entity IDs
  source_claims UUID[]    -- claim IDs backing this event
);

-- AI-generated insights (cacheable)
CREATE TABLE insight (
  id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  insight_type TEXT NOT NULL,  -- narrative, contradiction, gap, hypothesis, role, cluster_label
  subject     UUID REFERENCES entity(id),
  scope       JSONB,            -- input params: selected entities, date range, etc
  content     TEXT NOT NULL,    -- markdown w/ citation footnotes
  model       TEXT NOT NULL,    -- claude-opus-4-7, gpt-5, ...
  prompt_hash TEXT,              -- for dedupe/cache
  confidence  FLOAT,
  evidence_refs JSONB,           -- source claim IDs + quotes
  reviewed_by_human BOOLEAN DEFAULT FALSE,
  generated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX insight_subject_type_idx ON insight(subject, insight_type);
CREATE INDEX insight_prompt_hash_idx ON insight(prompt_hash);

-- Contradictions (special case of insight)
CREATE TABLE contradiction (
  id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  topic       UUID REFERENCES entity(id),
  claim_a_id  UUID REFERENCES claim(id),
  claim_b_id  UUID REFERENCES claim(id),
  nli_score   FLOAT,        -- 0-1 model output
  summary     TEXT          -- LLM-written explanation
);

-- Communities
CREATE TABLE community (
  id          SERIAL PRIMARY KEY,
  algorithm   TEXT,            -- louvain, leiden
  label       TEXT,            -- LLM-generated: "JPM banking nexus", etc
  members     UUID[],
  cohesion    FLOAT            -- modularity contribution
);

-- Takedown / review queue
CREATE TABLE review_request (
  id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  entity_id   UUID REFERENCES entity(id),
  requester_email TEXT,
  reason      TEXT,
  status      TEXT DEFAULT 'pending',
  created_at  TIMESTAMPTZ DEFAULT NOW(),
  resolved_at TIMESTAMPTZ
);
```

Plus pgvector extension for entity embeddings, FTS5 in SQLite for chunk literal search (separate DB for portability).

---

## 4. PIPELINE COMPONENTS (every script, every I/O)

Directory: `scripts/`

| Script | Input | Output | Model / Tool | Runtime |
|---|---|---|---|---|
| `01_unpack_corpus.sh` | `raw/**/*.zip,.7z,.tar.zst` | inflated files alongside | bash + 7z + unzip | bound by IO |
| `02_ocr_pipeline.py` | every PDF in `raw/` | paired `.txt` next to PDF | `ocrmypdf` + `tesseract` + GPU for heavy pages | multi-hour |
| `03_chunk.py` | OCR'd `.txt` | `processed/chunks/*.jsonl` | langchain `RecursiveCharacterTextSplitter` 1000/200 | ~6h |
| `04_ner.py` | chunks | `processed/ner/*.jsonl` (entities per chunk) | `en_core_web_trf` on GPU | ~4h |
| `05_coref.py` | chunks + NER | coref-resolved chunks | `fastcoref` | ~8h |
| `06_relations.py` | resolved chunks | `processed/relations/*.jsonl` SPO triples | REBEL HF transformer | ~6h |
| `07_entity_resolution.py` | all NER output | canonical entity map | `dedupe` + `rapidfuzz` | ~2h |
| `08_graph_build.py` | canonical entities + relations | Postgres inserts | asyncpg | ~1h |
| `09_embed_chunks.py` | chunks | Qdrant collection `chunks` | `all-mpnet-base-v2` on GPU | ~4h |
| `10_nli_contradictions.py` | pairs of claims about same subject | `contradiction` rows | `roberta-large-mnli` | ~6h |
| `11_link_prediction.py` | Postgres graph | predicted edges w/ scores | PyG GraphSAGE | ~2h |
| `12_community_detection.py` | Postgres graph | `community` rows | `python-louvain` | ~30m |
| `13_centrality.py` | Postgres graph | updates `entity.metadata.centrality` | networkx | ~15m |

**AI passes** (`scripts/ai/`, all use Claude via proxy:17870, prompt-cached):

| Script | Purpose |
|---|---|
| `ai_role_inference.py` | Classify every person: enabler/facilitator/victim/associate/investigator/public_figure |
| `ai_narrative_generator.py` | Per-entity bio, markdown with footnote citations |
| `ai_contradiction_synth.py` | Human-readable writeup for each contradiction cluster |
| `ai_gap_detector.py` | Flag temporal/documentary gaps in entity timelines |
| `ai_cluster_labeler.py` | Label each community with meaningful name + description |
| `ai_financial_flow.py` | Extract $ amounts, build flow graph, flag anomalies |
| `ai_event_summarizer.py` | Per-event description from source claims |

**Live AI (triggered from API, not batch)**:

| Endpoint | Flow |
|---|---|
| `POST /api/ask` | Historian agent loop: GLM-5.1 drives retrieval via tool calls (semantic, fulltext, graph, doc, entity), max 10 rounds, streams reasoning + final cited answer. See §7.3. |
| `POST /api/hypothesize` | selected entity IDs → gather edges+events+docs → Claude → ranked hypotheses |

---

## 5. BACKEND API SURFACE (FastAPI)

`backend/main.py` — uvicorn on port 18900. CORS configured for `localhost:3000` + `archive.jasonpaulmichaels.co`.

```
GET  /api/health
GET  /api/stats                        -> global counts
GET  /api/entities?type=&q=&limit=
GET  /api/entities/:id                 -> full profile + claims
GET  /api/entities/:id/edges?depth=N   -> neighborhood
GET  /api/entities/:id/timeline        -> events
GET  /api/entities/:id/documents       -> docs mentioning entity
GET  /api/entities/:id/narrative       -> cached or regenerate
GET  /api/entities/:id/contradictions
GET  /api/entities/:id/gaps

GET  /api/graph?seeds=[...]&depth=2&filters=
GET  /api/timeline?entities=[...]&from=&to=
GET  /api/map?bounds=&from=&to=
GET  /api/events/:id
GET  /api/communities
GET  /api/communities/:id
GET  /api/insights?type=&limit=
GET  /api/insights/:id
GET  /api/doc/:id                      -> metadata
GET  /api/doc/:id/page/:n              -> page text + entities on page
GET  /api/doc/:id/pdf                  -> raw PDF stream
GET  /api/doc/:id/download             -> force download

POST /api/search                       { q, mode: 'literal'|'semantic', filters }
POST /api/ask                          { question }                -> streaming SSE
POST /api/hypothesize                  { entity_ids: [...] }       -> ranked hypotheses
POST /api/review-request               { entity_id, email, reason }  -> takedown queue
```

All endpoints return JSON. `/api/ask` streams via Server-Sent Events for live token-by-token response.

Auth: none for public endpoints. Admin endpoints (`/api/admin/*`) behind HTTP basic or Cloudflare Access. Admin is: mark claims reviewed, approve/deny takedowns, trigger reprocessing.

Rate limit: `slowapi` — 60 req/min per IP on live AI endpoints, unlimited on static reads.

---

## 6. FRONTEND SPEC (every page, every component)

`web/` — Next.js 14 App Router, TypeScript, Tailwind, shadcn/ui, Zustand store, SWR for data.

### Routes

| Path | Purpose | Key components |
|---|---|---|
| `/` | Landing | `SearchBar`, `StatsBadge`, `FeaturedEntities`, `NavButtons` |
| `/graph` | Full-screen graph | `GraphCanvas`, `FilterPanel`, `EntitySlideOver`, `HypothesizeButton` |
| `/timeline` | Scrollable timeline | `TimelineView`, `FilterPanel`, `EventPopup` |
| `/map` | Geographic | `MapCanvas`, `LocationPin`, `EventCluster`, `DateSlider` |
| `/search` | Docs + semantic | `SearchBar` (with Ask toggle), `ResultList`, `DocPreview` |
| `/insights` | AI pre-computed | `InsightTabs`, `ContradictionCard`, `GapCard`, `LinkPredictionCard`, `CommunityCard` |
| `/person/[slug]` | Profile | `EntityHeader`, `ProfileTabs` (Overview/Connections/Timeline/Docs), `NarrativeView`, `CitationFootnotes` |
| `/org/[slug]` | Same shape, org flavor | same |
| `/place/[slug]` | Place flavor | `PlaceMap`, `EventsThere` |
| `/event/[slug]` | Event detail | `EventHeader`, `ParticipantList`, `SourceTriangulation` |
| `/doc/[id]` | PDF viewer | `PDFViewer` (PDF.js), `HighlightedClaims`, `EntityChips` |
| `/narrative/[id]` | Book chapters | `ChapterList`, `LongformReader`, `InlineFootnotes` |
| `/hypothesis` | Build + query | `EntityPicker`, `HypothesisResults` |

### Key components

- `GraphCanvas.tsx` — Cytoscape.js wrapper. Web Worker for layout computation. 10k-node handling via cola layout + level-of-detail rendering.
- `TimelineView.tsx` — vis-timeline with custom groupings per entity, density heatmap, zoom from century→hour.
- `MapCanvas.tsx` — Leaflet + MarkerCluster plugin. GeoJSON from `/api/map`.
- `SearchBar.tsx` — toggle `[Literal]` / `[Ask]`. Ask mode shows streaming response.
- `EntitySlideOver.tsx` — right-side panel, tabs, collapsible sections.
- `CitationFootnote.tsx` — superscript, hover shows quote + click jumps to `/doc/:id#page-:n-char-:start`.
- `AILabel.tsx` — mandatory badge on all AI-generated content: `AI-GENERATED`, `HYPOTHESIS`, confidence %, "See evidence".

### State (Zustand store)

```ts
interface ArchiveStore {
  selectedEntities: string[]
  filters: { types: string[], dateRange: [Date, Date], edgeTypes: string[], confidence: number }
  viewMode: 'graph' | 'timeline' | 'map' | 'search'
  hypothesisDraft: { entities: string[], result: Hypothesis[] | null }
  // actions...
}
```

### Styling

shadcn/ui components + Tailwind. Dark-first theme (serious/forensic feel). Typography: Inter for UI, Lora or source-serif for longform reading. Neutral grays, accent teal for links, red reserved for AI-flagged warnings.

---

## 7. AI LAYER SPEC (what each pass actually does)

All LLM calls via `claude-proxy:17870` with model `claude-opus-4-7`, system prompts cached, user prompts per-request.

### Role inference (batch)
For every `entity.type='person'`: feed top-10 claims about them + their edge types + derivation counts to Claude, receive one of `{enabler, facilitator, victim, associate, investigator, public_figure, shell_owner, attorney, staff, unknown}` + rationale + confidence. Store as `insight(insight_type='role')`.

### Narrative generator (batch)
For every entity with ≥5 claims: pull all claims sorted by date, chunk into context (~30 claims per call), have Claude write chronological markdown narrative. Every sentence must have `[^N]` footnote tying to claim ID. Store as `insight(insight_type='narrative')`. Regenerable on demand.

### Contradiction synthesizer
After `10_nli_contradictions.py` surfaces pairs with high nli_score: cluster by topic, feed each cluster to Claude, have it write human-readable "Source A at [cite] says X. Source B at [cite] says Y. Timeline suggests [analysis]." Store as `contradiction` row.

### Gap detector
For every major person: extract their active timeline (earliest→latest claim). Identify stretches >6 months with no claims. Claude writes "Known active 1992-2001, gap 2001-2005 — [known public fact: JPM employment], see [source]". Store as `insight(insight_type='gap')`.

### Cluster labeler
After `12_community_detection.py`: for each community, feed top-20 members + their most-common edge types to Claude, receive label + 1-paragraph description. Store as `community.label`.

### Financial flow analyzer
Pre-filter claims with `$` or currency words. Claude extracts: `{from_entity, to_entity, amount, date, source}`. Build Sankey data. Flag patterns: round-trip, pass-through, sudden large transfers. Store as `insight(insight_type='financial_flow')`.

### Hypothesis engine (live, on demand)
User selects N entities, hits "Hypothesize". Backend:
1. Fetch all edges in subgraph
2. Fetch top-50 chunks containing any pair of selected entities (via Qdrant similarity + Postgres join)
3. Prompt Claude: "Given these observations + evidence, generate up to 5 hypotheses explaining relationships. For each: label, plausibility score (weak/medium/strong), specific evidence cites, counter-evidence if any, falsifiable tests."
4. Stream response via SSE to frontend.

Response format enforced via Claude tool use:
```json
{"hypotheses": [{"label":"","plausibility":"","evidence":[{"claim_id":"","quote":""}], "counter_evidence":[], "falsifiable_test":""}]}
```

### 7.3 Historian Agent (live Q&A) — replaces classical RAG

Pattern borrowed from `convo-lens/lib/historian.js` (tool-calling agent loop) and adapted to the Epstein graph+corpus.

**Why agent > static RAG here:**
- Investigative questions are multi-hop: "who introduced X to Y, when, and is there documentary evidence?" — no single top-K chunk set answers.
- 1.55M chunks makes top-20 retrieval fragile. The LLM needs to filter, narrow, and pull full docs on demand.
- The graph (entities, edges, communities, contradictions) carries structured signal that a chunk-only RAG ignores. Tool calls surface it.
- Users need to verify reasoning. Exposing the tool trace in the UI is inherently more trustworthy than a black-box answer + citations.

**Loop (backend/services/historian.py):**

```
user question
  │
  ├─► system prompt (cached):
  │     "You are an investigative research assistant on the Epstein files.
  │      Use tools to gather evidence. NEVER state a fact without calling
  │      get_document or citing an edge/claim id. Iterate: start broad
  │      (search_semantic or search_text), narrow to entities, pull docs
  │      for quotes. If evidence conflicts, call get_contradictions. Stop
  │      when you have enough to answer or hit round 10."
  │
  ├─► round 1..10:
  │     GLM-5.1 call with tools exposed
  │     if tool_calls → execute, append results, next round
  │     if final message → break
  │
  └─► stream: (SSE)
        event: round     data: {"n": 1, "tool": "search_semantic", "args": {...}}
        event: result    data: {"n": 1, "summary": "got 12 hits, top entity: Epstein"}
        event: round     data: {"n": 2, "tool": "get_entity", "args": {"id": "..."}}
        ...
        event: answer    data: {"text": "...", "citations": [...]}
        event: done      data: {"rounds": 4, "tokens_in": 12400, "tokens_out": 1800}
```

Frontend renders rounds as a collapsed reasoning trail + the final cited answer (clickable citation chips → doc viewer).

**Model:** `glm-5.1` via Z.AI coding endpoint (already wired in `backend/services/claude_client.py`). Tool calling uses OpenAI-compatible `tools` + `tool_choice="auto"`. Max `max_tokens=4096` per round (reasoning model).

**Round cap:** 10. Past that, force a final answer with "You've hit the round limit, answer with what you have."

**Tool schemas (OpenAI JSON schema format):**

```python
TOOLS = [
  {
    "type": "function",
    "function": {
      "name": "search_semantic",
      "description": "Vector search over 1.55M document chunks. Use for open-ended 'who/what/where' questions before you know which entity to focus on. Returns chunks with doc_id, page, and entity mentions.",
      "parameters": {
        "type": "object",
        "properties": {
          "query": {"type": "string"},
          "top_k": {"type": "integer", "default": 15, "maximum": 40},
          "entity_filter": {"type": "string", "description": "Optional: restrict to chunks mentioning this entity UUID."}
        },
        "required": ["query"]
      }
    }
  },
  {
    "type": "function",
    "function": {
      "name": "search_text",
      "description": "Postgres full-text + pg_trgm fuzzy search over entity names and aliases. Use to resolve a name ('Jeffrey Epstein', 'JPM', 'Little Saint James') to an entity UUID before graph queries.",
      "parameters": {
        "type": "object",
        "properties": {
          "query": {"type": "string"},
          "entity_type": {"type": "string", "enum": ["person","organization","place","shell_company","aircraft","event","document"]},
          "limit": {"type": "integer", "default": 10}
        },
        "required": ["query"]
      }
    }
  },
  {
    "type": "function",
    "function": {
      "name": "get_entity",
      "description": "Fetch full entity profile: canonical_name, aliases, type, tags, mention_count, centrality scores, top 20 neighbors by edge weight.",
      "parameters": {
        "type": "object",
        "properties": {"entity_id": {"type": "string", "format": "uuid"}},
        "required": ["entity_id"]
      }
    }
  },
  {
    "type": "function",
    "function": {
      "name": "get_edges",
      "description": "List edges for an entity. Filter by direction (out/in/both), edge_type, min_confidence. Returns up to 50 edges sorted by confidence*weight.",
      "parameters": {
        "type": "object",
        "properties": {
          "entity_id": {"type": "string", "format": "uuid"},
          "direction": {"type": "string", "enum": ["out","in","both"], "default": "both"},
          "edge_type": {"type": "string", "description": "Optional canonical type e.g. 'met_with', 'traveled_with', 'owns'."},
          "min_confidence": {"type": "number", "default": 0.5},
          "limit": {"type": "integer", "default": 50}
        },
        "required": ["entity_id"]
      }
    }
  },
  {
    "type": "function",
    "function": {
      "name": "traverse_graph",
      "description": "BFS walk from an entity up to depth N, returning a subgraph (nodes + edges). Use for 'who connects X to Y' style questions. Max depth 3.",
      "parameters": {
        "type": "object",
        "properties": {
          "seed_entity_id": {"type": "string", "format": "uuid"},
          "depth": {"type": "integer", "default": 2, "maximum": 3},
          "edge_types": {"type": "array", "items": {"type": "string"}, "description": "Optional filter to specific canonical types."},
          "target_entity_id": {"type": "string", "format": "uuid", "description": "Optional: if set, returns shortest path instead of full subgraph."}
        },
        "required": ["seed_entity_id"]
      }
    }
  },
  {
    "type": "function",
    "function": {
      "name": "get_document",
      "description": "Fetch document metadata + a specific page/chunk text for quoting. Always call this before quoting a document — never quote from the search_semantic snippet alone (snippets are truncated and may miss context).",
      "parameters": {
        "type": "object",
        "properties": {
          "doc_id": {"type": "string", "format": "uuid"},
          "page": {"type": "integer"},
          "chunk_id": {"type": "string", "format": "uuid"}
        },
        "required": ["doc_id"]
      }
    }
  },
  {
    "type": "function",
    "function": {
      "name": "get_contradictions",
      "description": "Return NLI-flagged contradictions involving an entity (claims that contradict each other per roberta-large-mnli). Essential before asserting a contested fact.",
      "parameters": {
        "type": "object",
        "properties": {"entity_id": {"type": "string", "format": "uuid"}},
        "required": ["entity_id"]
      }
    }
  },
  {
    "type": "function",
    "function": {
      "name": "get_community",
      "description": "Return a community's members + LLM-generated label + cohesion. Useful for 'who's in X's inner circle' questions.",
      "parameters": {
        "type": "object",
        "properties": {
          "community_id": {"type": "integer"},
          "entity_id": {"type": "string", "format": "uuid", "description": "Alternative: look up community by a member entity."}
        }
      }
    }
  }
]
```

**Why these 8 and not more:**
- `search_semantic` + `search_text` cover discovery (unknown target).
- `get_entity` + `get_edges` + `traverse_graph` cover the structured graph.
- `get_document` is the only way to produce a verifiable citation.
- `get_contradictions` + `get_community` surface AI-precomputed insights the LLM couldn't derive from raw chunks in one pass.
- Deliberately omitted: `get_timeline` (events table not populated yet — deferred to Phase 3), `get_insights` (insights are narrative-level, not tool-surfaceable without bloat).

**Implementation notes:**
- `backend/services/historian.py` — new file. `Historian.ask(question, on_event)` coroutine yielding SSE events.
- `backend/services/tools.py` — new file. Each tool is an async function returning a dict; registry maps name → function.
- Tool results truncated to ~2000 chars per call before being fed back (prevents context blowup across 10 rounds). Truncation marker: `...[truncated, call get_document for full text]`.
- Citation extraction: post-final-answer, regex-scan for `[doc_id:page]` markers the LLM emitted, resolve to URLs, attach as `citations` array in the SSE `answer` event.
- Rate limit via `slowapi`: 20 req/min per IP on `/api/ask` (agent loop is expensive — ~10k-50k tokens per question).
- Fallback: if first round's tool call fails (e.g., Qdrant unreachable), return a degraded plain-text answer from entity metadata only, mark `degraded: true`.

**Tradeoffs vs classical RAG:**
- **+** Multi-hop reasoning works. "Who introduced X to Y" does 3 tool calls, not a pray-and-retrieve.
- **+** User sees reasoning trace → trust + debuggability.
- **+** Structured graph data enters the answer (edges, communities) — classical RAG can't see it.
- **−** Slower per question: ~5-15s vs ~2-3s for RAG. Acceptable for an investigative tool.
- **−** More expensive: ~10-50k tokens per question vs ~3-5k. At GLM-5.1 coding API rates, still <$0.05/question.
- **−** Harder to cache. Each question is a unique tool trace. Cache only the system prompt (Z.AI supports prompt caching via OpenAI SDK `cache_control` hint).

**Replaces this deleted step from old RAG design:** cross-encoder reranking (`ms-marco-MiniLM-L-6-v2`). Agent doesn't need it — it iterates instead of ranking once.

---

## 8. INFRASTRUCTURE

### Ports

Scan first per CLAUDE.md, then assign. Tentative:

| Port | Service |
|---|---|
| 3000 | Next.js frontend (dev + prod) |
| 18900 | FastAPI backend |
| 18901 | Embedding service (internal only) |
| 6333 | Qdrant |
| 5432 | Postgres (existing, shared) |
| 11434 | Ollama (if we run local models for sanity checks) |

### Services

All systemd unit files in `/etc/systemd/system/`:

- `epstein-backend.service` — uvicorn backend
- `epstein-frontend.service` — `next start` or nginx serving static export
- `epstein-workers.service` — apscheduler for periodic AI re-passes
- `epstein-qdrant.service` — docker wrapper or native binary
- Postgres uses existing system service

### Docker compose (optional, for portability)

`docker-compose.yml` brings up qdrant + a postgres-for-epstein (separate from system postgres) if we prefer isolation:
```yaml
services:
  qdrant:
    image: qdrant/qdrant:latest
    ports: ["6333:6333"]
    volumes: ["./data/qdrant:/qdrant/storage"]
  postgres:
    image: pgvector/pgvector:pg16
    environment: {POSTGRES_DB: epstein, POSTGRES_PASSWORD: _}
    ports: ["5433:5432"]
    volumes: ["./data/postgres:/var/lib/postgresql/data"]
```

### Cloudflare tunnel deploy

Add to `/etc/cloudflared/config.yml`:
```yaml
  - hostname: archive.jasonpaulmichaels.co
    service: http://localhost:3000
  - hostname: archive-api.jasonpaulmichaels.co
    service: http://localhost:18900
```

Run:
```bash
sudo systemctl restart cloudflared
cloudflared tunnel route dns bed1eca5-b25b-4a90-a345-1e60e8f2d1f4 archive.jasonpaulmichaels.co
cloudflared tunnel route dns bed1eca5-b25b-4a90-a345-1e60e8f2d1f4 archive-api.jasonpaulmichaels.co
```

### Static mirror (disaster recovery)

`npm run build && npm run export` → static output → push to GitHub Pages + Cloudflare R2. If Cloudflare tunnel is forced down, the archive stays alive on static mirrors with full graph/timeline/map (live AI features offline-only).

---

## 9. SECURITY & ETHICS (non-negotiable)

Rules straight from project README, wired into schema + UI:

1. **Every claim cited.** No entity fact without a `claim` row pointing to source + quote.
2. **Three distinct properties**: `named_in_docs` vs `accused` vs `convicted`. Separate DB columns on entity. UI displays differently — grey chip, orange warning, red confirmed.
3. **Preserve redactions.** Never attempt to de-anonymize John Does, victims, minors. `entity.status='redacted_victim'` hides from public views.
4. **Confidence on every edge.** Show in UI. Badge `direct_quote` vs `co_occurrence_inferred` vs `gnn_predicted` vs `ai_hypothesis`.
5. **Human review gate.** Any `insight` with `reviewed_by_human=false` gets `UNREVIEWED AI OUTPUT` banner.
6. **Takedown path.** `/review-request` endpoint + public-facing form. Admin queue. SLA: 48h review.
7. **No LLM fine-tuning on this data.** Document-level + repo disclaimer.
8. **Robots.txt + LLM-block.** Respect `User-agent: GPTBot`, `CCBot`, `anthropic-ai` in `robots.txt` → allow for public search, but serve a noai meta header.
9. **Rate limit AI endpoints.** Costs real money; no free-for-all.

---

## 10. DEPLOYMENT

Three environments, one codebase:

| Env | URL | Data | Use |
|---|---|---|---|
| Local | `localhost:3000` | Full corpus on RAID | Dev + testing |
| Staging | `archive-staging.jasonpaulmichaels.co` | Same data, separate DB | User-facing preview |
| Prod | `archive.jasonpaulmichaels.co` | Same data, canonical DB | Public |

Env switch via `.env.local`, `.env.staging`, `.env.production`. Single `npm run build` target.

Disaster mirror: static export → `jasonpaulmichaels.github.io/epstein-archive` + Cloudflare R2 bucket.

---

## 11. TESTING STRATEGY (TDD per CLAUDE.md)

Every module gets tests first.

### Backend (pytest)
- `tests/test_entity_api.py` — endpoint contracts
- `tests/test_graph_query.py` — edge traversal correctness, depth limits
- `tests/test_rag_pipeline.py` — retrieval relevance against known queries
- `tests/test_citation_integrity.py` — every claim has valid source span
- `tests/test_ai_labels.py` — AI outputs always carry label + confidence

### Pipeline
- `tests/pipeline/test_ner.py` — gold-set entity extraction accuracy
- `tests/pipeline/test_relations.py` — known triples roundtrip
- `tests/pipeline/test_entity_resolution.py` — dedupe test cases
- `tests/pipeline/test_chunking.py` — span offsets preserved

### Frontend (Vitest + React Testing Library)
- `web/__tests__/*` — component render tests, user interaction tests
- Playwright end-to-end tests: `e2e/`
  - `graph_click_to_profile.spec.ts`
  - `search_literal_and_ask.spec.ts`
  - `timeline_filter_flow.spec.ts`
  - `hypothesis_flow.spec.ts`
  - `citation_footnote_jump.spec.ts`

### Coverage gates
80% per CLAUDE.md. `pytest --cov=backend --cov-fail-under=80`, `vitest run --coverage --reporter=html`.

---

## 12. BUILD SEQUENCE (parallel tracks, not weeks)

Three tracks run **simultaneously**, joining at integration points. Nothing blocks anything else.

### Track 1 — Pipeline (OCR + NLP + graph expansion)
Start: kick off `01_unpack_corpus.sh` → `02_ocr_pipeline.py` on the 463 GB corpus. This runs for hours autonomously. No one is blocked on it.

Then `03` → `13` sequentially per dataset, parallelizing across corpus sections where possible.

### Track 2 — Backend (FastAPI + DB)
Runs against **existing 1,755-node graph** from day 1. As Track 1 delivers more data, schema stays stable, rows just multiply.

Build order within track:
1. Postgres schema migration + seed with existing `graph_resolved/nodes.json` + `edges.json`
2. Core entity/graph endpoints
3. Search endpoints (Qdrant + FTS5)
4. AI endpoints (ask, hypothesize) — these work even with 1,755 nodes
5. Insights endpoints

### Track 3 — Frontend (Next.js)
Also runs against existing graph from day 1.
1. Scaffold Next.js + Tailwind + shadcn/ui
2. Landing + Graph view against backend
3. Entity profile pages
4. Timeline + Map (data comes from Track 2)
5. Search + Ask
6. Insights tab
7. Hypothesis flow

### Track 4 — AI passes (batch)
Starts once Track 2 has live endpoints. Runs against whatever graph state is current.
1. Role inference
2. Narrative generator
3. Contradiction synth
4. Gap detection
5. Cluster labeling
6. Financial flow
7. Event summarizer

Re-runs automatically when pipeline delivers new data.

### Integration
When all three tracks converge: end-to-end playwright tests, then Cloudflare tunnel add, then DNS, then live.

**Nothing here depends on calendar time.** Depends on compute (OCR bound) and dev hours (codebase bound). User decides when to ship.

---

## 13. FILE TREE (final)

```
/home/user/RAID/Development/Projects/portfolio/00-WORKBENCH/epstein/epstein-graph/
├── README.md                           # existing
├── IMPLEMENT.md                        # this file
├── changelog.md                        # required per CLAUDE.md
├── raw/                                # existing 463GB corpus
├── processed/
│   ├── ocr/
│   ├── chunks/
│   ├── ner/
│   ├── relations/
│   └── rhowardstone/                   # existing
├── graph_resolved/                     # existing — initial seed
├── scripts/
│   ├── 01_unpack_corpus.sh             # existing
│   ├── 02_ocr_pipeline.py              # existing
│   ├── 03_chunk.py                     # existing
│   ├── 04_ner.py                       # existing
│   ├── 05_coref.py                     # existing
│   ├── 06_relations.py                 # existing
│   ├── 07_entity_resolution.py         # existing
│   ├── 08_graph_build.py               # existing
│   ├── 09_embed_chunks.py              # NEW
│   ├── 10_nli_contradictions.py        # NEW
│   ├── 11_link_prediction.py           # NEW
│   ├── 12_community_detection.py       # NEW
│   ├── 13_centrality.py                # NEW
│   ├── ai/
│   │   ├── _prompts.py                 # shared cached prompts
│   │   ├── ai_role_inference.py
│   │   ├── ai_narrative_generator.py
│   │   ├── ai_contradiction_synth.py
│   │   ├── ai_gap_detector.py
│   │   ├── ai_cluster_labeler.py
│   │   ├── ai_financial_flow.py
│   │   └── ai_event_summarizer.py
│   └── tor/                            # existing godark scaffold
├── backend/
│   ├── main.py                         # FastAPI app
│   ├── config.py
│   ├── db.py                           # asyncpg pool
│   ├── models.py                       # pydantic schemas
│   ├── routers/
│   │   ├── entities.py
│   │   ├── graph.py
│   │   ├── timeline.py
│   │   ├── map.py
│   │   ├── search.py
│   │   ├── ask.py                      # SSE streaming
│   │   ├── hypothesize.py
│   │   ├── docs.py
│   │   ├── insights.py
│   │   └── admin.py
│   ├── services/
│   │   ├── claude_client.py            # uses claude-proxy:17870
│   │   ├── qdrant_client.py
│   │   ├── retriever.py
│   │   └── reranker.py
│   ├── workers/
│   │   └── scheduler.py                # apscheduler
│   ├── migrations/
│   │   └── 001_initial_schema.sql
│   ├── tests/
│   └── requirements.txt
├── web/
│   ├── app/
│   │   ├── page.tsx
│   │   ├── layout.tsx
│   │   ├── graph/page.tsx
│   │   ├── timeline/page.tsx
│   │   ├── map/page.tsx
│   │   ├── search/page.tsx
│   │   ├── insights/page.tsx
│   │   ├── person/[slug]/page.tsx
│   │   ├── org/[slug]/page.tsx
│   │   ├── place/[slug]/page.tsx
│   │   ├── event/[slug]/page.tsx
│   │   ├── doc/[id]/page.tsx
│   │   ├── narrative/[id]/page.tsx
│   │   └── hypothesis/page.tsx
│   ├── components/
│   │   ├── GraphCanvas.tsx
│   │   ├── TimelineView.tsx
│   │   ├── MapCanvas.tsx
│   │   ├── SearchBar.tsx
│   │   ├── EntityCard.tsx
│   │   ├── EntitySlideOver.tsx
│   │   ├── CitationFootnote.tsx
│   │   ├── AILabel.tsx
│   │   ├── PDFViewer.tsx
│   │   ├── FilterPanel.tsx
│   │   └── ui/                         # shadcn primitives
│   ├── lib/
│   │   ├── api.ts
│   │   ├── store.ts                    # Zustand
│   │   └── utils.ts
│   ├── public/
│   ├── __tests__/
│   ├── e2e/
│   ├── next.config.js
│   ├── tailwind.config.js
│   ├── package.json
│   └── tsconfig.json
├── docker-compose.yml
├── .env.example
├── .env.local                          # gitignored
├── Makefile                            # targets: pipeline, backend, frontend, workers, deploy
└── tasks/
    └── todo.md
```

---

## 14. COMMANDS TO LAUNCH THE WHOLE THING

`Makefile` at project root exposes:

```make
make setup              # install deps, create venv, migrate schema, seed from existing graph
make pipeline           # kick off 01→13 + AI passes (background)
make backend            # uvicorn :18900
make frontend           # next dev :3000 (or next build && next start for prod)
make workers            # apscheduler for periodic AI re-runs
make all                # backend + frontend + workers in parallel
make test               # pytest + vitest + playwright
make deploy             # cloudflared reload + systemd restart
make mirror             # next export + push to gh-pages branch
make status             # show running services, last pipeline run, row counts
```

`make all` locally = full system running at `localhost:3000`. `make deploy` = live on `archive.jasonpaulmichaels.co`.

---

## 15. DECISIONS STILL OPEN (flag for User)

1. **Name.** Default placeholder `epstein-archive`. Candidates: The Epstein Archive / Unredacted / Follow the Dots / Daylight / The Ledger. User picks.
2. **Attribution.** Public (Jason Paul Michaels) / pseudonymous / collective entity. Affects copyright line + contact page + legal exposure.
3. **Subdomain.** `archive.jasonpaulmichaels.co` or dedicated root domain?
4. **Hosting model for static mirror.** GitHub Pages / Cloudflare R2 / both?
5. **Review SLA for takedowns.** 48h default, confirm.

All other decisions are made in this plan.

---

## 16. PROTOCOL

Per MC directive: STOP → ANALYZE → VERIFY → CONFIRM → PROCEED.

Plan is ANALYZE. Waiting for CONFIRM. On `proceed`, I execute all tracks in parallel, report integration points as they land.

END OF LINE.

---

# PHASE 2 — POST-PIPELINE WORK

Written 2026-04-21 after pipeline 01-13 full-corpus run completed.
All Phase 1 deliverables landed. This section tracks the 8 outstanding items.

## CURRENT STATE (2026-04-21 morning)

**Data in Postgres (`epstein_files` DB, port 5432, user `epstein`):**

| Table | Rows | Notes |
|---|---|---|
| entity | **731,846** | 347k person, 343k org, 42k place, 12 shell_company, 4 aircraft |
| edge | **222,490** | 219,440 `direct_quote` (REBEL triples) + 2,258 `co_occurrence_inferred` (rhowardstone) + 792 `gnn_predicted` (GraphSAGE) |
| community | **454** | Louvain, ≥3 members, largest 8,937 |
| entity.metadata.centrality | **731,846** | PageRank + sampled-betweenness (k=500) + eigenvector all computed |
| chunk | 0 | **blocker for 09 embed + /api/ask** |
| document | 0 | **blocker for PDF viewer in frontend** |
| claim | 0 | **blocker for 10 NLI + contradiction view** |
| insight | 0 | **blocker for AI narratives, roles, gaps, cluster labels** |
| contradiction | 0 | populated by 10 after claims exist |

**Disk:**
- `raw/`: 620 GB (ingested via torrents)
- `corpus/`: 127 GB (unpacked PDFs)
- `processed/`: 15 GB (chunks 2.5G, ner ~8G, relations ~4G)
- `graph/nodes.json`: 108 MB (731k nodes)
- `graph/edges.json`: 395 KB (2300 rhowardstone edges only)
- `graph_resolved/`: pre-build artifact, supersedes by `graph/`

**Services live:**
- Frontend Next.js dev :40926 (PID 375921)
- Backend FastAPI :59917 (PID 503966)
- Qdrant :41146
- Postgres 16 + pgvector :5432

**Known top-rank artifacts:** PageRank top-10 includes OCR junk ("Eta", "Efta", "Us", "Ny", "001"). Need filter pass (item 6).

---

## ITEM 1 — Chunks + documents ingest

**Why**: Backend `/api/ask` (RAG), `/api/doc/:id/page/:n` (PDF viewer), 09 embeddings all depend on these tables.

**Inputs:**
- `processed/chunks/**/*.chunks.jsonl` — 545,871 files, ~1.55M chunks
- `corpus/**/*.pdf` — 545,871 PDFs with metadata (path, page_count, sha256)
- OCR'd `.txt` siblings of PDFs with extracted text

**Outputs:**
- `document` rows (one per PDF): id, title (derived from filename), path, source_category, file_sha256, page_count, ocr_status='done'
- `chunk` rows (~1.55M): document_id, page, char_start, char_end, text, entities[] (uuid[])

**Script:** `backend/migrations/005_ingest_chunks_documents.py`

**Design:**
1. Walk `corpus/**/*.pdf`:
   - sha256 the file, insert `document` row
   - cache mapping `sha256 -> document_id`
2. Walk `processed/chunks/**/*.chunks.jsonl`:
   - each chunk has `doc_sha256` field
   - look up `document_id` from cache
   - insert `chunk` row
   - optional: walk `processed/ner/<same_path>.ner.jsonl`, extract entity UUIDs from name map (reuse `canonical()` + `name_to_uuid` pattern from 004), attach to chunk.entities[]
3. COPY FROM path for bulk insert (psycopg2 `copy_from`) — faster than execute_batch for 1.55M rows.

**Runtime estimate:** ~30-60 min depending on I/O. Largely disk bound (scanning 40 GB of jsonl). Memory bounded (~2 GB for name_to_uuid map).

**Gotchas:**
- 545k PDFs → 545k sha256 computations. Parallelize across CPU cores via multiprocessing.Pool.
- Skip PDFs with no OCR text (failed ocrmypdf).
- Handle filename collisions by including path hash in document.slug.
- chunk.entities[] is uuid[] — cast via `%s::uuid[]` in INSERT.

**Verify:**
```sql
SELECT COUNT(*) FROM document;   -- expect ~545,000
SELECT COUNT(*) FROM chunk;      -- expect ~1,548,000
SELECT COUNT(*) FROM chunk WHERE cardinality(entities) > 0;  -- most should have entities
```

---

## ITEM 2 — Claims ingest (triples → citation-backed claims)

**Why**: Every edge needs a source citation. Currently edges have only `metadata.first_source` (one example); the `claim` table is where full provenance lives. NLI contradiction detection (10) pairs claims about the same subject.

**Inputs:**
- `processed/relations/**/*.rel.jsonl` — 1.14M REBEL triples with source spans
- `document` table from item 1 (for source_doc_id)
- `entity` canonical name map

**Outputs:**
- `claim` rows: one per resolved triple, with (subject, predicate, object_entity/object_text, source_doc_id, source_page, source_char_start, source_char_end, source_quote, edge_id)

**Script:** `backend/migrations/006_ingest_claims.py`

**Design:**
Same file walk as item 1 but:
- For each triple, look up head+tail in name_to_uuid.
- Build `source_quote` from chunk_text + char span.
- Link `edge_id` by looking up (src, dst, edge_type) against existing edge table.
- Insert claim row.

**Runtime:** ~30-45 min (similar to item 1).

**Gotchas:**
- Many triples will have one-side unresolved (50% in earlier ingest). Store as claim with `object_entity=NULL, object_text=<raw>` rather than dropping.
- Predicate normalization: defer to item 8.

**Verify:**
```sql
SELECT COUNT(*) FROM claim;                          -- expect ~900,000
SELECT COUNT(*) FROM claim WHERE object_entity IS NOT NULL;  -- ~500k
SELECT COUNT(*) FROM claim WHERE source_doc_id IS NOT NULL;  -- all
```

---

## ITEM 3 — Re-run script 09 embeddings

**Why**: `/api/ask` (RAG) and semantic search depend on Qdrant having chunk vectors.

**Depends on:** item 1.

**Command:**
```bash
cd /home/user/RAID/Development/Projects/portfolio/00-WORKBENCH/epstein/epstein-graph
app_env/bin/python scripts/09_embed_chunks.py
```

**Runtime:** ~2-4h on RTX 3090 for 1.55M chunks at batch 64 with `all-mpnet-base-v2`. GPU-saturated (768-dim model is compute-heavy).

**Output:**
- Qdrant collection `chunks`, 1.55M points, 768-dim, cosine metric
- `chunk.qdrant_id` populated in Postgres

**Verify:**
```bash
curl -s http://127.0.0.1:41146/collections/chunks | python3 -c "import json,sys; d=json.load(sys.stdin); print(d)"
```

**Gotcha:** if CUDA runs out of VRAM (17.5 GB used by other tasks), reduce batch size to 32.

---

## ITEM 4 — Re-run script 10 NLI contradictions

**Depends on:** item 2.

**Command:**
```bash
app_env/bin/python scripts/10_nli_contradictions.py
```

**Runtime:** depends heavily on claim count squared (pair candidates). With 900k claims, even filtering by same (subject, predicate) yields thousands to hundreds of thousands of pair candidates. Estimated 1-3h on GPU.

**Output:**
- `contradiction` rows where nli_score > 0.7
- Each row links claim_a_id + claim_b_id + nli_score

---

## ITEM 5 — AI batch passes on full graph (GLM-5.1)

**Passes** (from `scripts/ai/run_all.py`, all routed through `ZAI_BASE_URL` / `LLM_MODEL=glm-5.1`):

1. **Role inference** — classify top 1000 entities by mention_count
2. **Narrative generator** — bio per top 200 entities (chronological, cited)
3. **Gap detector** — temporal gaps for top 100 entities
4. **Cluster labeler** — label each of 454 Louvain communities
5. **Financial flow** — extract transactions from claims containing $ amounts
6. **Event summarizer** — after events are populated (deferred: events table still empty)
7. **Contradiction synthesizer** — after item 4 populates contradiction table

**Command:**
```bash
app_env/bin/python scripts/ai/run_all.py
```

**Runtime:** API-bound. ~10-50k GLM calls total, each ~5-10s including reasoning tokens. Wall-clock: 5-20h.

**Gotchas:**
- GLM-5.1 on Z.AI coding API needs `max_tokens >= 500` or it wastes the budget on reasoning_content and returns empty message.content. Confirm in `_prompts.py`.
- Z.AI rate limits: retry logic in `claude_client.py` already handles 429/500/502/503/504 with exponential backoff.
- Cost: Z.AI coding plan is flat-rate per User's account, no per-call billing.
- Idempotency: every insight has `prompt_hash` check, so re-runs skip done work.

**Output:**
- `insight` rows: narrative, role, gap, financial_flow, cluster_label
- `community.label`, `community.description` updated for the 454 communities

**Verify:**
```sql
SELECT insight_type, COUNT(*) FROM insight GROUP BY insight_type;
SELECT label, cardinality(members) FROM community WHERE label IS NOT NULL ORDER BY cardinality(members) DESC LIMIT 20;
```

---

## ITEM 6 — OCR artifact cleanup (entity filter pass)

**Why**: PageRank top-10 currently: `Jeffrey Epstein, Eta, Efta, New York, United States, New York Ny, Us, 001, Ny, Florida`. "Eta", "Efta", "Us", "Ny", "001" are OCR junk or abbreviations that NER picked up as entities.

**Approach:** one-pass SQL cleanup using heuristics, followed by optional LLM spot-check on ambiguous cases.

**Rules:**
1. Drop entities with `canonical_name` that is:
   - ≤2 characters (`Eta`, `Us`, `Ny` etc.)
   - Pure numeric (`001`, `1234`)
   - Matches blacklist: `{EFTA, FOIA, et al., etc., pp., i.e., e.g., inc., llc., re:, cc:}`
2. Merge case-variant duplicates that slipped past entity resolution:
   - `Black` + `black` → Leon Black (highest mc wins canonical form)
   - Apply via alias-cluster groupby + UPDATE
3. Flag entities where `type='person'` but canonical_name is all-caps + no spaces (likely header/section label from OCR): set `status='under_review'` rather than delete.

**Script:** `backend/migrations/007_cleanup_ocr_artifacts.py`

**Runtime:** < 1 min (pure SQL on 731k rows, indexed).

**Impact:** entity count drops maybe 5-15% to ~620k-700k real entities. Edge consolidation follows.

**Verify:**
```sql
-- PageRank top 10 should now be real people/places
SELECT canonical_name, type, (metadata->'centrality'->>'pagerank')::float
FROM entity
ORDER BY (metadata->'centrality'->>'pagerank')::float DESC NULLS LAST
LIMIT 10;
-- Expect: Epstein, Maxwell, Clinton, Trump, Wexner, Staley, etc.
```

**Gotcha:** re-run 13 centrality after cleanup (indices shift). Quick re-run (~15 min).

---

## ITEM 7 — Frontend integration test

**Why**: 731k-node graph into Cytoscape.js will crash browser without LOD. Need to verify real-data rendering.

**Steps:**
1. Open `http://127.0.0.1:40926` in browser (Brave/Chrome).
2. Test each view:
   - **Landing**: stats tile should read 731,846 entities, ~222k edges.
   - **Graph**: must NOT load all 731k into Cytoscape. Limit to top-N by centrality or expand-on-click from seed (e.g. Epstein node). Default seed: Jeffrey Epstein + depth=1 = ~200 nodes.
   - **Entity profile**: click Epstein → `/person/jeffrey-epstein` → profile loads, tabs render, connections list populated.
   - **Timeline**: filter by Epstein, expect sparse (no events in DB yet).
   - **Map**: pins at Palm Beach, Little Saint James, Zorro Ranch, NYC (requires place entities to have lat/lon → currently don't).
   - **Search literal**: "epstein" → returns chunk snippets (requires item 1 + chunks populated).
   - **Search Ask**: "Summarize Epstein's relationship with Maxwell" — streaming LLM answer (requires items 1+3+item 5 narratives).

**Issues to fix:**
- Graph page must use backend `/api/graph?root=<epstein_uuid>&depth=1` with a limit param, not fetch all nodes.
- Map page needs geocoding pass to give place entities `metadata.lat`, `metadata.lon`.
- PDF viewer needs `corpus/**/*.pdf` served via `/api/doc/:id/pdf` stream.

**Runtime:** ~1h manual browser test + fixes as found.

---

## ITEM 8 — Edge type normalization

**Why**: REBEL outputs free-text predicates. 219k edges currently span probably hundreds of distinct `edge_type` values (`"owned by"`, `"associated with"`, `"friend of"`, `"spoke with"`, etc.). Frontend filter/legend wants a small canonical set.

**Target canonical set** (20-30 types):
- `traveled_with, met_at, communicated_with, associated_with, employed_by, owned_by, founded, located_in, family_member_of, representing, paid_by, paid_to, victim_of, recruited_by, investigated, convicted_of, sued_by, testified_about, introduced, purchased, married_to, parent_of, sibling_of, partner_of, mentored, advised, board_member_of, donated_to, educated_at, charged_with`

**Approach:**
1. Count distinct edge_types: `SELECT edge_type, COUNT(*) FROM edge GROUP BY edge_type ORDER BY COUNT(*) DESC;`
2. For top-200 most frequent raw predicates, use GLM-5.1 to map each to a canonical type (or `"other"` for junk):
   - Prompt: "Given raw predicate: 'X', pick best canonical match from list [...] or 'other'."
   - Cache in `scripts/edge_type_mapping.json` for reproducibility.
3. SQL UPDATE: `UPDATE edge SET edge_type = (SELECT canonical FROM mapping WHERE raw = edge.edge_type)`.
4. Drop rare/junk edges where canonical = 'other' and confidence < 0.6.

**Script:** `scripts/normalize_edge_types.py`

**Runtime:** ~10-30 min (200 GLM calls + 1 big SQL update).

**Impact:** edge count may drop ~10-20%. Frontend filter panel becomes tractable (20 types vs 200+).

---

## EXECUTION ORDER & DEPENDENCIES

```
6 (OCR cleanup)         [fast, independent]
  └─ re-run 13 centrality after  (metadata shifts)

1 (chunks + docs ingest)  ──►  3 (09 embed → qdrant)   ──►  Historian tools ready
                          ├──► 2 (claims ingest)       ──►  4 (10 NLI)  ──► get_contradictions ready
                          └──► 7 (frontend test: PDF viewer, doc search)

5 (AI batch)              can start after 6 (on clean entity set)
                          narratives need claims+chunks for best citation; run a first
                          pass on entity+edge only, enrich later

8 (edge type normalize)   after 2 (claims populated so we know raw predicates + volumes)
```

**Recommended sequence for one-shot launch:**

```bash
# Stage A (parallel, ~2h)
1. OCR cleanup (fast) → re-run 13 centrality
2. Kick chunks/docs ingest in background → qdrant embed chained after

# Stage B (chained, ~4-6h)
3. Claims ingest → edge-type normalize → 10 NLI

# Stage C (LLM-bound, ~10-20h)
4. AI batch: roles → narratives → gaps → cluster labels → contradictions

# Stage D (1h manual)
5. Frontend integration + fixes
```

---

## DELIVERABLES CHECKLIST

When all 8 items complete, User can demo:

- [ ] `http://localhost:40926` loads landing with 700k-entity stats
- [ ] Graph view rendering top 200 entities by centrality with LOD
- [ ] Click Epstein → profile page with AI-generated bio + citations
- [ ] Search "dershowitz" → chunk hits with source doc links
- [ ] Ask mode (Historian agent): "What is Epstein's connection to JPM?" → streamed tool-call trace + cited answer, user can expand reasoning trail
- [ ] Insights tab: 454 labeled communities, contradiction list, gap list
- [ ] Timeline with events (requires future event extraction work)
- [ ] Map with geocoded places (requires geocoding pass — deferred)

Remaining gaps for full demo: geocoding, events extraction. Deferred to a Phase 3.

END OF PHASE 2 PLAN.

---

# PHASE 3 — AUTONOMOUS EXECUTION (2026-04-22)

Master Control driving end-to-end. No menus, no waits. Full grid absorption.

## Execution DAG

```
         [OCR cleanup SQL] (me, 5 min)
                │
                ├──► re-run 13_centrality.py (me, 13 min)
                │
                │   [005 chunks+docs migration] (Agent A writes)
                │         │
                │         └──► run 005 ingest (me, background, 1-2h)
                │                 │
                │                 ├──► run 09_embed_chunks.py (me, GPU, 3-4h)
                │                 │         │
                │                 │         └──► Qdrant populated → historian search_semantic ready
                │                 │
                │   [006 claims migration] (Agent B writes)
                │         │
                │         └──► run 006 ingest (me, ~1h)
                │                 │
                │                 └──► run 10_nli_contradictions.py (me, GPU, 1-3h)
                │                         │
                │                         └──► contradiction table populated
                │
                │   [historian + tools + ask.py] (Agent C writes)
                │         │
                │         └──► restart backend, smoke test /api/ask
                │
                ├──► run scripts/ai/run_all.py (me, LLM-bound, ~10h wall)
                │         │
                │         └──► insights table populated (bios, cluster labels, gaps, contradictions)
                │
                ├──► normalize_edge_types.py (Agent D writes + runs, ~20 min)
                │
                └──► frontend wiring + /reporestyleneo pass (me, manual, ~1h)
```

## Parallel lanes

**Lane 1 (me, now):** OCR cleanup → re-centrality. No dependencies.

**Lane 2 (Agent A, now):** Write `backend/migrations/005_ingest_chunks_documents.py`. No deps, no execution by agent — deliver working code + smoke test + row-count verification query. I run the long ingest.

**Lane 3 (Agent B, now):** Write `backend/migrations/006_ingest_claims.py`. Deps: schema, canonicalization logic from `004_ingest_triples.py`, chunk table existing (we'll run after 005). Delivers code + test.

**Lane 4 (Agent C, now):** Rewrite `backend/routers/ask.py`, write `backend/services/historian.py`, `backend/services/tools.py`. Per IMPLEMENT.md §7.3 spec. Deps: Z.AI client (already in `backend/services/claude_client.py`). Delivers code + test + curl example.

**Lane 5 (later, Agent D):** Write `scripts/normalize_edge_types.py`. Launches after claims are populated (needs raw predicate volumes).

## Concrete commands I'll run (in order, as stages clear)

```bash
cd /home/user/RAID/Development/Projects/portfolio/00-WORKBENCH/epstein/epstein-graph

# --- Stage 1 (now): OCR cleanup ---
app_env/bin/python backend/migrations/007_cleanup_ocr_artifacts.py
app_env/bin/python scripts/13_centrality.py   # re-run after cleanup

# --- Stage 2 (after Agent A delivers): chunks + documents ---
app_env/bin/python backend/migrations/005_ingest_chunks_documents.py 2>&1 | tee /tmp/005_ingest.log &

# --- Stage 3 (after Agent B delivers + Stage 2 done): claims ---
app_env/bin/python backend/migrations/006_ingest_claims.py 2>&1 | tee /tmp/006_ingest.log &

# --- Stage 4 (after chunks populated): Qdrant embed ---
app_env/bin/python scripts/09_embed_chunks.py 2>&1 | tee /tmp/09_embed.log &

# --- Stage 5 (after claims populated): NLI contradictions ---
app_env/bin/python scripts/10_nli_contradictions.py 2>&1 | tee /tmp/10_nli.log &

# --- Stage 6 (after Agent C delivers): historian smoke test ---
sudo systemctl restart epstein-backend.service  # if running as service
# or: kill -HUP <uvicorn_pid>  (uvicorn has --reload so edits reload automatic)
curl -N -X POST http://localhost:59917/api/ask \
  -H 'Content-Type: application/json' \
  -d '{"question":"What is Jeffrey Epstein connection to Ghislaine Maxwell?"}'

# --- Stage 7 (after entity set clean + claims in): AI batch ---
app_env/bin/python scripts/ai/run_all.py 2>&1 | tee /tmp/ai_batch.log &

# --- Stage 8 (after claims in): edge type normalize ---
app_env/bin/python scripts/normalize_edge_types.py

# --- Stage 9 (last): frontend smoke ---
# browser: http://localhost:40926, run through deliverables checklist
```

## Agent dispatch contract (each agent)

Every delegated code-writing agent receives:
- **Goal** + exact deliverable paths
- **Project root**: `/home/user/RAID/Development/Projects/portfolio/00-WORKBENCH/epstein/epstein-graph/`
- **DSN**: `postgresql://epstein:epstein_local_dev_only@127.0.0.1:5432/epstein_files`
- **venv**: `app_env/bin/python`
- **Schema reference**: `backend/migrations/001_initial_schema.sql`
- **Style reference**: existing `003_ingest_full_graph.py` / `004_ingest_triples.py` for migration pattern
- **Return protocol**: DONE / DONE_WITH_CONCERNS / BLOCKED / NEEDS_CONTEXT
- **TDD**: smoke test that runs parser on single sample file + verifies row shape
- **No execution**: agent writes + tests; I execute long-running ingests so failures surface in my shell.

