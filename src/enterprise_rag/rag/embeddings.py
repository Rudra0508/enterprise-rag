# src/enterprise_rag/rag/embeddings.py
from functools import lru_cache

from enterprise_rag.core.config import settings


class Embedder:
    """Runs a Sentence Transformers model locally through FastEmbed (no PyTorch needed)."""

    def __init__(self, model_name: str) -> None:
        from fastembed import TextEmbedding  # imported late: loading it is slow

        self._model = TextEmbedding(model_name)

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [vector.tolist() for vector in self._model.embed(texts, batch_size=32)]


@lru_cache
def get_embedder() -> Embedder:
    return Embedder(settings.embedding_model)