# src/enterprise_rag/services/documents.py
import hashlib
import io
import logging
import uuid
import zipfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from enterprise_rag.core.config import settings
from enterprise_rag.core.errors import AppError, ConflictError, NotFoundError
from enterprise_rag.core.timeutil import as_utc
from enterprise_rag.db.models import Document, IngestionJob, KnowledgeBase
from enterprise_rag.rag.ingestion import file_path

logger = logging.getLogger("enterprise_rag")

MIME_TYPES = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".txt": "text/plain",
}


class FileTooLargeError(AppError):
    status_code = 413
    message = "The file is too large."


def validate_file(filename: str, data: bytes) -> str:
    """Check the real content, not just the name. Returns the extension."""
    extension = Path(filename).suffix.lower()
    if extension not in MIME_TYPES:
        raise AppError("Only PDF, DOCX and TXT files are supported.")
    if not data:
        raise AppError("The file is empty.")
    if len(data) > settings.max_upload_mb * 1024 * 1024:
        raise FileTooLargeError()

    valid = True
    if extension == ".pdf":
        valid = data.startswith(b"%PDF-")
    elif extension == ".docx":
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                unpacked = sum(i.file_size for i in archive.infolist())
                valid = "word/document.xml" in archive.namelist() and unpacked < 200 * 1024 * 1024
        except zipfile.BadZipFile:
            valid = False
    else:
        try:
            valid = "\x00" not in data.decode("utf-8-sig")
        except UnicodeDecodeError:
            valid = False
    if not valid:
        raise AppError("The file content does not match its type.")
    return extension


def _queue_or_fail(db: Session, document: Document, enqueue) -> None:
    try:
        enqueue(str(document.id))
    except Exception:
        logger.exception("Could not queue document_id=%s", document.id)
        document.status, document.error = "failed", "Could not start processing. Please retry."
        db.commit()


def upload_document(
    db: Session, kb: KnowledgeBase, user_id: uuid.UUID, filename: str, data: bytes, enqueue
) -> Document:
    if kb.archived_at is not None:
        raise ConflictError("You cannot upload to an archived knowledge base.")
    filename = Path(filename.replace("\\", "/")).name.replace("\x00", "")
    extension = validate_file(filename, data)
    if len(filename) > 255:
        filename = filename[: 255 - len(extension)] + extension

    document = Document(
        id=uuid.uuid4(),
        workspace_id=kb.workspace_id,
        knowledge_base_id=kb.id,
        filename=filename,
        mime_type=MIME_TYPES[extension],
        size_bytes=len(data),
        checksum=hashlib.sha256(data).hexdigest(),
        status="uploaded",
        uploaded_by=user_id,
    )
    db.add(document)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise ConflictError("This file is already in the knowledge base.") from None

    path = file_path(document)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        path.write_bytes(data)
        db.commit()
    except Exception:
        path.unlink(missing_ok=True)
        raise
    _queue_or_fail(db, document, enqueue)
    return document


def list_documents(db: Session, kb_id: uuid.UUID) -> list[Document]:
    query = select(Document).where(Document.knowledge_base_id == kb_id)
    return list(db.scalars(query.order_by(Document.created_at, Document.filename)).all())


def get_document(db: Session, kb_id: uuid.UUID, document_id: uuid.UUID) -> Document:
    document = db.scalar(
        select(Document).where(Document.id == document_id, Document.knowledge_base_id == kb_id)
    )
    if document is None:
        raise NotFoundError("Document not found.")
    return document


def _is_stuck(db: Session, document: Document) -> bool:
    started = db.scalar(
        select(func.max(IngestionJob.started_at)).where(IngestionJob.document_id == document.id)
    )
    limit = timedelta(seconds=settings.ingestion_timeout_seconds)
    return started is not None and datetime.now(UTC) - as_utc(started) > limit


def retry_document(db: Session, document: Document, enqueue) -> Document:
    stuck = document.status == "processing" and _is_stuck(db, document)
    if document.status not in ("failed", "uploaded") and not stuck:
        raise ConflictError("Only failed or stuck documents can be retried.")
    document.status, document.error = "uploaded", None
    db.commit()
    _queue_or_fail(db, document, enqueue)
    return document


def delete_document(db: Session, document: Document, store) -> None:
    document.status = "deleting"
    db.commit()  # if a later step fails, calling delete again finishes the job
    store.delete_document(document.id)
    file_path(document).unlink(missing_ok=True)
    db.execute(delete(IngestionJob).where(IngestionJob.document_id == document.id))
    db.delete(document)
    db.commit()
