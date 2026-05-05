# Testing

## Overview

Three test layers: pytest (backend + pipeline), vitest (frontend components), Playwright (E2E).

Minimum coverage: 80% per module.

## Running Tests

```bash
# All tests
make test

# Backend only
app_env/bin/python -m pytest backend/tests -v --cov=backend --cov-fail-under=80

# Pipeline scripts only
app_env/bin/python -m pytest scripts/tests -v

# AI scripts only
app_env/bin/python -m pytest scripts/ai/tests -v

# Frontend unit tests
cd web && npx vitest run

# Frontend with coverage
cd web && npx vitest run --coverage

# E2E tests (requires running backend + frontend)
cd web && npx playwright test e2e/
```

## Test Structure

### Backend Tests (`backend/tests/`)
- `test_health.py` - Health endpoint + DB/Qdrant connectivity
- `test_entity_api.py` - Entity CRUD + profile + search
- `test_graph_query.py` - Edge traversal, depth limits, subgraph queries
- `test_search.py` - Literal + semantic search
- `test_historian.py` - Historian agent loop, tool calling, SSE streaming
- `test_tools.py` - Individual tool implementations
- `test_citation_integrity.py` - Every claim has valid source span

### Pipeline Tests (`scripts/tests/`)
- `test_09_embed.py` - Embedding generation + Qdrant insert
- `test_10_nli.py` - NLI contradiction detection
- `test_11_link_pred.py` - GraphSAGE link prediction
- `test_12_community.py` - Louvain community detection
- `test_13_centrality.py` - Centrality metric computation
- `test_normalize_edge_types_smoke.py` - Edge type mapping

### AI Script Tests (`scripts/ai/tests/`)
- `test_claude_client.py` - LLM client retry logic, error handling
- `test_db.py` - Database helpers
- `test_prompts.py` - Prompt template validation
- `test_role_inference.py` - Role classification output schema
- `test_narrative_generator.py` - Narrative + citation format
- `test_gap_detector.py` - Gap detection logic
- `test_schema_validation.py` - Pydantic model validation

### Frontend Tests (`web/__tests__/`)
- `components/AILabel.test.tsx` - AI label rendering + confidence display
- `components/CitationFootnote.test.tsx` - Citation hover + click behavior
- `components/EntityCard.test.tsx` - Entity card rendering
- `lib/store.test.ts` - Zustand store actions
- `lib/utils.test.ts` - Utility functions

### E2E Tests (`web/e2e/`)
- `graph_click_to_profile.spec.ts` - Click graph node, navigate to profile
- `search_literal_and_ask.spec.ts` - Search flow + Ask mode toggle
- `timeline_filter_flow.spec.ts` - Timeline date range filtering
- `hypothesis_flow.spec.ts` - Entity selection + hypothesis generation
- `citation_footnote_jump.spec.ts` - Citation click jumps to document page

## Test Database

Tests use a separate database: `epstein_files_test` (configured via `test_database_url` in `backend/config.py`).

## Writing Tests

Follow TDD: write failing tests first, then implement. Every new endpoint, service method, or component needs tests before the implementation is considered complete.
