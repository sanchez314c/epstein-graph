# Contributing to Epstein Graph

This is a public-interest investigative tool. Contributions are welcome, but the project has strict rules about accuracy, sourcing, and ethics that override normal open-source norms. Read this fully before submitting anything.

## What we need

- **Pipeline improvements**: faster OCR, better entity resolution, deduplication fixes
- **Bug fixes**: backend API correctness, frontend rendering issues, DB query bugs
- **Test coverage**: additional pytest/vitest cases, especially citation integrity tests
- **Data quality**: entity cleanup scripts, edge type normalization, OCR artifact filtering
- **Documentation**: correcting errors in docs, adding missing context

## What we don't accept

- Changes that weaken citation requirements (every claim must cite a source)
- Any attempt to de-anonymize redacted victims, John Does, or minors
- Changes that merge "named in docs" / "accused" / "convicted" status fields
- AI-generated content without confidence labels and evidence references
- New data sources not covered in `docs/DATA_SOURCES.md`

## Getting started

1. Read `docs/DEVELOPMENT.md` for local setup
2. Read `docs/ETHICS.md` before touching anything that affects how entities or claims are displayed
3. Read `ARCHITECTURE.md` to understand system structure before modifying pipeline scripts or backend services

## Code standards

**Python**
- Python 3.12+
- Ruff for linting: `ruff check .` and `ruff format .`
- Line length: 120 (matches `pyproject.toml`)
- Type hints on all function signatures
- No bare `except:` clauses

**TypeScript/React**
- TypeScript strict mode
- ESLint + Prettier (configs in `web/`)
- No `any` types without a comment explaining why
- Components in `web/components/`, pages in `web/app/`

**Tests**
- TDD: write failing tests first, then implementation
- 80% coverage minimum for Python (`pytest --cov=backend --cov-fail-under=80`)
- Frontend: Vitest for components, Playwright for flows
- Run `make test` before submitting

## Pull request process

1. Fork the repo and create a branch from `main`: `git checkout -b fix/short-description`
2. Make your changes with tests
3. Run `make test` and `ruff check .` -- both must pass
4. Open a PR against `main` with:
   - What changed and why
   - Which files were affected
   - How you tested it
   - For any data/entity changes: SQL verification queries and before/after counts

**For pipeline changes**: include a sample run log showing input/output counts.

**For ethics-adjacent changes** (anything touching entity status, claim display, AI output labeling): tag your PR as `ethics-review` and expect a longer review cycle.

## Reporting issues

Use GitHub Issues. Include:
- What you expected vs what happened
- Steps to reproduce
- Relevant log output
- Environment (OS, Python version, Node version)

For security issues, see `SECURITY.md`.

## Review SLA

PRs are reviewed within 7 days. High-signal fixes may be faster. Ethics-review PRs take longer by design.

## License

By contributing, you agree your contributions will be licensed under the project's MIT License.
