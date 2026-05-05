# Changelog

All notable changes to this project will be documented in this file.

## [0.1.0] - 2026-04-25

### Added
- 13-step ML pipeline: unpack, OCR, chunk, NER, coref, relation extraction, entity resolution, graph build, embedding, NLI contradictions, link prediction, community detection, centrality
- FastAPI backend with 15 routers covering entities, graph, timeline, map, search, ask (Historian agent), hypothesize, docs, insights, communities, events, health, stats, admin
- Next.js 14 frontend with 14 pages: landing, graph (Cytoscape.js), timeline (vis-timeline), map (Leaflet), search, insights, hypothesis, entity profiles (person/org/place/event), document viewer (PDF.js), narrative reader
- 23 UI components including shadcn/ui primitives
- Zustand state management + SWR data fetching
- PostgreSQL 16 schema with pgvector: entity, edge, claim, document, chunk, event, insight, contradiction, community, review_request tables
- Qdrant vector DB for 768-dim chunk embeddings
- 7 AI batch scripts: role inference, narrative generation, contradiction synthesis, gap detection, cluster labeling, financial flow analysis, event summarization
- Historian agent: tool-calling LLM loop (max 10 rounds) with 8 tools for investigative Q&A via SSE streaming
- Makefile with targets: setup, pipeline, backend, frontend, workers, all, test, status, clean
- Docker Compose for Qdrant
- systemd unit files for backend, frontend, workers
- Ethical framework: citation requirements, victim protection, redaction preservation, takedown path
- pytest + vitest + Playwright test suites (32 test files)
