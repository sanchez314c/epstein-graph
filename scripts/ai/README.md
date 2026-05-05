# AI Reasoning Layer — `scripts/ai/`

Batch AI passes that run Claude over the knowledge graph and produce
insights stored in the `insight` table. All passes are idempotent via
`prompt_hash` deduplication.

## Architecture

```
scripts/ai/
  _prompts.py            — Cached prompt templates (system + user) for each pass
  claude_client.py       — Anthropic SDK wrapper with prompt caching + retry
  db.py                  — psycopg2 connection helper + query functions
  ai_role_inference.py   — Classify person roles (enabler, facilitator, etc.)
  ai_narrative_generator.py — Chronological markdown bios with footnotes
  ai_contradiction_synth.py — Summarize contradiction clusters
  ai_gap_detector.py     — Find temporal gaps >180 days in entity timelines
  ai_cluster_labeler.py  — Label community clusters
  ai_financial_flow.py   — Extract monetary transactions
  ai_event_summarizer.py — Summarize events
  run_all.py             — Orchestrator: runs all passes in order
```

## Setup

```bash
# From project root
source .venv/bin/activate
export ANTHROPIC_API_KEY=...  # or set in ~/.bashrc
```

## Running

```bash
# Run all passes (skips those with no input data)
.venv/bin/python -m scripts.ai.run_all

# Run individual pass
.venv/bin/python -m scripts.ai.ai_role_inference
.venv/bin/python -m scripts.ai.ai_narrative_generator
.venv/bin/python -m scripts.ai.ai_gap_detector

# Limit to N entities (for testing / cost control)
.venv/bin/python -m scripts.ai.ai_role_inference 5
.venv/bin/python -m scripts.ai.run_all 3
```

## Tests

```bash
# All tests with mocked Claude client
.venv/bin/pytest scripts/ai/tests/ -v

# Specific test file
.venv/bin/pytest scripts/ai/tests/test_role_inference.py -v
```

## Smoke test (real API)

```bash
.venv/bin/python -c "
from scripts.ai.ai_role_inference import infer_one
from scripts.ai.db import get_conn
conn = get_conn()
cur = conn.cursor()
cur.execute(\"SELECT id FROM entity WHERE type='person' ORDER BY (metadata->>'mention_count')::int DESC LIMIT 1\")
eid = cur.fetchone()[0]
print(infer_one(eid))
"
```

## Idempotency

Every pass computes a `prompt_hash` from its inputs (entity ID + edge/claim IDs).
Before calling Claude, it checks if an insight with that hash already exists.
Re-running the same data produces no duplicates.

## Model and costs

- Model: `claude-opus-4-7`
- Prompt caching on system prompts (ephemeral)
- Classification tasks: temperature 0.2
- Narrative tasks: temperature 0.7
- Structured output via Anthropic tool-use (role inference, cluster labeling, financial)
- Retry with exponential backoff on 429/529

## Data requirements

| Pass | Requires populated |
|------|-------------------|
| Role inference | `entity` (type=person) + `edge` |
| Narrative gen | `entity` + `edge` (≥5 per entity) |
| Gap detection | `entity` + `edge` (with dates) |
| Financial flow | `edge` (paid_by, funded_by types) |
| Contradiction synth | `contradiction` table (from pipeline script 10) |
| Cluster labeling | `community` table (from pipeline script 12) |
| Event summarizer | `event` table |

Passes with no input data are skipped automatically by `run_all.py`.
