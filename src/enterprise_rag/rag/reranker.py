# src/enterprise_rag/rag/reranker.py
from functools import lru_cache

from enterprise_rag.core.config import settings
from enterprise_rag.rag.retrieval import RetrievedChunk


class Reranker:
    """A cross-encoder reads the question and one chunk together, so it judges relevance better
    than comparing separate vectors. It is slower, so it only sees the merged top candidates."""

    def __init__(self, model_name: str) -> None:
        from fastembed.rerank.cross_encoder import TextCrossEncoder  # late import: slow to load

        self._model = TextCrossEncoder(model_name)

    def rerank(self, query: str, texts: list[str]) -> list[float]:
        return [float(score) for score in self._model.rerank(query, texts)]


def rerank_chunks(reranker, query: str, chunks: list[RetrievedChunk]) -> list[RetrievedChunk]:
    """Attach a rerank score to every chunk and return them best first."""
    if not chunks:
        return []
    scores = reranker.rerank(query, [c.text for c in chunks])
    for chunk, score in zip(chunks, scores, strict=True):
        chunk.rerank_score = score
    return sorted(chunks, key=lambda c: c.rerank_score, reverse=True)


@lru_cache
def get_reranker() -> Reranker:
    return Reranker(settings.rerank_model)
