# Epstein Graph — development commands
#
# setup        Install all deps (Python app_env/ + Node web/)
# qdrant-up    Start Qdrant via docker compose
# qdrant-down  Stop Qdrant
# db-reset     Drop + recreate DB, apply schema, re-seed from graph_resolved
# pipeline     Run scripts 01-13 in background, log to logs/pipeline-<ts>.log
# ai-all       Run scripts/ai/run_all.py
# backend      Start FastAPI backend (uvicorn)
# frontend     Start Next.js dev server
# workers      Start scheduler daemon (apscheduler)
# all          Start qdrant + backend + frontend + workers in parallel
# test         Run all tests (pytest + vitest + playwright)
# status       Show port occupancy, DB row counts, Qdrant health, recent log tail
# clean        Stop services, keep data

SHELL := /bin/bash
ENV   := .env.local
VENV  := app_env/bin/python
PIP   := app_env/bin/pip
ROOT  := $(shell pwd)

# Load env vars if .env.local exists
ifneq (,$(wildcard $(ENV)))
    include $(ENV)
    export
endif

# Pass password to psql via env var (avoids prompting)
export PGPASSWORD := $(POSTGRES_PASSWORD)

.PHONY: setup qdrant-up qdrant-down db-reset pipeline ai-all \
        backend frontend workers all test status clean

# --- Setup ---

setup: ## Install Python deps into app_env/, Node deps in web/, create data dirs
	@test -d app_env || python3.12 -m venv app_env
	$(PIP) install --upgrade pip wheel setuptools
	$(PIP) install -r requirements.txt
	$(PIP) install psycopg2-binary uvicorn fastapi httpx apscheduler \
		slowapi pydantic pydantic-settings sentence-transformers \
		qdrant-client torch-scatter torch-sparse torch-cluster \
		torch-spline-conv torch-geometric python-louvain \
		pytest pytest-cov pytest-asyncio
	@test -f app_env/bin/spacy || $(PIP) install spacy
	@$(VENV) -c "import en_core_web_trf" 2>/dev/null || $(VENV) -m spacy download en_core_web_trf
	@test -d web && cd web && npm install || true
	@mkdir -p data/qdrant logs
	@echo "setup complete"

# --- Qdrant ---

qdrant-up: ## Start Qdrant container
	docker compose up -d
	@echo "Qdrant on http://127.0.0.1:$(QDRANT_PORT)"

qdrant-down: ## Stop Qdrant container
	docker compose down

# --- Database ---

db-reset: ## Drop + recreate DB, apply schema, re-seed from graph_resolved
	@echo "Resetting epstein_files database..."
	psql -h $(POSTGRES_HOST) -p $(POSTGRES_PORT) -U $(POSTGRES_USER) -d postgres \
		-c "DROP DATABASE IF EXISTS $(POSTGRES_DB);" \
		-c "CREATE DATABASE $(POSTGRES_DB);"
	psql -h $(POSTGRES_HOST) -p $(POSTGRES_PORT) -U $(POSTGRES_USER) -d $(POSTGRES_DB) \
		-f backend/migrations/001_initial_schema.sql
	$(VENV) backend/migrations/002_seed_from_graph_resolved.py
	@echo "db-reset complete"

# --- Pipeline ---

pipeline: ## Run scripts 01-13 in background, log to logs/pipeline-<ts>.log
	@mkdir -p logs
	@LOG=logs/pipeline-$$(date +%Y%m%d-%H%M%S).log; \
	echo "Pipeline logging to $$LOG"; \
	( \
	set -e; \
	for script in \
		scripts/01_unpack_corpus.sh \
		scripts/02_ocr_pipeline.py \
		scripts/03_chunk.py \
		scripts/04_ner.py \
		scripts/05_coref.py \
		scripts/06_relations.py \
		scripts/07_entity_resolution.py \
		scripts/08_graph_build.py \
		scripts/09_embed_chunks.py \
		scripts/10_nli_contradictions.py \
		scripts/11_link_prediction.py \
		scripts/12_community_detection.py \
		scripts/13_centrality.py; do \
		echo "=== $$(date -Iseconds) $$script ===" >> $$LOG; \
		if [[ $$script == *.sh ]]; then bash $$script >> $$LOG 2>&1; \
		else $(VENV) $$script >> $$LOG 2>&1; fi; \
	done; \
	echo "=== $$(date -Iseconds) pipeline complete ===" >> $$LOG; \
	) &
	@echo "Pipeline running in background. PID: $$!"

ai-all: ## Run AI scripts
	$(VENV) scripts/ai/run_all.py

# --- Services ---

backend: ## Start FastAPI backend (uvicorn)
	$(ROOT)/app_env/bin/uvicorn backend.main:app \
		--host 0.0.0.0 --port $(BACKEND_PORT) --reload \
		--app-dir $(ROOT)

frontend: ## Start Next.js dev server
	cd web && npm run dev -- --port $(FRONTEND_PORT)

workers: ## Start scheduler daemon
	$(VENV) backend/workers/scheduler.py

# --- All ---

all: qdrant-up ## Start backend + frontend + workers in parallel
	@echo "Starting all services..."
	@trap 'kill 0' INT TERM; \
	$(MAKE) backend & \
	$(MAKE) frontend & \
	$(MAKE) workers & \
	wait

# --- Testing ---

test: ## Run pytest + vitest + playwright
	$(VENV) -m pytest backend/tests scripts/tests --cov=backend --cov-fail-under=80 -v
	cd web && npx vitest run
	cd web && npx playwright test e2e/ || true

# --- Status ---

status: ## Show port occupancy, DB rows, Qdrant health, recent log tail
	@echo "=== Port occupancy ==="
	@ss -tlnp 2>/dev/null | grep -E '$(FRONTEND_PORT)|$(BACKEND_PORT)|$(QDRANT_PORT)|$(POSTGRES_PORT)' || echo "none bound"
	@echo ""
	@echo "=== DB row counts ==="
	@psql -h $(POSTGRES_HOST) -p $(POSTGRES_PORT) -U $(POSTGRES_USER) -d $(POSTGRES_DB) \
		-t -A -c "SELECT 'entities: '||COUNT(*) FROM entity UNION ALL \
		SELECT 'edges: '||COUNT(*) FROM edge UNION ALL \
		SELECT 'documents: '||COUNT(*) FROM document UNION ALL \
		SELECT 'claims: '||COUNT(*) FROM claim UNION ALL \
		SELECT 'chunks: '||COUNT(*) FROM chunk UNION ALL \
		SELECT 'insights: '||COUNT(*) FROM insight;" 2>/dev/null || echo "DB unreachable"
	@echo ""
	@echo "=== Qdrant health ==="
	@curl -sf http://127.0.0.1:$(QDRANT_PORT)/readyz && echo "OK" || echo "not responding"
	@echo ""
	@echo "=== Recent pipeline log ==="
	@ls -t logs/pipeline-*.log 2>/dev/null | head -1 | xargs -I{} tail -20 {} 2>/dev/null || echo "no pipeline logs"

# --- Clean ---

clean: ## Stop services (keeps data)
	docker compose down 2>/dev/null || true
	@echo "Services stopped. Data preserved in data/ and raw/"
