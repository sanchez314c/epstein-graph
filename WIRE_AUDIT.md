# Wire Audit Report

**Project**: epstein-graph
**Date**: 2026-05-04
**Scope**: UI (web/lib/api.ts) -> Backend (15 routers) -> Storage (PostgreSQL + Qdrant)

## Summary

**Result: CLEAN.** All frontend API calls have matching backend handlers. All backend handlers have callers. All DB tables have readers and writers.

## Frontend -> Backend Wire Map (26 endpoints)

| Frontend Function | HTTP | Backend Handler | Status |
|---|---|---|---|
| useStats | GET /api/stats | stats.py:get_stats | WIRED |
| useEntities | GET /api/entities | entities.py:list_entities | WIRED |
| useEntity | GET /api/entities/{id} | entities.py:get_entity | WIRED |
| useEntityBySlug | GET /api/entities/by-slug/{slug} | entities.py:get_entity_by_slug | WIRED |
| useEntityEdges | GET /api/entities/{id}/edges | entities.py:get_entity_edges | WIRED |
| useEntityTimeline | GET /api/entities/{id}/timeline | entities.py:get_entity_timeline | WIRED |
| useEntityDocuments | GET /api/entities/{id}/documents | entities.py:get_entity_documents | WIRED |
| useEntityNarrative | GET /api/entities/{id}/narrative | entities.py:get_entity_narrative | WIRED |
| useEntityContradictions | GET /api/entities/{id}/contradictions | entities.py:get_entity_contradictions | WIRED |
| useEntityGaps | GET /api/entities/{id}/gaps | entities.py:get_entity_gaps | WIRED |
| useGraph | GET /api/graph | graph.py:get_graph | WIRED |
| useTimeline | GET /api/timeline | timeline.py:get_timeline | WIRED |
| useMap | GET /api/map | map.py:get_map | WIRED |
| useEvent | GET /api/events/{id} | events.py:get_event | WIRED |
| useCommunities | GET /api/communities | communities.py:list_communities | WIRED |
| useCommunity | GET /api/communities/{id} | communities.py:get_community | WIRED |
| useInsights | GET /api/insights | insights.py:list_insights | WIRED |
| useInsight | GET /api/insights/{id} | insights.py:get_insight | WIRED |
| useDocument | GET /api/doc/{id} | docs.py:get_document | WIRED |
| useDocumentPage | GET /api/doc/{id}/page/{page} | docs.py:get_document_page | WIRED |
| getDocumentPdfUrl | GET /api/doc/{id}/pdf | docs.py:stream_pdf | WIRED |
| getDocumentDownloadUrl | GET /api/doc/{id}/download | docs.py:download_pdf | WIRED |
| searchLiteral/Semantic | POST /api/search | search.py:search | WIRED |
| askStream | POST /api/ask | ask.py:ask_question | WIRED |
| hypothesizeStream | POST /api/hypothesize | hypothesize.py:hypothesize | WIRED |
| submitReviewRequest | POST /api/review-request | admin.py:create_review_request | WIRED |

## Backend-only Routes (no frontend caller)

| Route | Handler | Reason |
|---|---|---|
| GET /api/health | health.py:health_check | Infra endpoint (monitoring/uptime), not UI-facing. By design. |

## DB Table Coverage

| Table | Readers | Writers |
|---|---|---|
| entity | entities.py, graph.py, timeline.py, map.py, communities.py, tools.py | migrations |
| edge | entities.py, graph.py, timeline.py, tools.py | migrations, 11_link_prediction.py |
| claim | entities.py, tools.py | migrations |
| document | docs.py, entities.py, tools.py | migrations |
| chunk | docs.py, search.py, tools.py | migrations |
| event | events.py, map.py | migrations |
| insight | insights.py, entities.py | migrations |
| contradiction | entities.py, tools.py | migrations |
| community | communities.py, tools.py | migrations |
| review_request | admin.py | admin.py |

## Qdrant Collections

| Collection | Readers | Writers |
|---|---|---|
| chunks | qdrant_client.py -> search.py, tools.py, retriever.py | 09_embed_chunks.py |

## Dead Wires Found

None.

## Orphaned Code Found

None.
