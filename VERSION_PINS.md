# Version Pins

Dependencies held at specific versions instead of latest, with reasons.

## Python Version

**Pinned**: 3.12 (latest stable: 3.14.4)
**Reason**: ML stack dependencies (torch 2.4, spacy 3.7, fastcoref 2.1, sentence-transformers 3.0) have verified compatibility with Python 3.12. Python 3.13+ support for PyTorch and spaCy transformer models is not yet confirmed. Upgrade when torch + spacy publish 3.13+ wheels.

## Python Packages

| Package | Pinned | Latest | Reason |
|---------|--------|--------|--------|
| torch | 2.4.0 | check PyPI | PyTorch Geometric (torch-geometric) requires matching torch version. Upgrade both together. |
| spacy | 3.7.5 | check PyPI | en_core_web_trf model tied to spacy major version. Upgrade model + spacy together. |
| fastcoref | 2.1.6 | check PyPI | Embedded spaCy pipeline version must match project spaCy. |

## Node.js

**Pinned**: 24.15.0 LTS (Krypton)
**Reason**: Latest LTS. No holdback needed.

## Frontend Packages

Minor/patch versions bumped to latest. Major version holdbacks:

| Package | Held At | Latest | Reason |
|---------|---------|--------|--------|
| next | 14.x | 16.x | Next.js 15+ requires React 19. App Router API changes. Upgrade with React. |
| react / react-dom | 18.x | 19.x | React 19 has breaking changes (forwardRef removal, new hooks API). Requires component audit. |
| typescript | 5.x | 6.x | TS 6 has breaking type-level changes. Upgrade after React/Next upgrade. |
| tailwindcss | 3.x | 4.x | Tailwind 4 rewrites config format (CSS-first). All utility classes change. |
| eslint | 8.x | 10.x | ESLint 9+ uses flat config exclusively. Requires config migration. |
| zustand | 4.x | 5.x | Zustand 5 drops some compat APIs. Minor migration but test after. |
| vis-data / vis-timeline | 7.x | 8.x | Major API changes in timeline rendering. |
| vitest | 2.x | 4.x | Major test runner changes. Upgrade after other deps stabilize. |
| @radix-ui/* | 1.1.x | 1.2.x | Held at minor to avoid shadcn/ui breakage. Upgrade with shadcn regeneration. |
| cytoscape-popper | 2.x | 4.x | API changed for Popper v2 integration. Graph tooltips need rework. |
