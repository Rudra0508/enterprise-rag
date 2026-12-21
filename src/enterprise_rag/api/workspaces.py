# src/enterprise_rag/api/workspaces.py
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status

from enterprise_rag.api.deps import (
    AdminAccess,
    CurrentUser,
    DbSession,
    ViewerAccess,
    rate_limit,
)
from enterprise_rag.core.config import settings
from enterprise_rag.core.errors import ForbiddenError
from enterprise_rag.core.roles import Role
from enterprise_rag.db.models import Membership, User, Workspace
from enterprise_rag.rag.vector_store import VectorStore, get_vector_store
from enterprise_rag.schemas.auth import MessageResponse
from enterprise_rag.schemas.workspaces import (
    AddMemberRequest,
    ChangeRoleRequest,
    MemberResponse,
    WorkspaceCreate,
    WorkspaceResponse,
    WorkspaceUpdate,
)
from enterprise_rag.services import documents as document_service
from enterprise_rag.services import workspaces as workspace_service

router = APIRouter()
Store = Annotated[VectorStore, Depends(get_vector_store)]


def _workspace_response(workspace: Workspace, role: Role | str) -> WorkspaceResponse:
    return WorkspaceResponse(
        id=workspace.id,
        name=workspace.name,
        slug=workspace.slug,
        role=Role(role),
        created_at=workspace.created_at,
    )


def _member_response(membership: Membership, user: User) -> MemberResponse:
    return MemberResponse(
        user_id=user.id,
        email=user.email,
        display_name=user.display_name,
        role=Role(membership.role),
        joined_at=membership.created_at,
    )


@router.post("", response_model=WorkspaceResponse, status_code=status.HTTP_201_CREATED)
def create_workspace(payload: WorkspaceCreate, user: CurrentUser, db: DbSession):
    """Create a workspace. The creator becomes its first admin."""
    workspace = workspace_service.create_workspace(db, user, payload.name)
    return _workspace_response(workspace, Role.ADMIN)


@router.get("", response_model=list[WorkspaceResponse])
def list_my_workspaces(user: CurrentUser, db: DbSession):
    """Every workspace the logged-in user belongs to, with their role in each."""
    return [
        _workspace_response(workspace, role)
        for workspace, role in workspace_service.list_workspaces_for_user(db, user.id)
    ]


@router.get("/{workspace_id}", response_model=WorkspaceResponse)
def get_workspace(ctx: ViewerAccess):
    return _workspace_response(ctx.workspace, ctx.role)


@router.patch("/{workspace_id}", response_model=WorkspaceResponse)
def rename_workspace(payload: WorkspaceUpdate, ctx: AdminAccess, db: DbSession):
    workspace = workspace_service.update_workspace(db, ctx.workspace, payload.name)
    return _workspace_response(workspace, ctx.role)


@router.delete("/{workspace_id}", response_model=MessageResponse)
def delete_workspace(ctx: AdminAccess, db: DbSession, store: Store):
    """Delete a workspace and clean its indexed chunks and uploaded files."""
    for kb in workspace_service.list_knowledge_bases(db, ctx.workspace.id, include_archived=True):
        for document in document_service.list_documents(db, kb.id):
            document_service.delete_document(db, document, store)
    workspace_service.delete_workspace(db, ctx.workspace)
    return MessageResponse(message="Workspace deleted.")


@router.get("/{workspace_id}/members", response_model=list[MemberResponse])
def list_members(ctx: ViewerAccess, db: DbSession):
    return [
        _member_response(membership, user)
        for membership, user in workspace_service.list_members(db, ctx.workspace.id)
    ]


@router.post(
    "/{workspace_id}/members",
    response_model=MemberResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit("add_member", settings.auth_rate_limit_per_minute))],
)
def add_member(payload: AddMemberRequest, ctx: AdminAccess, db: DbSession):
    """Admins add an existing, verified user by email."""
    membership, user = workspace_service.add_member_by_email(
        db, ctx.workspace.id, payload.email, payload.role
    )
    return _member_response(membership, user)


@router.patch("/{workspace_id}/members/{user_id}", response_model=MemberResponse)
def change_member_role(
    user_id: uuid.UUID, payload: ChangeRoleRequest, ctx: AdminAccess, db: DbSession
):
    membership, user = workspace_service.change_role(db, ctx.workspace.id, user_id, payload.role)
    return _member_response(membership, user)


@router.delete("/{workspace_id}/members/{user_id}", response_model=MessageResponse)
def remove_member(user_id: uuid.UUID, ctx: ViewerAccess, db: DbSession):
    """Admins can remove anyone. Any member can remove themselves (leave)."""
    if user_id != ctx.user.id and ctx.role != Role.ADMIN:
        raise ForbiddenError("Only admins can remove other members.")
    workspace_service.remove_member(db, ctx.workspace.id, user_id)
    return MessageResponse(message="Member removed.")
