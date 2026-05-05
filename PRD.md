# Product Requirements Document: Epstein Graph

## 1. Overview

**Name**: Epstein Graph (epstein-files)
**Version**: 0.1.0
**License**: MIT
**Status**: Active development, Phase 2+ (pipeline complete, data ingestion + AI passes in progress)

Public-interest knowledge graph over every publicly-released Jeffrey Epstein document. Ingests 620GB+ of primary source documents, extracts entities and relationships via NLP/ML pipeline, builds a cited graph with 731k+ entities and 222k+ edges, and exposes it through a web interface with six synchronized views: graph, timeline, map, search, entity profiles, and AI-powered insights.

## 2. Problem Statement

No unified, publicly-accessible, source-cited investigative tool exists over the Epstein document corpus. Existing efforts (OCCRP Aleph, Bellingcat narratives, scattered GitHub mirrors) are either generic leak search tools or static journalism. Researchers, journalists, lawyers, and the public lack a single interface that ties together graph relationships, temporal patterns, geographic data, semantic search, and AI-powered analysis, all grounded in verifiable source citations.

## 3. Target Users

- Investigative journalists working Epstein-adjacent stories
- Legal professionals (attorneys, paralegals) building case timelines
- Academic researchers studying network analysis, trafficking patterns, elite corruption
- Public accountability advocates
- Any end-user curious about the publicly-released documents

No login required. Single web URL, no install.

## 4. Detected Stack

| Layer | Technology | Version |
|-------|-----------|---------|
| **Language (Backend)** | Python | 3.12+ |
| **Language (Frontend)** | TypeScript | 5.7.3 |
| **Backend Framework** | FastAPI | 0.115+ |
| **Frontend Framework** | Next.js (App Router) | 14.2.29 |
| **CSS** | Tailwind CSS | 3.4.17 |
| **Component Library** | shadcn/ui (Radix primitives) | latest |
| **State Management** | Zustand | 4.5.5 |
| **Data Fetching** | SWR | 2.2.5 |
| **Graph Viz** | Cytoscape.js + react-force-graph-3d | 3.30.4 / 1.29.1 |
| **Timeline Viz** | vis-timeline | 7.7.3 |
| **Map** | Leaflet + MarkerCluster | 1.9.4 |
| **PDF Rendering** | pdfjs-dist | 4.9.155 |
| **Database** | PostgreSQL 16 + pgvector | system |
| **Vector DB** | Qdrant | 1.11.0 (Docker) |
| **NLP** | spaCy (en_core_web_trf) + fastcoref + REBEL | 3.7+ |
| **ML** | PyTorch + sentence-transformers + PyG (GraphSAGE) | 2.4+ |
| **NLI** | roberta-large-mnli (HuggingFace) | - |
| **Entity Resolution** | dedupe + rapidfuzz | 2.0+ / 3.9+ |
| **Graph Analysis** | networkx + python-louvain | 3.3+ |
| **Task Scheduling** | APScheduler | 3.10+ |
| **Rate Limiting** | slowapi | 0.1+ |
| **Build** | Makefile (GNU Make) | - |
| **Container** | Docker Compose (Qdrant only) | - |
| **Testing** | pytest + vitest + Playwright | 8.3+ / 2.1.9 / 1.50.1 |
| **Linting** | Ruff (Python) + ESLint (TS) | 0.6+ / 8.57.1 |

## 5. Architecture

```
SOURCE CORPUS (620 GB on RAID)
       |
       v
13-STEP ML PIPELINE (batch, GPU-accelerated)
  01 unpack -> 02 OCR -> 03 chunk -> 04 NER -> 05 coref
  -> 06 relations -> 07 entity resolution -> 08 graph build
  -> 09 embed -> 10 NLI contradictions -> 11 link prediction
  -> 12 community detection -> 13 centrality
       |
       v
7 AI BATCH SCRIPTS (LLM-powered analysis)
  role inference, narrative gen, contradiction synth,
  gap detection, cluster labeling, financial flow, event summary
       |
       v
STORAGE LAYER
  PostgreSQL 16 (entities, edges, claims, docs, chunks, insights, communities)
  Qdrant (1.55M chunk embeddings, 768-dim, cosine)
       |
       v
FASTAPI BACKEND (:59917)
  15 routers, 5 services
  SSE streaming for /api/ask (Historian agent loop)
  slowapi rate limiting
       |
       v
NEXT.JS 14 FRONTEND (:40926)
  14 pages, 23 components
  Cytoscape.js graph, vis-timeline, Leaflet map
  PDF.js document viewer, streaming AI answers
```

## 6. Data Model

### Core Tables (PostgreSQL)

