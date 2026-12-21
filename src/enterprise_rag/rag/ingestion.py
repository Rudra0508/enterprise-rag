# src/enterprise_rag/rag/ingestion.py
"""The background job: parse -> chunk -> embed -> index."""

import hashlib
import logging
import uuid
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from enterprise_rag.core.config import settings
from enterprise_rag.db.models import Document, IngestionJob
from enterprise_rag.db.session import SessionLocal
from enterprise_rag.rag.chunking import chunk_blocks
from enterprise_rag.rag.embeddings import get_embedder
from enterprise_rag.rag.parsing import ParseError, parse_file
from enterprise_rag.rag.vector_store import get_vector_store

logger = logging.getLogger("enterprise_rag")


def file_path(document: Document) -> Path:
    # built only from our own ids, never from the uploaded filename
    extension = Path(document.filename).suffix.lower()
    return Path(settings.upload_dir) / f"{document.id}{extension}"


def run_ingestion(db: Session, document_id: uuid.UUID, store, embedder) -> None:
    document = db.get(Document, document_id)
    if document is None or document.status in ("deleting", "indexed"):
        return
    attempts = db.scalars(
        select(IngestionJob.attempt).where(IngestionJob.document_id == document_id)
    ).all()
    job = IngestionJob(
        document_id=document_id, status="processing", attempt=max(attempts, default=0) + 1
    )
    db.add(job)
    document.status, document.error = "processing", None
    db.commit()

    try:
        path = file_path(document)
        blocks = parse_file(path, path.suffix)
        chunks = chunk_blocks(blocks, settings.chunk_size, settings.chunk_overlap)
        texts = [c.text for c in chunks]
        vectors, keyword_vectors = embedder.embed(texts), embedder.embed_sparse(texts)
        payloads = [
            {
                "workspace_id": str(document.workspace_id),
                "knowledge_base_id": str(document.knowledge_base_id),
                "document_id": str(document.id),
                "filename": document.filename,
                "page_number": c.page,
                "heading": c.heading,
                "chunk_index": i,
                "content_hash": hashlib.sha256(c.text.encode()).hexdigest(),
                "embedding_model": settings.embedding_model,
                "text": c.text,
            }
            for i, c in enumerate(chunks)
        ]
        store.delete_document(document.id)
        store.upsert(document.id, vectors, keyword_vectors, payloads)
    except Exception as exc:
        known = isinstance(exc, ParseError)
        logger.exception("Ingestion failed document_id=%s", document_id)
        db.rollback()
        _finish(
            db,
            store,
            document_id,
            job.id,
            "failed",
            error=str(exc) if known else "Processing failed. Please retry.",
            error_code="parse_error" if known else "internal_error",
        )
        if not known:
            raise  # lets the queue retry temporary problems, such as Qdrant being down
        return

    pages = [b.page for b in blocks if b.page]
    _finish(
        db,
        store,
        document_id,
        job.id,
        "indexed",
        chunk_count=len(chunks),
        page_count=max(pages, default=None),
    )


def _finish(db, store, document_id, job_id, status, error=None, error_code=None, **counts):
    # read again with a lock: the user may have deleted the document while we worked
    document = db.scalar(
        select(Document)
        .where(Document.id == document_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if document is None or document.status == "deleting":
        db.rollback()
        store.delete_document(document_id)
        return
    document.status, document.error = status, error
    for name, value in counts.items():
        setattr(document, name, value)
    job = db.get(IngestionJob, job_id)
    job.status, job.error_code, job.completed_at = status, error_code, datetime.now(UTC)
    db.commit()


def ingest_document(document_id: str) -> None:
    """Entry point used by the RQ worker."""
    with SessionLocal() as db:
        run_ingestion(db, uuid.UUID(document_id), get_vector_store(), get_embedder())
