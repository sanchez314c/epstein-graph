# Epstein Archive — Backend API

FastAPI backend serving the Epstein document knowledge graph.

## Quick Start

```bash
# From project root (venv at .venv/)
cd backend
../.venv/bin/pip install -r requirements.txt
../.venv/bin/uvicorn backend.main:app --port 59917
```

Server starts at `http://127.0.0.1:59917`.

## Environment

Config is read from `.env.local` in the project root. Required vars:

- `DATABASE_URL` — Postgres connection string
- `ANTHROPIC_API_KEY` — for AI endpoints (optional, ask/hypothesize return errors without it)
- `QDRANT_URL` — Qdrant vector DB (optional, search/semantic mode returns empty if down)

## Endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/health` | DB + Qdrant health check |
| GET | `/api/stats` | Global corpus statistics |
| GET | `/api/entities` | List entities (type, q, status, limit, offset) |
| GET | `/api/entities/{id}` | Full entity profile with claims + edges |
| GET | `/api/entities/{id}/edges` | Entity edges with depth expansion |
| GET | `/api/entities/{id}/timeline` | Events involving entity |
| GET | `/api/entities/{id}/documents` | Documents mentioning entity |
| GET | `/api/entities/{id}/narrative` | Cached AI narrative |
| GET | `/api/entities/{id}/contradictions` | Contradictions for entity |
| GET | `/api/entities/{id}/gaps` | Knowledge gap insights |
| GET | `/api/graph` | Cytoscape graph data (seeds, depth, filters) |
| GET | `/api/timeline` | Timeline events (entities, date range) |
| GET | `/api/map` | Geographic points (bounds, date range) |
| GET | `/api/events/{id}` | Event detail |
| GET | `/api/communities` | List communities |
| GET | `/api/communities/{id}` | Community with member entities |
| GET | `/api/insights` | List insights (type, subject, limit) |
| GET | `/api/insights/{id}` | Insight detail |
| GET | `/api/doc/{id}` | Document metadata |
| GET | `/api/doc/{id}/page/{n}` | Page text + entities |
| GET | `/api/doc/{id}/pdf` | Stream PDF |
| GET | `/api/doc/{id}/download` | Download PDF |
| POST | `/api/search` | Literal or semantic chunk search |
| POST | `/api/ask` | Streaming RAG Q&A (SSE) |
| POST | `/api/hypothesize` | Generate hypotheses about entities |
| POST | `/api/review-request` | Submit takedown/review request |

## Tests

```bash
# From project root
.venv/bin/pytest backend/tests/ -v
```

Tests use a separate `epstein_files_test` database, created automatically on first run.
