# Data Sources

All data is from publicly-released documents. No non-public or leaked data is used.

## Source Tiers

### Tier 1 (Highest Priority)

| Source | Size | Format | Notes |
|--------|------|--------|-------|
| DDoSecrets aggregate torrent | 439.88 GB | Mixed PDFs, emails, images | 2026-02-11 release. Largest single collection. |
| rhowardstone pre-built graph | ~108 MB JSON | Nodes + edges | Pre-extracted graph from GitHub. Used as initial seed (1,755 entities, 2,258 edges). |

### Tier 2 (Official Releases)

| Source | Size | Format | Notes |
|--------|------|--------|-------|
| DOJ Datasets 1-12 | ~300 GB total | PDFs | Via Archive.org + torrents. DS9 alone is ~181 GB. |
| House Oversight Committee | ~5 GB | PDFs | 5 releases Sep-Nov 2025 (~33k + 20k + smaller batches). |
| DOJ Dec 2025 release | ~3M pages | PDFs | Dec 19, 2025 release. |
| DOJ Jan 2026 release | Unknown | PDFs | Jan 30, 2026 release. |
| DOJ Mar 2026 release | ~50k files | PDFs | Mar 5, 2026 release. |

### Tier 3 (Legal/Investigative)

| Source | Size | Format | Notes |
|--------|------|--------|-------|
| CourtListener (9 dockets) | 15-40 GB | PDFs | Via CourtListener REST API v4. ~6,000-8,000 documents. |
| FBI Vault | Unknown | PDFs | 22 parts via Archive.org mirror. |

### Tier 4 (High-Signal Individual Documents)

| Source | Notes |
|--------|-------|
| Flight logs | 2009 original + later unredacted versions |
| Black book | Contact list |
| Deutsche Bank consent order | Financial records |
| JPMorgan documents | Banking relationship |
| Senate testimony | Congressional record |
| Wyden memo | Senate Intelligence Committee |

## Provenance Tracking

Every downloaded file is logged in `manifest/sources.jsonl` with:
- URL of origin
- SHA256 hash
- File size in bytes
- Retrieval timestamp
- Source category

The manifest is the authoritative record of what data is in the system and where it came from.

## Source Registry

`manifest/sources.yaml` contains the machine-readable registry of all source definitions: URLs, expected file counts, download methods, and status.

## Current Corpus State

- Total raw corpus: ~620 GB on disk
- Unpacked PDFs in `corpus/`: ~127 GB
- Processed output in `processed/`: ~15 GB (chunks, NER, relations)
- ~2.5M pages still unreleased (House contempt proceedings active as of April 2026)

## Storage Layout

```
raw/
  ddosecrets/           # Aggregate superset torrent
  doj/                  # DOJ DS1-12
  house-oversight/      # 5 committee releases
  courtlistener/        # 9 dockets
  fbi-vault/            # 22 parts
  flight-logs/          # Flight records
  misc/                 # Black book, consent orders, testimony
  github-mirrors/       # Pre-built datasets
```
