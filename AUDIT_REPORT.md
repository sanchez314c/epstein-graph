# Security & Code Quality Audit Report

**Project**: epstein-graph
**Date**: 2026-05-04
**Auditor**: Master Control (automated pipeline Step 5)
**Scope**: Full backend (15 routers, 4 services), ML pipeline scripts (13), frontend (app.js + Next.js), config, models

---

## Critical Findings (Fixed)

### 1. Path Traversal via DB-stored file paths
- **File**: `backend/routers/docs.py:62-97`
- **Risk**: CRITICAL
- **Issue**: `stream_pdf` and `download_pdf` served files using `row["path"]` from the database without validating the path falls within the project corpus directory. A poisoned DB record could serve arbitrary filesystem files (`/etc/passwd`, SSH keys, etc).
- **Fix**: Added `_validate_file_path()` that resolves symlinks via `os.path.realpath()` and enforces the path starts with `settings.project_root`.

### 2. Hardcoded CourtListener Credentials
- **File**: `scripts/cl_get_token.py:9-10`
- **Risk**: CRITICAL
- **Issue**: Email, username, and password for CourtListener stored in plaintext, committed to git.
- **Fix**: Replaced with `os.environ.get("CL_EMAIL")`, `CL_USERNAME`, `CL_PASSWORD`. Git history still contains the old values. Step 12 (secrets audit) will clean history.

### 3. Stored XSS in Timeline Endpoint
- **File**: `backend/routers/timeline.py:67`
- **Risk**: CRITICAL
- **Issue**: Entity names from the database injected into HTML without escaping: `f"<b>{r['src_name']}</b>"`. If an entity canonical_name contains `<script>`, vis-timeline renders it as HTML.
- **Fix**: Applied `html.escape()` to all interpolated values.

---

## Medium Findings (Fixed)

### 4. Content-Disposition Header Injection
- **File**: `backend/routers/docs.py:80`
- **Fix**: Added `_sanitize_filename()` stripping non-word characters, capped at 200 chars.

### 5. Unhandled UUID Parsing (400 vs 500)
- **Files**: `backend/routers/graph.py:34`, `backend/routers/timeline.py:35`
- **Fix**: Wrapped `uuid.UUID()` calls in try/except returning HTTPException 400.

### 6. Silent Exception Swallowing
- **File**: `backend/routers/hypothesize.py:57`
- **Fix**: Replaced `except Exception: pass` with `logger.warning()`.

### 7. Unhandled Float Parsing in Map Bounds
- **File**: `backend/routers/map.py:33`
- **Fix**: Wrapped `float()` conversion in try/except returning HTTPException 400.

### 8. No Email Validation on Review Requests
- **File**: `backend/models.py:253`
- **Fix**: Changed `email: str` to `email: EmailStr`, added `email-validator>=2.0` to pyproject.toml deps.

### 9. Frontend XSS via innerHTML
- **File**: `web/src/app.js:118,173,193,214`
- **Fix**: Added `esc()` helper (textContent-based HTML escaping), applied to all data values interpolated into innerHTML templates.

---

## Informational (Accepted Risk / No Fix Needed)

### 10. Dev-only DB Credentials in Config Defaults
- **Files**: `backend/config.py:11`, `scripts/normalize_edge_types.py:51`, `scripts/11_link_prediction.py:29`
- **Risk**: LOW
- **Note**: Default DSNs contain `epstein:epstein_local_dev_only` which is clearly dev-only. `pydantic-settings` overrides from `.env.local` in production. Acceptable.

### 11. `SELECT *` Pattern in Communities Router
- **File**: `backend/routers/communities.py:17`
- **Risk**: LOW (code quality)
- **Note**: Functional but fragile if schema changes. Not fixing to avoid scope creep.

### 12. Assert as Validation in Tool Handlers
- **File**: `backend/services/tools.py:362,474,544`
- **Risk**: LOW
- **Note**: `assert conn is not None` statements could be stripped with `-O`. Internal-only code path (only called from historian.py which always passes conn). Acceptable.

### 13. No Rate Limiting on Admin Review Endpoint
- **File**: `backend/routers/admin.py:13`
- **Risk**: LOW
- **Note**: Global rate limiter (60/min) in main.py applies. Specific endpoint limit not needed.

### 14. Qdrant Client Silent Failure Cache
- **File**: `backend/services/qdrant_client.py:18-29`
- **Risk**: LOW
- **Note**: If Qdrant is down at startup, `_available = False` is cached permanently until restart. Acceptable for the current deployment model (Docker Compose brings both up together).

---

## Architecture Observations

- **SQL injection protection**: All DB queries use asyncpg parameterized queries (`$1`, `$2`). No string interpolation of user input into SQL. Clean.
- **CORS**: Restricted to localhost ports + `archive.jasonpaulmichaels.co`. Good.
- **Rate limiting**: Global 60/min + ask endpoint 20/min. Adequate.
- **Auth model**: Public read-only API. No authentication layer (by design for public-interest archive). Admin actions limited to review request submission.
- **LLM prompt injection**: Historian agent SYSTEM_PROMPT instructs "NEVER state a fact without calling get_document or citing an edge/claim id." Moderate defense. User input flows to LLM as-is, but tool execution is sandboxed to read-only DB queries. Acceptable risk.

---

## Files Changed

| File | Changes |
|------|---------|
| `backend/routers/docs.py` | Path traversal fix, filename sanitization |
| `backend/routers/timeline.py` | HTML escaping, UUID validation |
| `backend/routers/graph.py` | UUID validation |
| `backend/routers/hypothesize.py` | Exception logging |
| `backend/routers/map.py` | Bounds validation |
| `backend/models.py` | EmailStr validation |
| `scripts/cl_get_token.py` | Credentials to env vars |
| `web/src/app.js` | XSS escaping |
| `pyproject.toml` | email-validator dep |

**Total**: 10 files, 76 insertions, 37 deletions
