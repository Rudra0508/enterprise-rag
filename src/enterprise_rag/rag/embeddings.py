# src/enterprise_rag/rag/embeddings.py
from functools import lru_cache

from qdrant_client.models import SparseVector

from enterprise_rag.core.config import settings


class Embedder:
    """Dense vectors capture meaning. Sparse (BM25) vectors capture exact words."""

    def __init__(self, dense_model: str, sparse_model: str) -> None:
        from fastembed import SparseTextEmbedding, TextEmbedding  # late import: slow to load

        self._dense = TextEmbedding(dense_model)
        self._sparse = SparseTextEmbedding(sparse_model)

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [vector.tolist() for vector in self._dense.embed(texts, batch_size=32)]

    def embed_sparse(self, texts: list[str]) -> list[SparseVector]:
        return [_to_sparse(e) for e in self._sparse.embed(texts)]

    def embed_sparse_query(self, text: str) -> SparseVector:
        return _to_sparse(next(iter(self._sparse.query_embed(text))))


def _to_sparse(embedding) -> SparseVector:
    return SparseVector(indices=embedding.indices.tolist(), values=embedding.values.tolist())


@lru_cache
def get_embedder() -> Embedder:
    return Embedder(settings.embedding_model, settings.sparse_model)
