# Pipeline Scripts 09–13

Advanced graph analysis pipeline for the Epstein Archive knowledge graph.

## Run Order

Scripts must run in numerical order due to data dependencies:

```
09_embed_chunks.py          # Requires: chunk table populated (from 03_chunk.py)
10_nli_contradictions.py    # Requires: claim table populated (from 06_relations.py + 08_graph_build.py)
11_link_prediction.py       # Requires: entity + edge tables (from 08_graph_build.py)
12_community_detection.py   # Requires: entity + edge tables (from 08_graph_build.py)
13_centrality.py            # Requires: entity + edge tables (from 08_graph_build.py)
```

Scripts 11, 12, 13 are independent of each other and can run in parallel after 08.

## Expected Runtimes

On RTX 3090 (24GB VRAM), with the current 1,755-node / 2,241-edge graph:

| Script | GPU | CPU fallback | Notes |
|--------|-----|-------------|-------|
| 09 | ~4h (full corpus) | ~24h | Batch size 64, depends on chunk count |
| 10 | ~6h (full claims) | ~30h | NLI on claim pairs, quadratic in claims |
| 11 | ~2m | ~5m | Small graph, 50 epochs |
| 12 | ~10s | ~10s | Pure CPU (Louvain), fast even on large graphs |
| 13 | ~30s | ~30s | networkx centrality, CPU-bound |

Current graph (1,755 nodes): scripts 11–13 finish in under a minute each.

## GPU Requirements

- **GPU**: NVIDIA GPU with CUDA support recommended for scripts 09 and 10
- **VRAM**: 4GB minimum for sentence-transformers (09), 8GB for roberta-large-mnli (10)
- **CPU fallback**: All scripts auto-detect `torch.cuda.is_available()` and fall back to CPU with a warning
- **No GPU required**: Scripts 12 and 13 use networkx (CPU-only)

## Running

```bash
# Individual scripts
.venv/bin/python scripts/09_embed_chunks.py
.venv/bin/python scripts/10_nli_contradictions.py
.venv/bin/python scripts/11_link_prediction.py
.venv/bin/python scripts/12_community_detection.py
.venv/bin/python scripts/13_centrality.py

# With dry-run (no writes)
.venv/bin/python scripts/11_link_prediction.py --dry-run

# Full pipeline (after 01-08 complete)
for s in 09 10 11 12 13; do
  .venv/bin/python scripts/${s}_*.py
done
```

## Idempotency Guarantees

| Script | How |
|--------|-----|
| 09 | Skips chunks where `qdrant_id IS NOT NULL` |
| 10 | Skips (claim_a, claim_b) pairs already in `contradiction` table |
| 11 | Checks existing `gnn_predicted` edges before inserting |
| 12 | Deletes all previous `louvain` communities before re-inserting |
| 13 | Overwrites `metadata.centrality` via JSONB merge (safe re-run) |

## Environment Variables

| Variable | Default | Purpose |
|----------|---------|---------|
| `DATABASE_URL` | `postgresql://epstein:epstein_local_dev_only@127.0.0.1:5432/epstein_files` | Postgres connection |
| `QDRANT_URL` | `http://127.0.0.1:41146` | Qdrant vector DB |

## Models Used

| Script | Model | Dim | Purpose |
|--------|-------|-----|---------|
| 09 | `sentence-transformers/all-mpnet-base-v2` | 768 | Chunk embeddings |
| 10 | `roberta-large-mnli` | — | Contradiction detection |
| 11 | GraphSAGE (custom) | 64 | Link prediction |
| 12 | python-louvain | — | Community detection |
| 13 | networkx | — | PageRank, betweenness, eigenvector |

## Tests

```bash
.venv/bin/pytest scripts/tests/ -v
```

Tests use CPU-only mocks and synthetic graphs. No GPU or live DB required.
