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
            vectors_config={
                "dense": models.VectorParams(size=vector_size, distance=models.Distance.COSINE)
            },
            # IDF makes rare words count more than common ones (the "IDF" part of BM25)
            sparse_vectors_config={
                "sparse": models.SparseVectorParams(modifier=models.Modifier.IDF)
            },
        )
        for field in ("workspace_id", "knowledge_base_id", "document_id"):
            self.client.create_payload_index(
                self.collection, field, models.PayloadSchemaType.KEYWORD
            )

    def upsert(
        self,
        document_id: uuid.UUID,
        dense: list[list[float]],
        sparse: list[models.SparseVector],
        payloads: list[dict],
    ) -> None:
        self._ensure_collection(len(dense[0]))
        points = [
            # the same document and position always give the same id, so retries never duplicate
            models.PointStruct(
                id=str(uuid.uuid5(document_id, str(i))),
                vector={"dense": d, "sparse": s},
                payload=p,
            )
            for i, (d, s, p) in enumerate(zip(dense, sparse, payloads, strict=True))
        ]
        for start in range(0, len(points), 128):
            self.client.upsert(self.collection, points=points[start : start + 128], wait=True)

    def _search(self, using: str, query, workspace_id, kb_id, limit: int):
        if not self.client.collection_exists(self.collection):
            return []
        must = [  # set by the server from the logged-in user, never by the model or the client
            models.FieldCondition(key=key, match=models.MatchValue(value=str(value)))
            for key, value in (("workspace_id", workspace_id), ("knowledge_base_id", kb_id))
        ]
        return self.client.query_points(
            self.collection,
            query=query,
            using=using,
            query_filter=models.Filter(must=must),
            limit=limit,
            with_payload=True,
        ).points

    def search_dense(self, vector, workspace_id, kb_id, limit: int):
        return self._search("dense", vector, workspace_id, kb_id, limit)

    def search_sparse(self, vector, workspace_id, kb_id, limit: int):
        return self._search("sparse", vector, workspace_id, kb_id, limit)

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
