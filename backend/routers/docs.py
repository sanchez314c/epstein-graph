"""Document endpoints: metadata, page text, PDF stream, download."""

from __future__ import annotations

import os
import uuid

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, StreamingResponse

from backend.db import get_pool
from backend.models import Document, DocumentPage, EntityBrief

router = APIRouter(prefix="/api/doc", tags=["documents"])


@router.get("/{doc_id}", response_model=Document, summary="Document metadata by ID")
async def get_document(doc_id: uuid.UUID) -> Document:
    """Return metadata for a single document."""
    pool = get_pool()
    row = await pool.fetchrow("SELECT * FROM document WHERE id = $1", doc_id)
    if not row:
        raise HTTPException(status_code=404, detail="Document not found")
    return Document(**{k: row[k] for k in Document.model_fields if k in row.keys()})


@router.get("/{doc_id}/page/{page_num}", response_model=DocumentPage, summary="Page text with entities")
async def get_document_page(doc_id: uuid.UUID, page_num: int) -> DocumentPage:
    """Return text and entities for a specific page of a document."""
    pool = get_pool()

    doc = await pool.fetchrow("SELECT id FROM document WHERE id = $1", doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    chunk = await pool.fetchrow(
        "SELECT text, entities FROM chunk WHERE document_id = $1 AND page = $2 "
        "ORDER BY char_start LIMIT 1",
        doc_id, page_num,
    )
    if not chunk:
        raise HTTPException(status_code=404, detail="Page not found")

    entity_ids = chunk["entities"] or []
    entity_rows = await pool.fetch(
        "SELECT id, canonical_name, aliases, type, slug, status, named_in_docs, accused, convicted "
        "FROM entity WHERE id = ANY($1)",
        entity_ids,
    ) if entity_ids else []
    entities = [EntityBrief(**dict(r)) for r in entity_rows]

    return DocumentPage(
        document_id=doc_id,
        page=page_num,
        text=chunk["text"],
        entities=entities,
    )


@router.get("/{doc_id}/pdf", summary="Stream raw PDF file")
async def stream_pdf(doc_id: uuid.UUID) -> StreamingResponse:
    """Stream the raw PDF file for inline display."""
    pool = get_pool()
    row = await pool.fetchrow("SELECT path, title FROM document WHERE id = $1", doc_id)
    if not row:
        raise HTTPException(status_code=404, detail="Document not found")

    file_path = row["path"]
    if not os.path.isfile(file_path):
        raise HTTPException(status_code=404, detail="PDF file not found on disk")

    def iter_file():
        with open(file_path, "rb") as f:
            while chunk := f.read(65536):
                yield chunk

    return StreamingResponse(
        iter_file(),
        media_type="application/pdf",
        headers={"Content-Disposition": f"inline; filename=\"{row['title'] or doc_id}.pdf\""},
    )


@router.get("/{doc_id}/download", summary="Download PDF file")
async def download_pdf(doc_id: uuid.UUID) -> FileResponse:
    """Force-download the PDF file."""
    pool = get_pool()
    row = await pool.fetchrow("SELECT path, title FROM document WHERE id = $1", doc_id)
    if not row:
        raise HTTPException(status_code=404, detail="Document not found")

    file_path = row["path"]
    if not os.path.isfile(file_path):
        raise HTTPException(status_code=404, detail="PDF file not found on disk")

    filename = f"{row['title'] or doc_id}.pdf"
    return FileResponse(file_path, media_type="application/pdf", filename=filename)
