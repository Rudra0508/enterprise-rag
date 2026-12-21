# src/enterprise_rag/api/documents.py
import uuid
from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, Depends, UploadFile, status

from enterprise_rag.api.deps import DbSession, EditorAccess, ViewerAccess, rate_limit
from enterprise_rag.core.config import settings
from enterprise_rag.core.queue import get_enqueuer
from enterprise_rag.rag.vector_store import VectorStore, get_vector_store
from enterprise_rag.schemas.auth import MessageResponse
from enterprise_rag.schemas.documents import DocumentResponse
from enterprise_rag.services import documents as document_service
from enterprise_rag.services import workspaces as workspace_service

router = APIRouter()

Enqueuer = Annotated[Callable[[str], None], Depends(get_enqueuer)]
Store = Annotated[VectorStore, Depends(get_vector_store)]


def _kb(db, ctx, kb_id: uuid.UUID):
    # always checked against the workspace, so another workspace's ids give 404
    return workspace_service.get_knowledge_base(db, ctx.workspace.id, kb_id)


@router.post(
    "",
    response_model=DocumentResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(rate_limit("upload", 30))],
)
def upload(kb_id: uuid.UUID, file: UploadFile, ctx: EditorAccess, db: DbSession, enqueue: Enqueuer):
    kb = _kb(db, ctx, kb_id)
    data = file.file.read(settings.max_upload_mb * 1024 * 1024 + 1)  # never read unlimited
    return document_service.upload_document(db, kb, ctx.user.id, file.filename or "", data, enqueue)


@router.get("", response_model=list[DocumentResponse])
def list_all(kb_id: uuid.UUID, ctx: ViewerAccess, db: DbSession):
    return document_service.list_documents(db, _kb(db, ctx, kb_id).id)


@router.get("/{document_id}", response_model=DocumentResponse)
def get_one(kb_id: uuid.UUID, document_id: uuid.UUID, ctx: ViewerAccess, db: DbSession):
    return document_service.get_document(db, _kb(db, ctx, kb_id).id, document_id)


@router.post("/{document_id}/retry", response_model=DocumentResponse)
def retry(
    kb_id: uuid.UUID,
    document_id: uuid.UUID,
    ctx: EditorAccess,
    db: DbSession,
    enqueue: Enqueuer,
):
    document = document_service.get_document(db, _kb(db, ctx, kb_id).id, document_id)
    return document_service.retry_document(db, document, enqueue)


@router.delete("/{document_id}", response_model=MessageResponse)
def remove(
    kb_id: uuid.UUID, document_id: uuid.UUID, ctx: EditorAccess, db: DbSession, store: Store
):
    document = document_service.get_document(db, _kb(db, ctx, kb_id).id, document_id)
    document_service.delete_document(db, document, store)
    return MessageResponse(message="Document deleted.")
