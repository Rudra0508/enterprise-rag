# tests/integration/test_documents.py
import uuid
from pathlib import Path

import pytest
from qdrant_client import QdrantClient
from qdrant_client.models import SparseVector
from test_workspaces import BASE, create_kb, create_workspace, register

from enterprise_rag.core.config import settings
from enterprise_rag.core.queue import get_enqueuer
from enterprise_rag.main import app
from enterprise_rag.rag.chunking import split_text
from enterprise_rag.rag.ingestion import run_ingestion
from enterprise_rag.rag.vector_store import VectorStore, get_vector_store


class FakeEmbedder:
    def embed(self, texts):
        return [[1.0, float(len(t)), 0.5] for t in texts]

    def embed_sparse(self, texts):
        return [SparseVector(indices=[1], values=[1.0]) for _ in texts]


@pytest.fixture
def env(client, outbox, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "upload_dir", str(tmp_path))
    store = VectorStore(QdrantClient(":memory:"), "test")
    queued: list[str] = []
    app.dependency_overrides[get_vector_store] = lambda: store
    app.dependency_overrides[get_enqueuer] = lambda: queued.append
    headers = register(client, outbox, "alice@example.com")
    ws = create_workspace(client, headers)["id"]
    kb = create_kb(client, headers, ws).json()["id"]
    url = f"{BASE}/workspaces/{ws}/knowledge-bases/{kb}/documents"
    return client, headers, url, store, queued


def upload(env, name="policy.txt", data=b"Leave policy: 20 days."):
    client, headers, url, *_ = env
    return client.post(url, files={"file": (name, data)}, headers=headers)


def ingest(env, session_factory, document_id):
    with session_factory() as db:
        run_ingestion(db, uuid.UUID(document_id), env[3], FakeEmbedder())


def test_upload_index_and_delete(env, session_factory):
    client, headers, url, store, queued = env
    r = upload(env)
    assert r.status_code == 202, r.text
    doc_id = r.json()["id"]
    assert queued == [doc_id]

    ingest(env, session_factory, doc_id)
    doc = client.get(f"{url}/{doc_id}", headers=headers).json()
    assert (doc["status"], doc["chunk_count"]) == ("indexed", 1)
    assert store.client.count("test").count == 1

    assert client.delete(f"{url}/{doc_id}", headers=headers).status_code == 200
    assert store.client.count("test").count == 0
    assert client.get(f"{url}/{doc_id}", headers=headers).status_code == 404


def test_deleting_knowledge_base_removes_uploaded_files_and_indexed_chunks(env, session_factory):
    client, headers, url, store, _ = env
    doc_id = upload(env).json()["id"]
    ingest(env, session_factory, doc_id)
    stored_file = Path(settings.upload_dir) / f"{doc_id}.txt"
    assert stored_file.exists() and store.client.count("test").count == 1

    kb_url = url.removesuffix("/documents")
    removed = client.delete(kb_url, headers=headers)
    assert removed.status_code == 200, removed.text
    assert not stored_file.exists()
    assert store.client.count("test").count == 0
    assert client.get(url, headers=headers).status_code == 404


def test_bad_uploads_are_rejected(env):
    assert upload(env, "a.exe", b"MZ").status_code == 400
    assert upload(env, "a.pdf", b"not a pdf").status_code == 400
    assert upload(env, "a.txt", b"").status_code == 400
    assert upload(env).status_code == 202
    assert upload(env).status_code == 409  # duplicate


def test_damaged_file_is_marked_failed_and_can_be_retried(env, session_factory):
    client, headers, url, _, queued = env
    doc_id = upload(env, "broken.pdf", b"%PDF-garbage").json()["id"]
    ingest(env, session_factory, doc_id)
    doc = client.get(f"{url}/{doc_id}", headers=headers).json()
    assert doc["status"] == "failed" and doc["error"]
    assert client.post(f"{url}/{doc_id}/retry", headers=headers).status_code == 200
    assert queued == [doc_id, doc_id]


def test_other_users_and_viewers(env, outbox):
    client, headers, url, *_ = env
    bob = register(client, outbox, "bob@example.com")
    assert client.get(url, headers=bob).status_code == 403
    ws_url = url.split("/knowledge-bases")[0]
    client.post(f"{ws_url}/members", json={"email": "bob@example.com"}, headers=headers)
    assert client.get(url, headers=bob).status_code == 200
    r = client.post(url, files={"file": ("a.txt", b"hello")}, headers=bob)
    assert r.status_code == 403


def test_chunks_overlap_and_respect_size():
    chunks = split_text("word " * 500, size=200, overlap=40)
    assert len(chunks) > 1 and all(len(c) <= 200 for c in chunks)
    with pytest.raises(ValueError):
        split_text("abc", size=100, overlap=60)
