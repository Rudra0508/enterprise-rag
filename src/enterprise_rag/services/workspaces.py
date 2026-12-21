# src/enterprise_rag/services/workspaces.py
import re
import secrets
import uuid
from datetime import UTC, datetime

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from enterprise_rag.core.config import settings
from enterprise_rag.core.errors import ConflictError, ForbiddenError, NotFoundError
from enterprise_rag.core.roles import Role
from enterprise_rag.db.models import (
    Conversation,
    Feedback,
    KnowledgeBase,
    Membership,
    Message,
    User,
    Workspace,
)

# ---------------------------------------------------------------- workspaces


def slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return (slug or "workspace")[:60]


def create_workspace(db: Session, user: User, name: str) -> Workspace:
    created = db.scalar(
        select(func.count()).select_from(Workspace).where(Workspace.created_by == user.id)
    )
    if (created or 0) >= settings.max_workspaces_per_user:
        raise ForbiddenError("You have reached the maximum number of workspaces.")

    workspace = Workspace(
        name=name.strip(),
        slug=f"{slugify(name)}-{secrets.token_hex(3)}",
        created_by=user.id,
    )
    db.add(workspace)
    db.flush()  # gives the workspace its id
    db.add(Membership(workspace_id=workspace.id, user_id=user.id, role=Role.ADMIN.value))
    db.commit()  # workspace and its first admin are saved together
    return workspace


def list_workspaces_for_user(db: Session, user_id: uuid.UUID) -> list[tuple[Workspace, str]]:
    rows = db.execute(
        select(Workspace, Membership.role)
        .join(Membership, Membership.workspace_id == Workspace.id)
        .where(Membership.user_id == user_id)
        .order_by(Workspace.created_at, Workspace.name)
    ).all()
    return [(workspace, role) for workspace, role in rows]


def update_workspace(db: Session, workspace: Workspace, name: str) -> Workspace:
    workspace.name = name.strip()
    db.commit()
    return workspace


def delete_workspace(db: Session, workspace: Workspace) -> None:
    conversation_ids = select(Conversation.id).where(Conversation.workspace_id == workspace.id)
    message_ids = select(Message.id).where(Message.conversation_id.in_(conversation_ids))
    db.execute(delete(Feedback).where(Feedback.message_id.in_(message_ids)))
    db.execute(delete(Message).where(Message.conversation_id.in_(conversation_ids)))
    db.execute(delete(Conversation).where(Conversation.workspace_id == workspace.id))
    db.execute(delete(KnowledgeBase).where(KnowledgeBase.workspace_id == workspace.id))
    db.execute(delete(Membership).where(Membership.workspace_id == workspace.id))
    db.delete(workspace)
    db.commit()


# ------------------------------------------------------------------- members


def get_membership(db: Session, workspace_id: uuid.UUID, user_id: uuid.UUID) -> Membership | None:
    return db.scalar(
        select(Membership).where(
            Membership.workspace_id == workspace_id, Membership.user_id == user_id
        )
    )


def list_members(db: Session, workspace_id: uuid.UUID) -> list[tuple[Membership, User]]:
    rows = db.execute(
        select(Membership, User)
        .join(User, User.id == Membership.user_id)
        .where(Membership.workspace_id == workspace_id)
        .order_by(Membership.created_at, User.email)
    ).all()
    return [(membership, user) for membership, user in rows]


def _locked_admins(db: Session, workspace_id: uuid.UUID) -> list[Membership]:
    # FOR UPDATE stops two requests from removing the last two admins at the same time
    return list(
        db.scalars(
            select(Membership)
            .where(Membership.workspace_id == workspace_id, Membership.role == Role.ADMIN.value)
            .with_for_update()
        ).all()
    )


