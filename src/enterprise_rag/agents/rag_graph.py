# src/enterprise_rag/agents/rag_graph.py
"""The question-answering workflow as an explicit LangGraph graph.

start -> rewrite? -> retrieve+rerank -> strong evidence? -> answer
            ^                |
            |   weak, retries left
            +-- rewrite <----+      (no retries left, or no new query) -> give up
"""

import re
import uuid
from dataclasses import dataclass
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from enterprise_rag.core.config import settings
from enterprise_rag.rag.answering import NOT_ENOUGH_EVIDENCE, Answer, answer_question
from enterprise_rag.rag.rerank_helpers import strong_chunks
from enterprise_rag.rag.reranker import rerank_chunks
from enterprise_rag.rag.retrieval import RetrievedChunk, retrieve
from enterprise_rag.rag.rewriting import rewrite_query

MAX_MODEL_CALLS = 4  # rewrite + up to 2 retry rewrites + the answer
_CONTEXTUAL_FOLLOW_UP = re.compile(
    r"^(?:and|also|what about|how about|for that)\b|"
    r"\b(?:it|that|those|these|they|them|there|same|former|latter)\b",
    re.IGNORECASE,
)


def needs_context_rewrite(question: str, history: list[tuple[str, str]]) -> bool:
    """Only spend a model call rewriting a follow-up when it refers to prior context."""
    return bool(history) and bool(_CONTEXTUAL_FOLLOW_UP.search(question.strip()))


class RagState(TypedDict):
    queries: list[str]  # every search query used, in order
    chunks: list[RetrievedChunk]  # the chunks that passed the relevance check
    best_score: float | None
    model_calls: int
    stalled: bool  # the model could not suggest a new query
    answer: Answer | None


@dataclass
class RagResult:
    answer: Answer
    attempts: int
    queries: list[str]
    best_rerank_score: float | None
    model_calls: int


def run_rag(
    question: str,
    history: list[tuple[str, str]],
    workspace_id: uuid.UUID,
    kb_id: uuid.UUID,
    store,
    embedder,
    reranker,
    llm,
) -> RagResult:
    rewrite_first = needs_context_rewrite(question, history)

    def rewrite(state: RagState) -> dict:
        new = rewrite_query(llm, question, history, state["queries"])
        calls = state["model_calls"] + 1
        if new:
            return {"queries": [*state["queries"], new], "model_calls": calls, "stalled": False}
        if not state["queries"]:  # the first search falls back to the original question
            return {"queries": [question], "model_calls": calls, "stalled": False}
        return {"model_calls": calls, "stalled": True}

    def search(state: RagState) -> dict:
        query = state["queries"][-1]
        candidates = retrieve(
            store, embedder, workspace_id, kb_id, query,
            settings.rerank_candidates, settings.hybrid_candidates,
        )  # fmt: skip
        ranked = rerank_chunks(reranker, query, candidates)
        best = ranked[0].rerank_score if ranked else None
        return {"chunks": strong_chunks(ranked), "best_score": best}

    def answer(state: RagState) -> dict:
        reply = answer_question(llm, question, state["chunks"], history)
        return {"answer": reply, "model_calls": state["model_calls"] + 1}

    def give_up(state: RagState) -> dict:
        return {"answer": Answer(NOT_ENOUGH_EVIDENCE, True, [])}

    def after_rewrite(state: RagState) -> str:
        return "give_up" if state["stalled"] else "search"

    def after_search(state: RagState) -> str:
        if state["chunks"]:
            return "answer"
        retries_used = len(state["queries"]) - 1
        can_retry = (
            retries_used < settings.max_retrieval_retries
            and state["model_calls"] + 2
            <= MAX_MODEL_CALLS  # one call to rewrite, one kept to answer
        )
        return "rewrite" if can_retry else "give_up"

    graph = StateGraph(RagState)
    for name, node in (
        ("rewrite", rewrite),
        ("search", search),
        ("answer", answer),
        ("give_up", give_up),
    ):
        graph.add_node(name, node)
    graph.add_conditional_edges(START, lambda s: "rewrite" if rewrite_first else "search")
    graph.add_conditional_edges("rewrite", after_rewrite, ["search", "give_up"])
    graph.add_conditional_edges("search", after_search, ["answer", "rewrite", "give_up"])
    graph.add_edge("answer", END)
    graph.add_edge("give_up", END)

    final = graph.compile().invoke(
        {
            "queries": [] if rewrite_first else [question],
            "chunks": [],
            "best_score": None,
            "model_calls": 0,
            "stalled": False,
            "answer": None,
        }
    )
    return RagResult(
        answer=final["answer"],
        attempts=len(final["queries"]),
        queries=final["queries"],
        best_rerank_score=final["best_score"],
        model_calls=final["model_calls"],
    )
