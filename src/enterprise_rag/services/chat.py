# src/enterprise_rag/services/chat.py
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from enterprise_rag.agents.rag_graph import RagResult, run_rag
from enterprise_rag.core.errors import NotFoundError
from enterprise_rag.db.models import Conversation, Feedback, KnowledgeBase, Message


def get_conversation(
    db: Session, user_id: uuid.UUID, workspace_id: uuid.UUID, conversation_id: uuid.UUID
) -> Conversation:
    # conversations are private: another member's id looks the same as a missing one
    conversation = db.scalar(
        select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.user_id == user_id,
            Conversation.workspace_id == workspace_id,
        )
    )
    if conversation is None:
        raise NotFoundError("Conversation not found.")
    return conversation


def list_conversations(db: Session, user_id: uuid.UUID, workspace_id: uuid.UUID):
    query = select(Conversation).where(
        Conversation.user_id == user_id, Conversation.workspace_id == workspace_id
    )
    return list(db.scalars(query.order_by(Conversation.updated_at.desc())).all())


def get_messages(db: Session, conversation_id: uuid.UUID) -> list[Message]:
    query = select(Message).where(Message.conversation_id == conversation_id)
    return list(db.scalars(query.order_by(Message.created_at)).all())


def rename_conversation(db: Session, conversation: Conversation, title: str) -> Conversation:
    conversation.title = title.strip()
    db.commit()
    return conversation


def delete_conversation(db: Session, conversation: Conversation) -> None:
    message_ids = select(Message.id).where(Message.conversation_id == conversation.id)
    db.execute(delete(Feedback).where(Feedback.message_id.in_(message_ids)))
    db.execute(delete(Message).where(Message.conversation_id == conversation.id))
    db.delete(conversation)
    db.commit()


def ask(
    db: Session,
    kb: KnowledgeBase,
    user_id: uuid.UUID,
    question: str,
    conversation_id: uuid.UUID | None,
    store,
    embedder,
    reranker,
    llm,
) -> tuple[Conversation, Message, RagResult]:
    conversation, history = None, []
    if conversation_id is not None:
        conversation = get_conversation(db, user_id, kb.workspace_id, conversation_id)
        if conversation.knowledge_base_id != kb.id:
            raise NotFoundError("Conversation not found.")
        recent = get_messages(db, conversation.id)[-6:]  # last three question/answer pairs
        history = [("User" if m.role == "user" else "Assistant", m.content) for m in recent]

    # may raise LLMError: then nothing is saved
    result = run_rag(question, history, kb.workspace_id, kb.id, store, embedder, reranker, llm)
    answer = result.answer

    now = datetime.now(UTC)
    if conversation is None:
        conversation = Conversation(
            workspace_id=kb.workspace_id,
            knowledge_base_id=kb.id,
            user_id=user_id,
            title=question[:60],
        )
        db.add(conversation)
        db.flush()
    conversation.updated_at = now
    db.add(Message(conversation_id=conversation.id, role="user", content=question, created_at=now))
    reply = Message(
        conversation_id=conversation.id,
        role="assistant",
        content=answer.text,
        citations=answer.citations,
        insufficient_evidence=answer.insufficient,
        created_at=now + timedelta(milliseconds=1),  # keeps the order stable
    )
    db.add(reply)
    db.commit()
    return conversation, reply, result


def save_feedback(
    db: Session,
    user_id: uuid.UUID,
    workspace_id: uuid.UUID,
    message_id: uuid.UUID,
    rating: int,
    comment: str | None,
) -> None:
    message = db.scalar(
        select(Message)
        .join(Conversation, Conversation.id == Message.conversation_id)
        .where(
            Message.id == message_id,
            Message.role == "assistant",
            Conversation.user_id == user_id,
            Conversation.workspace_id == workspace_id,
        )
    )
    if message is None:
        raise NotFoundError("Message not found.")
    feedback = db.scalar(
        select(Feedback).where(Feedback.message_id == message_id, Feedback.user_id == user_id)
    )
    if feedback is None:
        feedback = Feedback(message_id=message_id, user_id=user_id, rating=rating)
        db.add(feedback)
    feedback.rating, feedback.comment = rating, comment
    db.commit()
