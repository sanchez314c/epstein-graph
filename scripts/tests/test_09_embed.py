"""Tests for 09_embed_chunks.py — verify embedding + Qdrant upsert payload shape."""

import sys
import os
from pathlib import Path
from unittest.mock import MagicMock, patch
import numpy as np
import pytest

SCRIPTS_DIR = Path(__file__).resolve().parent.parent


def _import_script(name):
    """Import a numbered script by filename (handles numeric prefixes)."""
    import importlib.util
    path = SCRIPTS_DIR / name
    spec = importlib.util.spec_from_file_location(name.replace(".", "_"), path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class TestEmbedChunks:
    """Test suite for chunk embedding pipeline."""

    def _make_chunk_row(self, cid=1, doc_id=None, page=1, cs=0, ce=100,
                        text="Some text", entities=None):
        return (cid, doc_id, page, cs, ce, text, entities or [])

    def test_fetch_pending_skips_embedded(self):
        """Chunks with qdrant_id set should not be fetched."""
        mod = _import_script("09_embed_chunks.py")
        mock_cur = MagicMock()
        mock_cur.fetchall.return_value = []
        mock_cur.execute.return_value = None

        result = mod.fetch_pending_chunks(mock_cur)
        assert result == []
        mock_cur.execute.assert_called_once()
        sql = mock_cur.execute.call_args[0][0]
        assert "qdrant_id IS NULL" in sql

    @patch("qdrant_client.QdrantClient")
    def test_upsert_payload_shape(self, mock_qclass):
        """Verify Qdrant upsert gets correct payload fields."""
        import uuid
        mod = _import_script("09_embed_chunks.py")

        doc_uuid = str(uuid.uuid4())
        ent_uuid = str(uuid.uuid4())
        chunks = [
            self._make_chunk_row(cid=10, doc_id=doc_uuid, page=5, cs=100,
                                 ce=200, text="test chunk", entities=[ent_uuid]),
        ]

        mock_model = MagicMock()
        mock_model.encode.return_value = np.random.rand(1, 768)

        mock_qclient = MagicMock()
        mock_qclass.return_value = mock_qclient
        mock_qclient.get_collections.return_value = MagicMock(collections=[])

        result = mod.embed_and_upsert(chunks, mock_model, mock_qclient, dry_run=False)

        assert result == 1
        mock_qclient.upsert.assert_called_once()
        points = mock_qclient.upsert.call_args[1]["points"]
        assert len(points) == 1
        p = points[0]
        assert p.id == 10
        assert len(p.vector) == 768
        assert p.payload["document_id"] == doc_uuid
        assert p.payload["chunk_id"] == 10
        assert p.payload["page"] == 5
        assert p.payload["char_start"] == 100
        assert p.payload["char_end"] == 200
        assert p.payload["entities"] == [ent_uuid]

    def test_empty_chunks_handled(self):
        """No chunks = no error, returns 0."""
        mod = _import_script("09_embed_chunks.py")
        mock_model = MagicMock()
        mock_qclient = MagicMock()
        result = mod.embed_and_upsert([], mock_model, mock_qclient, dry_run=False)
        assert result == 0

    def test_dry_run_skips_writes(self):
        """Dry run should not call Qdrant upsert."""
        mod = _import_script("09_embed_chunks.py")
        chunks = [self._make_chunk_row()]
        mock_model = MagicMock()
        mock_model.encode.return_value = np.random.rand(1, 768)
        mock_qclient = MagicMock()

        result = mod.embed_and_upsert(chunks, mock_model, mock_qclient, dry_run=True)
        assert result == 1
        mock_qclient.upsert.assert_not_called()

    def test_collection_created_if_missing(self):
        """ensure_collection should create collection if it doesn't exist."""
        mod = _import_script("09_embed_chunks.py")

        mock_qclient = MagicMock()
        mock_qclient.get_collections.return_value = MagicMock(collections=[])
        mod.ensure_collection(mock_qclient)
        mock_qclient.create_collection.assert_called_once()
        call_kwargs = mock_qclient.create_collection.call_args[1]
        assert call_kwargs["collection_name"] == "chunks"
        assert call_kwargs["vectors_config"].size == 768

    def test_collection_skipped_if_exists(self):
        """ensure_collection should not create if already exists."""
        mod = _import_script("09_embed_chunks.py")

        from qdrant_client.models import CollectionDescription
        mock_qclient = MagicMock()
        mock_qclient.get_collections.return_value = MagicMock(
            collections=[CollectionDescription(name="chunks")]
        )
        mod.ensure_collection(mock_qclient)
        mock_qclient.create_collection.assert_not_called()
