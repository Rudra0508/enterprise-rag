# scripts/reindex.py
"""Re-process every stored document into the current Qdrant collection.

Run after changing the collection layout or the embedding models:
    uv run python scripts/reindex.py
"""

from sqlalchemy import select

from enterprise_rag.db.models import Document
from enterprise_rag.db.session import SessionLocal
from enterprise_rag.rag.embeddings import get_embedder
from enterprise_rag.rag.ingestion import run_ingestion
from enterprise_rag.rag.vector_store import get_vector_store

if __name__ == "__main__":
    store, embedder = get_vector_store(), get_embedder()
    with SessionLocal() as db:
        ids = db.scalars(select(Document.id).where(Document.status != "deleting")).all()
        for document_id in ids:
            document = db.get(Document, document_id)
            document.status = "uploaded"  # lets the ingestion code process it again
            db.commit()
            run_ingestion(db, document_id, store, embedder)
            print(
                f"{db.get(Document, document_id).filename}: {db.get(Document, document_id).status}"
            )