| Table | Purpose | Current Rows |
|-------|---------|-------------|
| entity | People, orgs, places, aircraft, shell companies, events, documents | 731,846 |
| edge | Typed relationships between entities with confidence scores | 222,490 |
| claim | Citation-backed atomic facts (source doc + page + char span) | 0 (pending ingest) |
| document | Corpus documents with SHA256, OCR status | 0 (pending ingest) |
| chunk | Text chunks for RAG (linked to documents) | 0 (pending ingest) |
| event | Temporal anchors (flights, meetings, filings) | 0 (pending extraction) |
| insight | AI-generated analysis (narratives, roles, gaps) | 0 (pending AI passes) |
| contradiction | NLI-flagged conflicting claims | 0 (pending script 10) |
| community | Louvain clusters with LLM labels | 454 |
| review_request | Takedown/review queue | 0 |

### Entity Types
person (347k), organization (343k), place (42k), shell_company (12), aircraft (4)

### Edge Derivation
direct_quote (219k, REBEL triples), co_occurrence_inferred (2.2k, rhowardstone), gnn_predicted (792, GraphSAGE)

## 7. API Surface

### REST Endpoints (FastAPI, 15 routers)

**Read endpoints:**
- `GET /api/health` - service + DB + Qdrant health
- `GET /api/stats` - global counts by table/type
- `GET /api/entities?type=&q=&limit=` - filtered entity list
- `GET /api/entities/:id` - full entity profile with claims + edges
- `GET /api/entities/:id/edges?depth=N` - neighborhood graph
- `GET /api/entities/:id/timeline` - entity events
- `GET /api/entities/:id/documents` - docs mentioning entity
- `GET /api/entities/:id/narrative` - AI-generated bio
- `GET /api/entities/:id/contradictions` - conflicting claims
- `GET /api/entities/:id/gaps` - temporal gaps
- `GET /api/graph?seeds=[...]&depth=2` - subgraph for visualization
- `GET /api/timeline?entities=[...]&from=&to=` - filtered events
- `GET /api/map?bounds=&from=&to=` - geographic points
- `GET /api/events/:id` - event detail
- `GET /api/communities` / `GET /api/communities/:id` - community clusters
- `GET /api/insights?type=&limit=` - AI insights
- `GET /api/doc/:id` - document metadata
- `GET /api/doc/:id/page/:n` - page text + entities
- `GET /api/doc/:id/pdf` - raw PDF stream

**Write endpoints:**
- `POST /api/search` - literal + semantic search over chunks
- `POST /api/ask` - Historian agent loop (SSE streaming, 10-round max)
- `POST /api/hypothesize` - generate hypotheses from entity selection
- `POST /api/review-request` - submit takedown/review request

**Admin:** HTTP basic auth behind `/api/admin/*`

### Rate Limits
60 req/min default, 20 req/min on AI endpoints (/api/ask, /api/hypothesize)

## 8. Frontend Pages

| Route | Purpose | Key Components |
|-------|---------|---------------|
| `/` | Landing with search + stats | SearchBar, StatsBadge, NavBar |
| `/graph` | Force-directed graph visualization | GraphCanvas (Cytoscape.js), FilterPanel, EntitySlideOver |
| `/timeline` | Scrollable timeline view | TimelineView (vis-timeline), FilterPanel |
| `/map` | Geographic visualization | MapCanvas (Leaflet), markers |
| `/search` | Full-text + semantic + Ask mode | SearchBar, StreamingAnswer |
| `/insights` | Pre-computed AI analysis | Contradiction/Gap/Community cards |
| `/hypothesis` | Interactive hypothesis builder | Entity picker, results display |
| `/person/[slug]` | Person entity profile | EntityCard, tabs, CitationFootnote |
| `/org/[slug]` | Organization profile | Same pattern |
| `/place/[slug]` | Place profile with map | Same pattern |
| `/event/[slug]` | Event detail | Participant list, source triangulation |
| `/doc/[id]` | PDF document viewer | PDFViewer (pdfjs-dist), highlighted claims |
| `/narrative/[id]` | Long-form AI narrative | Chapter reader, inline footnotes |

### UI Components (23 total)
13 custom: AILabel, CitationFootnote, EntityCard, EntitySlideOver, FilterPanel, GraphCanvas, MapCanvas, NavBar, PDFViewer, SearchBar, StatsBadge, StreamingAnswer, TimelineView
10 shadcn/ui: badge, button, card, dialog, input, separator, sheet, skeleton, tabs, toast

## 9. ML Pipeline (13 steps)

