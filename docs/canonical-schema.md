# Canonical Graph Schema — Epstein Knowledge Graph

Every node and every edge carries provenance. Unsourced claims are REJECTED at ingest.

## Node Types

### Person
```json
{
  "id": "p:<uuid>",
  "type": "person",
  "canonical_name": "Jeffrey Edward Epstein",
  "aliases": ["Jeffrey Epstein", "JE", "Mr. E", "Epstein"],
  "birth_date": "1953-01-20",
  "death_date": "2019-08-10",
  "status": "deceased",
  "roles": ["financier"],
  "tags": {
    "named_in_docs": true,
    "accused": false,
    "convicted": false,
    "perpetrator": true,
    "public_figure": true
  },
  "mention_count": 3687,
  "sources": ["<source-uri>", ...],
  "evidence": [{"doc_id": "EFTA00040089", "page": 12, "span": [134, 152], "sha256": "..."}]
}
```

Tag discipline is non-negotiable:
- `named_in_docs` — appears in any source doc
- `accused` — formally accused (civil suit or criminal charge filed)
- `convicted` — criminal conviction (must cite case number)
- `victim` — only set if publicly self-identified; NEVER from redacted name
- `perpetrator` — only Epstein, Maxwell (convicted), or others with criminal convictions

### Organization
```json
{
  "id": "o:<uuid>",
  "type": "organization",
  "canonical_name": "JPMorgan Chase Bank, N.A.",
  "aliases": ["JPMC", "JP Morgan", "JPMorgan"],
  "org_type": "bank",
  "jurisdictions": ["US", "USVI"],
  "sources": [...],
  "evidence": [...]
}
```

### Shell Company
```json
{
  "id": "s:<uuid>",
  "type": "shell_company",
  "canonical_name": "Liquid Funding Ltd",
  "jurisdiction": "Bermuda",
  "controllers": ["p:<jeffrey-epstein-uuid>"],
  "dissolution_date": null,
  "sources": [...]
}
```

### Location
```json
{
  "id": "l:<uuid>",
  "type": "location",
  "canonical_name": "Little Saint James Island",
  "aliases": ["LSJ", "Epstein Island", "Orgy Island"],
  "location_type": "property",
  "coordinates": [18.303, -64.826],
  "jurisdiction": "USVI",
  "sources": [...]
}
```

### Aircraft / Vessel
```json
{
  "id": "a:<uuid>",
  "type": "aircraft",
  "canonical_name": "N908JE",
  "aliases": ["Lolita Express"],
  "model": "Boeing 727-31",
  "owner_ids": ["s:<jecg-uuid>"],
  "sources": [...]
}
```

### Event
```json
{
  "id": "e:<uuid>",
  "type": "event",
  "event_type": "flight | meeting | transaction | deposition | filing | call",
  "date": "2016-05-12",
  "date_precision": "day|month|year|unknown",
  "location_id": "l:<uuid>",
  "participants": ["p:<uuid>", "p:<uuid>", "o:<uuid>"],
  "description": "Flight from TEB to St Thomas, passengers X Y Z",
  "sources": [...],
  "confidence": 0.92
}
```

### Document
```json
{
  "id": "d:efta:00040089",
  "type": "document",
  "source_bucket": "doj-ds9",
  "source_file": "raw/doj/ds9-incomplete/DataSet 9 - Incomplete/EFTA00040089.pdf",
  "sha256": "...",
  "page_count": 24,
  "date_range": ["2003-05", "2003-06"],
  "custodian": "Epstein Estate",
  "release_path": "House Oversight > DOJ > EFTA Response",
  "ocr_status": "ocrmypdf|text-layer|failed"
}
```

## Edge Types

Every edge is directed, typed, weighted, and cites source spans.

```json
{
  "id": "r:<uuid>",
  "source_id": "p:<uuid>",
  "target_id": "p:<uuid>",
  "edge_type": "met_with | traveled_with | called | emailed | transacted_with | employed_by | owned | victim_of | represented | investigated | accused | sued | married | fathered",
  "weight": 12,
  "date_first": "2002-03-14",
  "date_last": "2017-09-22",
  "direction_confirmed": true,
  "evidence": [
    {"doc_id": "EFTA02731023", "page": 3, "span": [88, 152], "sha256": "...", "text_excerpt": "Black paid Epstein $158M..."}
  ],
  "confidence": 0.94,
  "derivation": "direct_quote | inferred_cooccurrence | extracted_ner | manual_review",
  "notes": "Leon Black payment for tax advisory services 2012-2017"
}
```

## Confidence Scoring

| Score range | Meaning |
|---|---|
| 0.95-1.00 | Direct quote + explicit statement of relationship |
| 0.80-0.94 | Named in docs + context makes relationship clear |
| 0.60-0.79 | Co-occurrence in same doc + compatible contexts |
| 0.30-0.59 | Indirect reference, requires human review |
| <0.30 | Speculative, not published |

Edges below 0.60 are NEVER published without `manual_review` derivation.

## Provenance Requirements

Every node AND edge MUST have:
- `sources[]` — list of source URIs (resolvable)
- `evidence[]` — specific doc_id + page + character span + sha256 of document

Refusal rules:
- No evidence → node/edge REJECTED at ingest
- Only-one-mention → node created but flagged `requires_corroboration=true`
- Sourced ONLY to tabloid/speculation → flagged `low_trust_source=true`

## Export Formats

1. **Neo4j** — full graph for interactive
2. **JSONL** — append-only stream for audit
3. **CSV** — nodes.csv + edges.csv for analyst use
4. **RDF/Turtle** — for semantic-web publication
5. **Static JSON** — pre-computed for browser graph viz (cytoscape/sigma)

## Source Priority

| Priority | Source | Trust |
|---|---|---|
| 1 | DOJ primary + court filings (CourtListener) | Official |
| 1 | House Oversight direct releases | Official |
| 2 | FBI Vault | Official (but redacted-heavy) |
| 2 | USVI courts | Official |
| 2 | NYDFS / SEC / Senate committee releases | Official |
| 3 | DDoSecrets aggregates | Verified mirror |
| 3 | Archive.org user-uploaded mirrors | Community-verified |
| 3 | DocumentCloud newsroom contributions | Curated |
| 4 | Pre-extracted graphs (rhowardstone) | Secondary (still useful, re-verify) |
| 5 | Media commentary / opinion | Context only, not source-of-truth |
