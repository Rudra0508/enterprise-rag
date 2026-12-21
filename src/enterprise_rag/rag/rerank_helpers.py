# src/enterprise_rag/rag/rerank_helpers.py
from enterprise_rag.core.config import settings
from enterprise_rag.rag.retrieval import RetrievedChunk


def strong_chunks(ranked: list[RetrievedChunk]) -> list[RetrievedChunk]:
    """Keep only chunks the reranker judges relevant, limited to the final top-k."""
    keep = [c for c in ranked if c.rerank_score >= settings.min_rerank_score]
    return keep[: settings.retrieval_top_k]
