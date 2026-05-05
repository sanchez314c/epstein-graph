#!/usr/bin/env python3
"""
09_embed_chunks.py — Embed chunk text via sentence-transformers and upsert to Qdrant.

Reads all rows from the `chunk` table (where qdrant_id IS NULL for idempotency),
encodes chunk.text using all-mpnet-base-v2 (768-dim) on GPU if available, then
upserts vectors into Qdrant collection `chunks` with payload
{document_id, chunk_id, page, char_start, char_end, entities}.
Writes chunk.qdrant_id back to Postgres.

Idempotent: skips chunks already having qdrant_id.
Handles empty chunk table (logs + exit 0).
"""

import argparse
import os
import logging

import psycopg2
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, PointStruct, VectorParams

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("09_embed_chunks")

DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    "postgresql://epstein:epstein_local_dev_only@127.0.0.1:5432/epstein_files",
)
QDRANT_URL = os.environ.get("QDRANT_URL", "http://127.0.0.1:41146")
COLLECTION = "chunks"
EMBED_DIM = 768
MODEL_NAME = "sentence-transformers/all-mpnet-base-v2"
BATCH_SIZE = 64


def get_device():
    import torch
    if torch.cuda.is_available():
        log.info("CUDA available — using GPU")
        return "cuda"
    log.warning("CUDA not available — falling back to CPU (slow for large datasets)")
    return "cpu"


def get_connection():
    return psycopg2.connect(DATABASE_URL)


def ensure_collection(qclient):
    collections = [c.name for c in qclient.get_collections().collections]
    if COLLECTION not in collections:
        qclient.create_collection(
            collection_name=COLLECTION,
            vectors_config=VectorParams(size=EMBED_DIM, distance=Distance.COSINE),
        )
        log.info(f"Created Qdrant collection '{COLLECTION}' ({EMBED_DIM}-dim cosine)")
    else:
        log.info(f"Qdrant collection '{COLLECTION}' exists")


def fetch_pending_chunks(cur):
    cur.execute(
        """
        SELECT id, document_id, page, char_start, char_end, text, entities
        FROM chunk
        WHERE qdrant_id IS NULL
        ORDER BY id
        """
    )
    return cur.fetchall()


def embed_and_upsert(chunks, model, qclient, dry_run):
    from sentence_transformers import SentenceTransformer

    if not chunks:
        log.info("No pending chunks to embed")
        return 0

    texts = [c[5] for c in chunks]
    log.info(f"Embedding {len(texts)} chunks (batch_size={BATCH_SIZE})...")

    embeddings = model.encode(texts, batch_size=BATCH_SIZE, show_progress_bar=True,
                             normalize_embeddings=True)
    if dry_run:
        log.info(f"[DRY RUN] Would upsert {len(chunks)} vectors to Qdrant")
        return len(chunks)

    points = []
    for i, (cid, doc_id, page, cs, ce, text, entities) in enumerate(chunks):
        qid = cid  # use chunk.id (bigint PK) as Qdrant point ID
        payload = {
            "document_id": str(doc_id) if doc_id else None,
            "chunk_id": cid,
            "page": page,
            "char_start": cs,
            "char_end": ce,
            "entities": [str(e) for e in (entities or [])],
        }
        points.append(
            PointStruct(id=qid, vector=embeddings[i].tolist(), payload=payload)
        )

    # Upsert in batches of 100
    for i in range(0, len(points), 100):
        batch = points[i : i + 100]
        qclient.upsert(collection_name=COLLECTION, points=batch)

    return len(points)


def update_qdrant_ids(cur, chunks, dry_run):
    if dry_run:
        log.info(f"[DRY RUN] Would update qdrant_id for {len(chunks)} chunks")
        return
    for cid, *_ in chunks:
        cur.execute("UPDATE chunk SET qdrant_id = %s WHERE id = %s", (cid, cid))


def main():
    ap = argparse.ArgumentParser(description="Embed chunks and upsert to Qdrant")
    ap.add_argument("--dry-run", action="store_true", help="Skip writes to Qdrant and Postgres")
    ap.add_argument("--batch-size", type=int, default=BATCH_SIZE, help="Embedding batch size")
    args = ap.parse_args()

    from sentence_transformers import SentenceTransformer

    device = get_device()
    log.info(f"Loading model {MODEL_NAME} on {device}...")
    model = SentenceTransformer(MODEL_NAME, device=device)

    conn = get_connection()
    cur = conn.cursor()

    pending = fetch_pending_chunks(cur)
    log.info(f"Pending chunks (qdrant_id IS NULL): {len(pending)}")

    if not pending:
        log.info("Nothing to embed — exiting")
        cur.close()
        conn.close()
        return

    qclient = QdrantClient(url=QDRANT_URL, timeout=120)
    ensure_collection(qclient)

    upserted = embed_and_upsert(pending, model, qclient, args.dry_run)

    if not args.dry_run:
        update_qdrant_ids(cur, pending, args.dry_run)
        conn.commit()
        log.info(f"Updated qdrant_id for {upserted} chunks in Postgres")

    cur.close()
    conn.close()
    log.info(f"Done — {upserted} chunks embedded and upserted")


if __name__ == "__main__":
    main()