def add_member_by_email(
    db: Session, workspace_id: uuid.UUID, email: str, role: Role
) -> tuple[Membership, User]:
    user = db.scalar(select(User).where(User.email == email.strip().lower()))
    if user is None or not user.email_verified:
        raise NotFoundError("No verified account was found for that email.")
    if get_membership(db, workspace_id, user.id) is not None:
        raise ConflictError("That user is already a member of this workspace.")

    membership = Membership(workspace_id=workspace_id, user_id=user.id, role=role.value)
    db.add(membership)
    try:
        db.commit()
    except IntegrityError:  # someone added them at the same moment
        db.rollback()
        raise ConflictError("That user is already a member of this workspace.") from None
    return membership, user


def change_role(
    db: Session, workspace_id: uuid.UUID, user_id: uuid.UUID, new_role: Role
) -> tuple[Membership, User]:
    membership = get_membership(db, workspace_id, user_id)
    user = db.get(User, user_id)
    if membership is None or user is None:
        raise NotFoundError("Member not found.")

    if membership.role == Role.ADMIN.value and new_role != Role.ADMIN:
        if len(_locked_admins(db, workspace_id)) <= 1:
            raise ConflictError("A workspace must keep at least one admin.")

    membership.role = new_role.value
    db.commit()
    return membership, user


def remove_member(db: Session, workspace_id: uuid.UUID, user_id: uuid.UUID) -> None:
    membership = get_membership(db, workspace_id, user_id)
    if membership is None:
        raise NotFoundError("Member not found.")

    if membership.role == Role.ADMIN.value and len(_locked_admins(db, workspace_id)) <= 1:
        raise ConflictError("A workspace must keep at least one admin.")

    db.delete(membership)
    db.commit()


# ----------------------------------------------------------- knowledge bases


def create_knowledge_base(
    db: Session,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    name: str,
    description: str | None,
) -> KnowledgeBase:
    kb = KnowledgeBase(
        workspace_id=workspace_id,
        name=name.strip(),
        description=description.strip() if description else None,
        created_by=user_id,
    )
    db.add(kb)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise ConflictError("A knowledge base with this name already exists.") from None
    return kb


def list_knowledge_bases(
    db: Session, workspace_id: uuid.UUID, include_archived: bool = False
) -> list[KnowledgeBase]:
    query = select(KnowledgeBase).where(KnowledgeBase.workspace_id == workspace_id)
    if not include_archived:
        query = query.where(KnowledgeBase.archived_at.is_(None))
    return list(db.scalars(query.order_by(KnowledgeBase.created_at, KnowledgeBase.name)).all())


def get_knowledge_base(db: Session, workspace_id: uuid.UUID, kb_id: uuid.UUID) -> KnowledgeBase:
    # Always filtered by workspace, so an id from another workspace is never returned
    kb = db.scalar(
        select(KnowledgeBase).where(
            KnowledgeBase.id == kb_id, KnowledgeBase.workspace_id == workspace_id
        )
    )
    if kb is None:
        raise NotFoundError("Knowledge base not found.")
    return kb


def update_knowledge_base(
    db: Session, kb: KnowledgeBase, name: str | None, description: str | None
) -> KnowledgeBase:
    if kb.archived_at is not None:
        raise ConflictError("An archived knowledge base cannot be edited.")
    if name is not None:
        kb.name = name.strip()
    if description is not None:
        kb.description = description.strip() or None
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise ConflictError("A knowledge base with this name already exists.") from None
    return kb


def archive_knowledge_base(db: Session, kb: KnowledgeBase) -> KnowledgeBase:
    if kb.archived_at is None:
        kb.archived_at = datetime.now(UTC)
        db.commit()
    return kb


def delete_knowledge_base(db: Session, kb: KnowledgeBase) -> None:
    conversation_ids = select(Conversation.id).where(Conversation.knowledge_base_id == kb.id)
    message_ids = select(Message.id).where(Message.conversation_id.in_(conversation_ids))
    db.execute(delete(Feedback).where(Feedback.message_id.in_(message_ids)))
    db.execute(delete(Message).where(Message.conversation_id.in_(conversation_ids)))
    db.execute(delete(Conversation).where(Conversation.knowledge_base_id == kb.id))
    db.delete(kb)
    db.commit()
