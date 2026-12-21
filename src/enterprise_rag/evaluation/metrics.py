# src/enterprise_rag/evaluation/metrics.py
"""Retrieval metrics. A chunk counts as relevant if it contains a labelled evidence phrase,
so the labels stay valid when chunk sizes change."""

import math


def normalize(text: str) -> str:
    return " ".join(text.lower().split())


def contains_evidence(text: str, phrase: str) -> bool:
    return normalize(phrase) in normalize(text)


def is_relevant(text: str, evidence: list[str]) -> bool:
    return any(contains_evidence(text, e) for e in evidence)


def evidence_recall_at_k(texts: list[str], evidence: list[str], k: int) -> float:
    """Share of the needed evidence phrases found in the top k chunks."""
    found = sum(any(contains_evidence(t, e) for t in texts[:k]) for e in evidence)
    return found / len(evidence)


def precision_at_k(texts: list[str], evidence: list[str], k: int) -> float:
    """Share of the top k slots that hold a relevant chunk."""
    return sum(is_relevant(t, evidence) for t in texts[:k]) / k


def reciprocal_rank(texts: list[str], evidence: list[str]) -> float:
    for rank, text in enumerate(texts, 1):
        if is_relevant(text, evidence):
            return 1.0 / rank
    return 0.0


def ndcg_at_k(texts: list[str], evidence: list[str], k: int) -> float:
    """Binary-relevance nDCG. The ideal list is one relevant chunk per evidence phrase."""
    gains = [1.0 if is_relevant(t, evidence) else 0.0 for t in texts[:k]]
    dcg = sum(g / math.log2(i + 2) for i, g in enumerate(gains))
    ideal = sum(1.0 / math.log2(i + 2) for i in range(min(k, len(evidence))))
    return dcg / ideal if ideal else 0.0


def mean(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, math.ceil(p / 100 * len(ordered)) - 1)]
