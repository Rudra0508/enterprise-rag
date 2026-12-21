# src/enterprise_rag/api/chat.py
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends

from enterprise_rag.api.deps import DbSession, ViewerAccess, rate_limit
from enterprise_rag.core.config import settings
from enterprise_rag.core.errors import AppError
from enterprise_rag.rag.embeddings import get_embedder
from enterprise_rag.rag.llm import LLMError, OllamaClient, get_llm
from enterprise_rag.rag.reranker import get_reranker, rerank_chunks
from enterprise_rag.rag.retrieval import retrieve
from enterprise_rag.rag.vector_store import VectorStore, get_vector_store
from enterprise_rag.schemas.auth import MessageResponse
from enterprise_rag.schemas.chat import (
    ChatRequest,
    ChatResponse,
    ChunkResponse,
    ConversationDetail,
    ConversationSummary,
    ConversationTitleUpdate,
    FeedbackRequest,
    RetrievalSummary,
    RetrieveRequest,
)
from enterprise_rag.services import chat as chat_service
from enterprise_rag.services import workspaces as workspace_service

router = APIRouter()

Store = Annotated[VectorStore, Depends(get_vector_store)]
Embedder = Annotated[object, Depends(get_embedder)]
Reranker = Annotated[object, Depends(get_reranker)]
Llm = Annotated[OllamaClient, Depends(get_llm)]


class LLMUnavailableError(AppError):
    status_code = 503
    message = "The answer service is temporarily unavailable. Please try again."


@router.post("/chat", response_model=ChatResponse, dependencies=[Depends(rate_limit("chat", 20))])
def chat(
    body: ChatRequest,
    ctx: ViewerAccess,
    db: DbSession,
    store: Store,
    embedder: Embedder,
    reranker: Reranker,
    llm: Llm,
):
    kb = workspace_service.get_knowledge_base(db, ctx.workspace.id, body.knowledge_base_id)
    try:
        conversation, reply, result = chat_service.ask(
            db, kb, ctx.user.id, body.question, body.conversation_id, store, embedder, reranker, llm
        )
    except LLMError as exc:
        raise LLMUnavailableError() from exc
    return ChatResponse(
        conversation_id=conversation.id,
        message_id=reply.id,
        answer=reply.content,
        insufficient_evidence=reply.insufficient_evidence,
        citations=reply.citations,
        retrieval_summary=RetrievalSummary(
            attempts=result.attempts,
            queries=result.queries,
            best_rerank_score=result.best_rerank_score,
            model_calls=result.model_calls,
        ),
    )


@router.post("/retrieve", response_model=list[ChunkResponse])
def search(
    body: RetrieveRequest,
    ctx: ViewerAccess,
    db: DbSession,
    store: Store,
    embedder: Embedder,
    reranker: Reranker,
):
    """Shows what the search finds, without calling the model. Useful for debugging."""
    kb = workspace_service.get_knowledge_base(db, ctx.workspace.id, body.knowledge_base_id)
    candidates = retrieve(
        store,
        embedder,
        kb.workspace_id,
        kb.id,
        body.question,
        settings.rerank_candidates,
        settings.hybrid_candidates,
    )
    chunks = rerank_chunks(reranker, body.question, candidates)
    return [
        ChunkResponse(
            chunk_id=c.id,
            score=c.score,
            rerank_score=c.rerank_score,
            rrf_score=c.rrf_score,
            keyword_rank=c.keyword_rank,
            filename=c.filename,
            page=c.page_number,
            text=c.text,
        )
        for c in chunks
    ]


@router.get("/conversations", response_model=list[ConversationSummary])
def conversations(ctx: ViewerAccess, db: DbSession):
    return chat_service.list_conversations(db, ctx.user.id, ctx.workspace.id)


@router.get("/conversations/{conversation_id}", response_model=ConversationDetail)
def conversation(conversation_id: uuid.UUID, ctx: ViewerAccess, db: DbSession):
    found = chat_service.get_conversation(db, ctx.user.id, ctx.workspace.id, conversation_id)
    return ConversationDetail(
        id=found.id,
        knowledge_base_id=found.knowledge_base_id,
        title=found.title,
        updated_at=found.updated_at,
        messages=chat_service.get_messages(db, found.id),
    )


@router.patch("/conversations/{conversation_id}", response_model=ConversationSummary)
def rename_conversation(
    conversation_id: uuid.UUID,
    payload: ConversationTitleUpdate,
    ctx: ViewerAccess,
    db: DbSession,
):
    found = chat_service.get_conversation(db, ctx.user.id, ctx.workspace.id, conversation_id)
    return chat_service.rename_conversation(db, found, payload.title)


@router.delete("/conversations/{conversation_id}", response_model=MessageResponse)
def delete_conversation(conversation_id: uuid.UUID, ctx: ViewerAccess, db: DbSession):
    found = chat_service.get_conversation(db, ctx.user.id, ctx.workspace.id, conversation_id)
    chat_service.delete_conversation(db, found)
    return MessageResponse(message="Chat deleted.")


@router.post("/messages/{message_id}/feedback", response_model=MessageResponse)
def feedback(message_id: uuid.UUID, body: FeedbackRequest, ctx: ViewerAccess, db: DbSession):
    chat_service.save_feedback(
        db, ctx.user.id, ctx.workspace.id, message_id, body.rating, body.comment
    )
    return MessageResponse(message="Thank you for your feedback.")