| Step | Script | Model/Tool | GPU | Output |
|------|--------|-----------|-----|--------|
| 01 | unpack_corpus.sh | bash + 7z + unzip | No | Inflated files |
| 02 | 02_ocr_pipeline.py | ocrmypdf + tesseract | Yes | .txt alongside PDFs |
| 03 | 03_chunk.py | langchain RecursiveCharacterTextSplitter | No | chunks/*.jsonl |
| 04 | 04_ner.py | spaCy en_core_web_trf | Yes | ner/*.jsonl |
| 05 | 05_coref.py | fastcoref | Yes | Coref-resolved chunks |
| 06 | 06_relations.py | REBEL (HuggingFace) | Yes | relations/*.jsonl (SPO triples) |
| 07 | 07_entity_resolution.py | dedupe + rapidfuzz | No | Canonical entity map |
| 08 | 08_graph_build.py | asyncpg | No | PostgreSQL inserts |
| 09 | 09_embed_chunks.py | all-mpnet-base-v2 | Yes | Qdrant collection |
| 10 | 10_nli_contradictions.py | roberta-large-mnli | Yes | contradiction rows |
| 11 | 11_link_prediction.py | PyG GraphSAGE | Yes | Predicted edges |
| 12 | 12_community_detection.py | python-louvain | No | community rows |
| 13 | 13_centrality.py | networkx | No | PageRank + betweenness + eigenvector |

## 10. AI Layer (7 batch scripts + 2 live endpoints)

### Batch Scripts (scripts/ai/)
1. **ai_role_inference.py** - Classify entities: enabler/facilitator/victim/associate/investigator/etc.
2. **ai_narrative_generator.py** - Per-entity chronological bio with citation footnotes
3. **ai_contradiction_synth.py** - Human-readable contradiction summaries from NLI pairs
4. **ai_gap_detector.py** - Flag temporal/documentary gaps in entity timelines
5. **ai_cluster_labeler.py** - Label 454 Louvain communities with meaningful names
6. **ai_financial_flow.py** - Extract $ amounts, build flow graph, flag anomalies
7. **ai_event_summarizer.py** - Per-event description from source claims

### Live AI (backend/services/historian.py)
- **Historian Agent** - Tool-calling agent loop (max 10 rounds) with 8 tools: search_semantic, search_text, get_entity, get_edges, traverse_graph, get_document, get_contradictions, get_community
- Streams reasoning trace via SSE; user sees tool calls + final cited answer
- Model: GLM-5.1 via Z.AI coding endpoint

## 11. Testing

### Test Files: 32 total

**Backend (pytest):** 9 files
- test_health.py, test_entity_api.py, test_graph_query.py, test_search.py, test_historian.py, test_tools.py, test_citation_integrity.py, test_005_smoke.py, test_006_smoke.py

**Pipeline (pytest):** 6 files
- test_09_embed.py, test_10_nli.py, test_11_link_pred.py, test_12_community.py, test_13_centrality.py, test_normalize_edge_types_smoke.py

**AI Scripts (pytest):** 7 files
- test_claude_client.py, test_db.py, test_gap_detector.py, test_narrative_generator.py, test_prompts.py, test_role_inference.py, test_schema_validation.py

**Frontend (vitest):** 5 files
- AILabel.test.tsx, CitationFootnote.test.tsx, EntityCard.test.tsx, store.test.ts, utils.test.ts

**E2E (Playwright):** 5 files
- graph_click_to_profile.spec.ts, search_literal_and_ask.spec.ts, timeline_filter_flow.spec.ts, hypothesis_flow.spec.ts, citation_footnote_jump.spec.ts

## 12. Build & Run

**Prerequisites**: Python 3.12+, Node.js 20+, Docker, PostgreSQL 16 with pgvector

```bash
make setup          # Install all deps
make qdrant-up      # Start Qdrant container
make db-reset       # Create DB + schema + seed
make all            # Start backend + frontend + workers
make pipeline       # Run ML pipeline (background)
make ai-all         # Run AI batch scripts
make test           # pytest + vitest + playwright
make status         # Health check all services
```

**Ports**: Frontend :40926, Backend :59917, Qdrant :41146, PostgreSQL :5432

## 13. Ethical/Legal Framework

1. Every claim cites source (doc_id, page, char_start, char_end, sha256)
2. Three distinct properties: named_in_docs vs accused vs convicted
3. Redactions preserved; no de-anonymization of victims/minors/John Does
4. Confidence scores on every edge; UI distinguishes direct_quote vs inferred
5. Human-in-loop review before high-signal edges published
6. Public takedown request path with 48h review SLA
7. No LLM fine-tuning on this data
8. robots.txt blocks AI crawlers

## 14. Deployment Target

- **Local dev**: localhost (current)
- **Production**: archive.jasonpaulmichaels.co via Cloudflare tunnel
- **Disaster recovery**: Static export to GitHub Pages + Cloudflare R2

## 15. Current Blockers

1. **chunk/document/claim tables empty** - blocks search, RAG, citations, PDF viewer
2. **Qdrant empty** - blocks semantic search and Historian agent
3. **OCR artifacts in entity data** - top PageRank results include junk ("Eta", "Us", "001")
4. **No git repo initialized** - no version control on source code
5. **Edge types unnormalized** - hundreds of raw REBEL predicates, need canonical set

## 16. File Metrics

- **Source files**: 212 (excluding deps, data, logs)
- **Lines of code**: ~19,812 (Python + TypeScript + JS + Shell)
- **Raw corpus**: 620 GB
- **Processed data**: ~15 GB (chunks, NER, relations)
- **Graph data**: 731k nodes, 222k edges
