# src/enterprise_rag/rag/retrieval.py
import uuid
from dataclasses import dataclass

RRF_K = 60  # the usual constant: it stops one top rank from dominating the merged list


@dataclass
class RetrievedChunk:
    id: str
    score: float | None  # meaning similarity; empty if only the keyword search found it
    rrf_score: float  # combined rank score from both searches
    keyword_rank: int | None  # position in the keyword (BM25) results, if it appeared there
    text: str
    document_id: str
    filename: str
    page_number: int | None
    heading: str | None
    rerank_score: float | None = None  # filled in by the reranker


def reciprocal_rank_fusion(rankings: list[list[str]], k: int = RRF_K) -> dict[str, float]:
    """Merge ranked lists. An item scores 1/(k+rank) in each list that contains it."""
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, item in enumerate(ranking, 1):
            scores[item] = scores.get(item, 0.0) + 1.0 / (k + rank)
    return scores


def retrieve(
    store,
    embedder,
    workspace_id: uuid.UUID,
    kb_id: uuid.UUID,
    query: str,
    limit: int,
    candidates: int,
) -> list[RetrievedChunk]:
    """Hybrid search inside one workspace and knowledge base, both chosen by the server.
    Returns the best `limit` candidates. Judging relevance is the reranker's job."""
    dense_hits = store.search_dense(embedder.embed([query])[0], workspace_id, kb_id, candidates)
    keyword_hits = store.search_sparse(
        embedder.embed_sparse_query(query), workspace_id, kb_id, candidates
    )
    fused = reciprocal_rank_fusion(
        [[str(p.id) for p in dense_hits], [str(p.id) for p in keyword_hits]]
    )
    dense = {str(p.id): p.score for p in dense_hits}
    keyword_rank = {str(p.id): rank for rank, p in enumerate(keyword_hits, 1)}
    payloads = {str(p.id): p.payload for p in [*keyword_hits, *dense_hits]}

    return [
        RetrievedChunk(
            id=chunk_id,
            score=dense.get(chunk_id),
            rrf_score=fused[chunk_id],
            keyword_rank=keyword_rank.get(chunk_id),
            text=payloads[chunk_id]["text"],
            document_id=payloads[chunk_id]["document_id"],
            filename=payloads[chunk_id]["filename"],
            page_number=payloads[chunk_id].get("page_number"),
            heading=payloads[chunk_id].get("heading"),
        )
        for chunk_id in sorted(fused, key=fused.get, reverse=True)[:limit]
    ]
