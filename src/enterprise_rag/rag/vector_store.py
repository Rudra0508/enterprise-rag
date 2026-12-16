# src/enterprise_rag/rag/vector_store.py
import uuid
from functools import lru_cache

from qdrant_client import QdrantClient, models

from enterprise_rag.core.config import settings


class VectorStore:
    def __init__(self, client: QdrantClient, collection: str) -> None:
        self.client = client
        self.collection = collection

    def _ensure_collection(self, vector_size: int) -> None:
        if self.client.collection_exists(self.collection):
            return
        self.client.create_collection(
            self.collection,
            vectors_config=models.VectorParams(size=vector_size, distance=models.Distance.COSINE),
        )
        for field in ("workspace_id", "knowledge_base_id", "document_id"):
            self.client.create_payload_index(
                self.collection, field, models.PayloadSchemaType.KEYWORD
            )

    def upsert(self, document_id: uuid.UUID, vectors: list[list[float]], payloads: list[dict]):
        self._ensure_collection(len(vectors[0]))
        points = [
            # the same document and position always give the same id, so retries never duplicate
            models.PointStruct(id=str(uuid.uuid5(document_id, str(i))), vector=v, payload=p)
            for i, (v, p) in enumerate(zip(vectors, payloads, strict=True))
        ]
        for start in range(0, len(points), 128):
            self.client.upsert(self.collection, points=points[start : start + 128], wait=True)

    def delete_document(self, document_id: uuid.UUID) -> None:
        if not self.client.collection_exists(self.collection):
            return
        match = models.FieldCondition(
            key="document_id", match=models.MatchValue(value=str(document_id))
        )
        self.client.delete(
            self.collection,
            points_selector=models.FilterSelector(filter=models.Filter(must=[match])),
            wait=True,
        )


@lru_cache
def get_vector_store() -> VectorStore:
    return VectorStore(QdrantClient(url=settings.qdrant_url), settings.qdrant_collection)