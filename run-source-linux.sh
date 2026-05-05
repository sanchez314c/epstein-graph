#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

log() { echo -e "${GREEN}[epstein-graph]${NC} $1"; }
warn() { echo -e "${YELLOW}[epstein-graph]${NC} $1"; }
err() { echo -e "${RED}[epstein-graph]${NC} $1" >&2; }

# Check system dependencies
check_deps() {
    local missing=()
    command -v python3.12 >/dev/null 2>&1 || missing+=(python3.12)
    command -v node >/dev/null 2>&1 || missing+=(node)
    command -v npm >/dev/null 2>&1 || missing+=(npm)
    command -v docker >/dev/null 2>&1 || missing+=(docker)
    command -v psql >/dev/null 2>&1 || missing+=(postgresql-client)

    if [ ${#missing[@]} -gt 0 ]; then
        err "Missing system dependencies: ${missing[*]}"
        err "See SYSTEM_DEPENDENCIES.md for install instructions."
        exit 1
    fi
    log "System dependencies OK"
}

# Python venv
setup_python() {
    if [ ! -d "$ROOT/app_env" ]; then
        log "Creating Python virtual environment..."
        python3.12 -m venv "$ROOT/app_env"
    fi
    log "Installing Python dependencies..."
    "$ROOT/app_env/bin/pip" install --quiet --upgrade pip wheel setuptools
    "$ROOT/app_env/bin/pip" install --quiet -r "$ROOT/requirements.txt"
    log "Python environment ready"
}

# Node modules
setup_node() {
    if [ ! -d "$ROOT/web/node_modules" ]; then
        log "Installing Node.js dependencies..."
        (cd "$ROOT/web" && npm ci --silent)
    else
        log "Node modules present, running npm ci..."
        (cd "$ROOT/web" && npm ci --silent)
    fi
    log "Node environment ready"
}

# Environment file
setup_env() {
    if [ ! -f "$ROOT/.env.local" ]; then
        if [ -f "$ROOT/.env.example" ]; then
            cp "$ROOT/.env.example" "$ROOT/.env.local"
            warn "Created .env.local from .env.example. Edit it with your settings."
        else
            err "No .env.example found. Cannot create .env.local."
            exit 1
        fi
    fi
    source "$ROOT/.env.local" 2>/dev/null || true
}

# Data directories
setup_dirs() {
    mkdir -p "$ROOT/data/qdrant" "$ROOT/logs"
}

# Qdrant
start_qdrant() {
    if docker ps --format '{{.Names}}' | grep -q "epstein-qdrant"; then
        log "Qdrant already running"
    else
        log "Starting Qdrant..."
        docker compose -f "$ROOT/docker-compose.yml" up -d
        sleep 2
    fi
}

# Backend
start_backend() {
    local port="${BACKEND_PORT:-59917}"
    log "Starting backend on :$port..."
    "$ROOT/app_env/bin/uvicorn" backend.main:app \
        --host 0.0.0.0 --port "$port" --reload \
        --app-dir "$ROOT" &
    echo $! > "$ROOT/.backend.pid"
}

# Frontend
start_frontend() {
    local port="${FRONTEND_PORT:-40926}"
    log "Starting frontend on :$port..."
    (cd "$ROOT/web" && npm run dev -- --port "$port") &
    echo $! > "$ROOT/.frontend.pid"
}

# Cleanup on exit
cleanup() {
    log "Shutting down..."
    [ -f "$ROOT/.backend.pid" ] && kill "$(cat "$ROOT/.backend.pid")" 2>/dev/null && rm "$ROOT/.backend.pid"
    [ -f "$ROOT/.frontend.pid" ] && kill "$(cat "$ROOT/.frontend.pid")" 2>/dev/null && rm "$ROOT/.frontend.pid"
}
trap cleanup EXIT INT TERM

# Main
main() {
    log "Epstein Graph - starting from source"
    check_deps
    setup_env
    setup_dirs
    setup_python
    setup_node
    start_qdrant
    start_backend
    start_frontend

    local fe_port="${FRONTEND_PORT:-40926}"
    local be_port="${BACKEND_PORT:-59917}"
    log "Ready!"
    log "  Frontend: http://localhost:$fe_port"
    log "  Backend:  http://localhost:$be_port"
    log "  API docs: http://localhost:$be_port/docs"
    log "Press Ctrl+C to stop all services."
    wait
}

main "$@"
