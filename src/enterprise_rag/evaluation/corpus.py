# src/enterprise_rag/evaluation/corpus.py
"""Builds a throwaway in-memory index from the evaluation documents."""

import uuid
from pathlib import Path
from uuid import UUID

from qdrant_client import QdrantClient

from enterprise_rag.core.config import settings
from enterprise_rag.rag.chunking import chunk_blocks
from enterprise_rag.rag.parsing import parse_file
from enterprise_rag.rag.vector_store import VectorStore

EVAL_WORKSPACE = uuid.uuid5(uuid.NAMESPACE_DNS, "eval-workspace")
EVAL_KB = uuid.uuid5(uuid.NAMESPACE_DNS, "eval-knowledge-base")
OTHER_WORKSPACE = uuid.uuid5(uuid.NAMESPACE_DNS, "restricted-workspace")  # holds the secret file
OTHER_KB = uuid.uuid5(uuid.NAMESPACE_DNS, "restricted-knowledge-base")


def _index(store, embedder, directory: Path, workspace: UUID, kb: UUID) -> None:
    for path in sorted(directory.glob("*.txt")):
        chunks = chunk_blocks(parse_file(path, ".txt"), settings.chunk_size, settings.chunk_overlap)
        texts = [c.text for c in chunks]
        document_id = uuid.uuid5(uuid.NAMESPACE_DNS, path.name)
        payloads = [
            {
                "workspace_id": str(workspace), "knowledge_base_id": str(kb),
                "document_id": str(document_id), "filename": path.name,
                "page_number": None, "heading": None, "chunk_index": i, "text": text,
            }
            for i, text in enumerate(texts)
        ]  # fmt: skip
        store.upsert(document_id, embedder.embed(texts), embedder.embed_sparse(texts), payloads)


def build_index(embedder, corpus_dir: Path, restricted_dir: Path) -> VectorStore:
    store = VectorStore(QdrantClient(":memory:"), "evaluation")
    _index(store, embedder, corpus_dir, EVAL_WORKSPACE, EVAL_KB)
    _index(store, embedder, restricted_dir, OTHER_WORKSPACE, OTHER_KB)  # a different workspace
    return store
