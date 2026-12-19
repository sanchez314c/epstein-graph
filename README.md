> **IN PROGRESS. USE AT YOUR OWN RISK.**
> This project is unfinished and changes without notice.

# Epstein Graph

Public-interest knowledge graph over every publicly-released Jeffrey Epstein document.

## Goal

Ingest every public Epstein document, extract entities (people/orgs/places/events/dates), resolve coreferences, extract relations, build a cited knowledge graph, publish as a free interactive site.

## Legal/Ethical Rules (non-negotiable)

1. Every claim cites source `(doc_id, page, char_start, char_end, sha256)`. Nothing unsourced.
2. Never merge "named in docs" vs "accused" vs "convicted" — three distinct node properties.
3. Preserve redactions. Do not attempt to de-anonymize victims / John Does / minors.
4. Confidence scores on every edge. UI shows `direct-quote` vs `co-occurrence-inferred`.
5. Human-in-loop review before any high-signal edge is published.
6. Takedown path documented. Review request honored.

## Layout

```
raw/
  ddosecrets/           # 439.88 GB torrent — aggregate superset
  doj/                  # DOJ DS1-12 via Archive.org + torrents
  house-oversight/      # 5 releases (Drive/Dropbox) Sep-Nov 2025
  courtlistener/        # 9 dockets via CourtListener REST v4
  fbi-vault/            # 22 parts via Archive.org mirror
  flight-logs/          # 2009 + later unredacted
  misc/                 # black book, DB consent, Wyden memo, Senate testimony
  github-mirrors/       # rhowardstone pre-built graph, yung-megafone index
manifest/
  sources.yaml          # machine-readable source registry
  sources.jsonl         # per-file provenance (url+sha256+bytes+retrieved_at)
scripts/                # download + ingest + extract pipeline
logs/                   # per-source download logs
```

## Source Priorities

| Tier | Sources | Why first |
|---|---|---|
| 1 | DDoSecrets torrent, rhowardstone pre-built graph | Biggest coverage / instant starter graph |
| 2 | DOJ DS1-12 (Archive.org), Oversight Drive/Dropbox | Official + committee releases |
| 3 | CourtListener 9 dockets, FBI Vault | Depth on specific cases |
| 4 | Direct PDFs (flight logs, black book, DB/JPM docs, testimony) | Small, high-signal |

## Current Known Corpus (April 2026)

- DDoSecrets aggregate: 439.88 GB (2026-02-11 release)
- DOJ DS1-12: ~300 GB total (DS9 alone ~181 GB)
- House Oversight: 5 releases Sep-Nov 2025 (~33k + 20k + smaller; few GB)
- CourtListener: ~6,000-8,000 PDFs across 9 dockets (15-40 GB)
- DOJ also released Dec 19 2025, Jan 30 2026 (~3M pages), Mar 5 2026 (~50k files)
- 2.5 M pages still unreleased, House contempt proceedings active

## Execution Status

See `manifest/sources.jsonl` for per-file provenance as downloads complete.

## Running Locally

Prerequisites: Python 3.12+, Node.js 20+, Docker, PostgreSQL 16 with pgvector.

```bash
# 1. Copy env config and adjust values
cp .env.example .env.local

# 2. Install dependencies
make setup

# 3. Start Qdrant (Docker)
make qdrant-up

# 4. (First time) Create DB + schema + seed from graph_resolved
make db-reset

# 5. Start all services (backend + frontend + workers)
make all
```

Frontend at `http://localhost:40926`, backend API at `http://localhost:59917`, Qdrant at `http://localhost:41146`.

Other commands:
- `make pipeline` — run full OCR-ML pipeline (01-13) in background
- `make ai-all` — run AI inference scripts
- `make test` — run all tests
- `make status` — show service health, DB row counts, recent logs
- `make clean` — stop services, keep data
