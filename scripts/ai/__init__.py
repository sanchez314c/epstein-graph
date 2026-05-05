"""AI reasoning layer for the Epstein Files knowledge graph.

Batch AI passes that run over entity/edge/claim data and produce
insights (role classifications, narratives, gap detection, etc.)
stored in the `insight` table.

All passes are idempotent via `prompt_hash` deduplication.
"""
