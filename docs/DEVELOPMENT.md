# Development Guide

## Prerequisites

- Python 3.12+
- Node.js 20+ (24.x LTS recommended)
- Docker (for Qdrant)
- PostgreSQL 16 with pgvector extension
- GPU with CUDA (optional, speeds up pipeline steps 2, 4-6, 9-11)

## First-Time Setup

```bash
# 1. Clone the repo
git clone <repo-url> && cd epstein-graph

# 2. Copy environment config
cp .env.example .env.local
# Edit .env.local: set POSTGRES_PASSWORD, paths

# 3. Install everything
make setup
# Creates Python venv (app_env/), installs pip deps,
# installs npm deps in web/, downloads spaCy model

# 4. Start Qdrant
make qdrant-up

# 5. Create database and seed initial data
make db-reset
# Drops/creates epstein_files DB, applies schema,
# seeds from graph_resolved/ (1,755 initial entities)

# 6. Start all services
make all
# Launches backend (:59917), frontend (:40926), workers
```

Frontend: http://localhost:40926
Backend API: http://localhost:59917/docs (Swagger UI)

## Project Structure

```
backend/           Python FastAPI application
  routers/         API endpoint handlers
  services/        Business logic (historian, search, LLM client)
  migrations/      Schema + data migration scripts
  workers/         APScheduler background tasks
  tests/           pytest test suite

web/               Next.js 14 frontend
  app/             App Router pages
  components/      React components (13 custom + 10 shadcn/ui)
  lib/             Shared utilities, Zustand store, API client
  e2e/             Playwright end-to-end tests
  __tests__/       Vitest component tests

scripts/           ML pipeline (01-13) + AI batch scripts
  ai/              LLM-powered analysis scripts
  tests/           Pipeline script tests

docs/              Documentation
systemd/           systemd unit files for production
```

## Running Individual Services

```bash
make backend       # FastAPI on :59917 with hot reload
make frontend      # Next.js dev server on :40926
make workers       # APScheduler daemon
make qdrant-up     # Qdrant Docker container on :41146
```

## Running the ML Pipeline

```bash
make pipeline      # Runs scripts 01-13 in background
# Check progress:
tail -f logs/pipeline-*.log
```

Individual scripts:
```bash
app_env/bin/python scripts/04_ner.py       # Run just NER
app_env/bin/python scripts/09_embed_chunks.py  # Run just embeddings
```

## Running AI Batch Scripts

```bash
make ai-all        # Run all AI analysis scripts
# Or individually:
app_env/bin/python scripts/ai/ai_role_inference.py
```

Requires `ZAI_API_KEY` in environment (or .env.local).

## Environment Variables

See `.env.example` for the full list. Key ones:

| Variable | Purpose | Default |
|----------|---------|---------|
| DATABASE_URL | PostgreSQL connection string | postgresql://epstein:changeme@127.0.0.1:5432/epstein_files |
| QDRANT_URL | Qdrant HTTP endpoint | http://127.0.0.1:41146 |
| FRONTEND_PORT | Next.js port | 40926 |
| BACKEND_PORT | FastAPI port | 59917 |
| ZAI_BASE_URL | LLM API endpoint | https://api.z.ai/api/coding/paas/v4 |
| LLM_MODEL | LLM model name | glm-5.1 |
| NEXT_PUBLIC_API_URL | Frontend API base URL | http://127.0.0.1:59917 |

## Code Style

**Python**: ruff with target-version py312, line-length 120. Run `ruff check --fix .`
**TypeScript**: ESLint with next/core-web-vitals config. Run `cd web && npm run lint`
**Formatting**: See `.editorconfig` (Python 4-space, TS 2-space)
