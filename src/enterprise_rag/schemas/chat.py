# src/enterprise_rag/schemas/chat.py
import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ChatRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    knowledge_base_id: uuid.UUID
    question: str = Field(min_length=1, max_length=1000)
    conversation_id: uuid.UUID | None = None


class ConversationTitleUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    title: str = Field(min_length=1, max_length=200)


class RetrieveRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    knowledge_base_id: uuid.UUID
    question: str = Field(min_length=1, max_length=1000)


class Citation(BaseModel):
    document_id: uuid.UUID
    filename: str
    page: int | None
    heading: str | None
    chunk_id: str
    quote: str


class RetrievalSummary(BaseModel):
    attempts: int  # searches made (1 = no retry was needed)
    queries: list[str]  # the search queries used, in order
    best_rerank_score: float | None
    model_calls: int


class ChatResponse(BaseModel):
    conversation_id: uuid.UUID
    message_id: uuid.UUID
    answer: str
    insufficient_evidence: bool
    citations: list[Citation]
    retrieval_summary: RetrievalSummary


class ChunkResponse(BaseModel):
    chunk_id: str
    score: float | None  # meaning similarity
    rerank_score: float | None
    rrf_score: float  # combined rank score
    keyword_rank: int | None  # position in the keyword search, if found there
    filename: str
    page: int | None
    text: str


class MessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    role: str
    content: str
    citations: list[Citation]
    insufficient_evidence: bool
    created_at: datetime


class ConversationSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    knowledge_base_id: uuid.UUID
    title: str
    updated_at: datetime


class ConversationDetail(ConversationSummary):
    messages: list[MessageResponse]


class FeedbackRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    rating: Literal[1, -1]  # 1 = thumbs up, -1 = thumbs down
    comment: str | None = Field(default=None, max_length=500)
