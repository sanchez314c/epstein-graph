# API Reference

Base URL: `http://localhost:59917` (dev) or `https://archive-api.jasonpaulmichaels.co` (prod)

Interactive docs: `http://localhost:59917/docs` (Swagger UI)

## Rate Limits

- Default: 60 req/min per IP
- AI endpoints (`/api/ask`, `/api/hypothesize`): 20 req/min per IP

## Endpoints

### Health & Stats

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/health` | Service health (DB + Qdrant status) |
| GET | `/api/stats` | Global counts: entities, edges, claims, documents, events, insights, communities |

### Entities

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/entities?type=&q=&limit=` | List entities with filters |
| GET | `/api/entities/:id` | Full entity profile |
| GET | `/api/entities/:id/edges?depth=N` | Entity neighborhood (edges + connected entities) |
| GET | `/api/entities/:id/timeline` | Events involving this entity |
| GET | `/api/entities/:id/documents` | Documents mentioning this entity |
| GET | `/api/entities/:id/narrative` | AI-generated narrative bio (cached or regenerated) |
| GET | `/api/entities/:id/contradictions` | Conflicting claims about this entity |
| GET | `/api/entities/:id/gaps` | Temporal gaps in entity's document trail |

### Graph

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/graph?seeds=[...]&depth=2&filters=` | Subgraph for visualization (Cytoscape format) |

### Timeline & Map

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/timeline?entities=[...]&from=&to=` | Filtered timeline events |
| GET | `/api/map?bounds=&from=&to=` | Geographic points with event counts |
| GET | `/api/events/:id` | Single event detail |

### Communities & Insights

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/communities` | All Louvain communities with labels |
| GET | `/api/communities/:id` | Community detail with member entities |
| GET | `/api/insights?type=&limit=` | AI-generated insights by type |
| GET | `/api/insights/:id` | Single insight detail |

### Documents

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/doc/:id` | Document metadata |
| GET | `/api/doc/:id/page/:n` | Page text + entities on that page |
| GET | `/api/doc/:id/pdf` | Raw PDF stream |
| GET | `/api/doc/:id/download` | Force download |

### Search & AI

| Method | Path | Body | Description |
|--------|------|------|-------------|
| POST | `/api/search` | `{q, mode: "literal"\|"semantic", filters}` | Search across document chunks |
| POST | `/api/ask` | `{question}` | Historian agent (SSE streaming, 10-round tool-calling loop) |
| POST | `/api/hypothesize` | `{entity_ids: [...]}` | Generate hypotheses from entity selection |

### Admin

| Method | Path | Description |
|--------|------|-------------|
| POST | `/api/review-request` | Submit takedown/review request |
| Admin endpoints | `/api/admin/*` | HTTP basic auth required |

## SSE Streaming (`/api/ask`)

The Ask endpoint streams Server-Sent Events:

```
event: round     data: {"n": 1, "tool": "search_semantic", "args": {"query": "..."}}
event: result    data: {"n": 1, "summary": "Found 12 chunks..."}
event: round     data: {"n": 2, "tool": "get_entity", "args": {"entity_id": "..."}}
event: result    data: {"n": 2, "summary": "Jeffrey Epstein, 847 edges..."}
...
event: answer    data: {"text": "...", "citations": [...]}
event: done      data: {"rounds": 4, "tokens_in": 12400, "tokens_out": 1800}
```

## Response Format

All endpoints return JSON. Common patterns:

```json
// Entity list
{"entities": [...], "total": 100}

// Graph data (Cytoscape format)
{"nodes": [{"id": "...", "label": "...", "type": "person"}],
 "edges": [{"source": "...", "target": "...", "edge_type": "traveled_with"}]}

// Search results
{"chunks": [...], "total": 1500, "mode": "semantic"}
```
