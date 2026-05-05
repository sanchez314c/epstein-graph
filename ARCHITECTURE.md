# Architecture

## System Overview

```
620 GB Source Corpus (RAID)
    |
    v
13-Step ML Pipeline (batch, GPU)
    |
    v
PostgreSQL 16 + Qdrant (storage)
    |
    v
FastAPI Backend (:59917)
    |
    v
Next.js 14 Frontend (:40926)
    |
    v
Cloudflare Tunnel (public access)
```

## Components

### ML Pipeline (`scripts/01-13`)

Sequential batch pipeline that processes raw documents into a knowledge graph:

1. **Unpack** (bash) - Extract archives from raw corpus
2. **OCR** (ocrmypdf + tesseract, GPU) - Extract text from PDFs
3. **Chunk** (langchain text splitter) - Split text into 1000-char overlapping chunks
4. **NER** (spaCy en_core_web_trf, GPU) - Extract named entities
5. **Coref** (fastcoref, GPU) - Resolve coreferences across chunks
6. **Relations** (REBEL transformer, GPU) - Extract subject-predicate-object triples
7. **Entity Resolution** (dedupe + rapidfuzz) - Merge duplicate entities into canonical forms
8. **Graph Build** (asyncpg) - Insert resolved entities and edges into PostgreSQL
9. **Embed** (all-mpnet-base-v2, GPU) - Generate 768-dim vectors, store in Qdrant
10. **NLI Contradictions** (roberta-large-mnli, GPU) - Flag conflicting claims
11. **Link Prediction** (PyG GraphSAGE, GPU) - Predict missing edges
12. **Community Detection** (python-louvain) - Find clusters
13. **Centrality** (networkx) - PageRank, betweenness, eigenvector scores

### AI Batch Layer (`scripts/ai/`)

Seven LLM-powered analysis scripts that run after the pipeline:
- Role inference, narrative generation, contradiction synthesis, gap detection, cluster labeling, financial flow analysis, event summarization

Model: GLM-5.1 via Z.AI coding API. All calls use prompt caching and idempotent `prompt_hash` checks.

### Backend (`backend/`)

FastAPI application with 15 routers:

| Router | Key Endpoints |
|--------|--------------|
| entities | CRUD + profile + neighborhood + narrative + contradictions + gaps |
| graph | Subgraph queries for Cytoscape.js visualization |
| search | Literal (Postgres FTS) + semantic (Qdrant) |
| ask | Historian agent loop via SSE (10-round max, 8 tools) |
| hypothesize | Generate hypotheses from entity selections |
| docs | Document metadata + page text + PDF streaming |
| timeline | Filtered events with date ranges |
| map | Geographic points with event counts |
| communities | Louvain clusters with LLM labels |
| insights | Pre-computed AI analysis |

Services layer:
- `historian.py` - Tool-calling agent loop for investigative Q&A
- `tools.py` - 8 tool implementations (search_semantic, search_text, get_entity, get_edges, traverse_graph, get_document, get_contradictions, get_community)
- `claude_client.py` - LLM client (GLM-5.1 via Z.AI)
- `qdrant_client.py` - Vector search wrapper
- `retriever.py` - Combined retrieval (semantic + literal)

### Frontend (`web/`)

Next.js 14 App Router with 14 pages:
- **Graph** - Cytoscape.js with cola layout, level-of-detail rendering
- **Timeline** - vis-timeline with entity groupings and density heatmap
- **Map** - Leaflet with MarkerCluster
- **Search** - Dual-mode: literal search + Ask (streaming AI answers)
- **Entity profiles** - Tabbed views (person/org/place/event) with citations
- **Document viewer** - PDF.js with highlighted claims
- **Insights** - Pre-computed AI analysis cards
- **Hypothesis** - Interactive entity selection + AI hypothesis generation

State: Zustand store. Data fetching: SWR. Styling: Tailwind + shadcn/ui.

### Storage

**PostgreSQL 16** (port 5432): 10 tables. pgvector extension for entity embeddings. Primary data store.

**Qdrant** (port 41146, Docker): Chunk embeddings collection. 768-dim cosine similarity. Used by semantic search and Historian agent.

## Data Flow

```
User Query --> Frontend (SWR) --> FastAPI Router
    |
    +--> Literal Search --> Postgres FTS
    +--> Semantic Search --> Qdrant --> Top-K chunks
    +--> Ask (Historian) --> LLM Agent Loop:
    |       Round 1: search_semantic("query")
    |       Round 2: get_entity(found_id)
    |       Round 3: get_document(doc_id)
    |       ...
    |       Final: Cited answer via SSE stream
    +--> Graph Query --> Postgres (BFS traversal)
    +--> Hypothesize --> LLM (structured output)
```

## Ports

| Port | Service |
|------|---------|
| 40926 | Next.js frontend |
| 59917 | FastAPI backend |
| 41146 | Qdrant (mapped from container 6333) |
| 5432 | PostgreSQL (system) |

## Deployment

Local dev via `make all`. Production via Cloudflare tunnel to `archive.jasonpaulmichaels.co`. Disaster recovery: static export to GitHub Pages + Cloudflare R2.
