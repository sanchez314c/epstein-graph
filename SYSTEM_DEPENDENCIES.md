# System Dependencies

External tools required on the host system (not installed via pip/npm).

## Required

| Tool | Purpose | Install (Ubuntu) |
|------|---------|-----------------|
| Python 3.12+ | Backend + pipeline | `sudo apt install python3.12 python3.12-venv` |
| Node.js 24+ | Frontend | `nvm install 24` or `apt install nodejs` |
| PostgreSQL 16 | Primary database | `sudo apt install postgresql-16` |
| pgvector | Vector similarity on entity embeddings | `sudo apt install postgresql-16-pgvector` |
| Docker | Qdrant container | `sudo apt install docker.io docker-compose-v2` |
| tesseract-ocr | OCR pipeline step 02 | `sudo apt install tesseract-ocr` |
| ocrmypdf | PDF OCR with tesseract | `sudo apt install ocrmypdf` |
| unpaper | Pre-OCR image cleanup | `sudo apt install unpaper` |
| 7z | Archive extraction (pipeline step 01) | `sudo apt install p7zip-full` |

## Optional

| Tool | Purpose | Install (Ubuntu) |
|------|---------|-----------------|
| CUDA toolkit | GPU acceleration for torch/spaCy/transformers | See nvidia.com |
| Playwright browsers | E2E tests | `npx playwright install` |
| ruff | Python linting | `pip install ruff` (installed in venv via setup) |
