# src/enterprise_rag/api/knowledge_bases.py
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status

from enterprise_rag.api.deps import DbSession, EditorAccess, ViewerAccess
from enterprise_rag.db.models import KnowledgeBase
from enterprise_rag.rag.vector_store import VectorStore, get_vector_store
from enterprise_rag.schemas.auth import MessageResponse
from enterprise_rag.schemas.workspaces import (
    KnowledgeBaseCreate,
    KnowledgeBaseResponse,
    KnowledgeBaseUpdate,
)
from enterprise_rag.services import documents as document_service
from enterprise_rag.services import workspaces as workspace_service

router = APIRouter()
Store = Annotated[VectorStore, Depends(get_vector_store)]


def _kb_response(kb: KnowledgeBase) -> KnowledgeBaseResponse:
    return KnowledgeBaseResponse(
        id=kb.id,
        workspace_id=kb.workspace_id,
        name=kb.name,
        description=kb.description,
        archived=kb.archived_at is not None,
        created_at=kb.created_at,
    )


@router.post("", response_model=KnowledgeBaseResponse, status_code=status.HTTP_201_CREATED)
def create_knowledge_base(payload: KnowledgeBaseCreate, ctx: EditorAccess, db: DbSession):
    kb = workspace_service.create_knowledge_base(
        db, ctx.workspace.id, ctx.user.id, payload.name, payload.description
    )
    return _kb_response(kb)


@router.get("", response_model=list[KnowledgeBaseResponse])
def list_knowledge_bases(ctx: ViewerAccess, db: DbSession, include_archived: bool = False):
    kbs = workspace_service.list_knowledge_bases(db, ctx.workspace.id, include_archived)
    return [_kb_response(kb) for kb in kbs]


@router.get("/{kb_id}", response_model=KnowledgeBaseResponse)
def get_knowledge_base(kb_id: uuid.UUID, ctx: ViewerAccess, db: DbSession):
    return _kb_response(workspace_service.get_knowledge_base(db, ctx.workspace.id, kb_id))


@router.patch("/{kb_id}", response_model=KnowledgeBaseResponse)
def update_knowledge_base(
    kb_id: uuid.UUID, payload: KnowledgeBaseUpdate, ctx: EditorAccess, db: DbSession
):
    kb = workspace_service.get_knowledge_base(db, ctx.workspace.id, kb_id)
    kb = workspace_service.update_knowledge_base(db, kb, payload.name, payload.description)
    return _kb_response(kb)


@router.post("/{kb_id}/archive", response_model=KnowledgeBaseResponse)
def archive_knowledge_base(kb_id: uuid.UUID, ctx: EditorAccess, db: DbSession):
    kb = workspace_service.get_knowledge_base(db, ctx.workspace.id, kb_id)
    return _kb_response(workspace_service.archive_knowledge_base(db, kb))


@router.delete("/{kb_id}", response_model=MessageResponse)
def delete_knowledge_base(
    kb_id: uuid.UUID,
    ctx: EditorAccess,
    db: DbSession,
    store: Store,
):
    kb = workspace_service.get_knowledge_base(db, ctx.workspace.id, kb_id)
    for document in document_service.list_documents(db, kb.id):
        document_service.delete_document(db, document, store)
    workspace_service.delete_knowledge_base(db, kb)
    return MessageResponse(message="Knowledge base deleted.")
