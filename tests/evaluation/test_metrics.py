# tests/evaluation/test_metrics.py
import pytest

from enterprise_rag.evaluation import metrics as m

EVIDENCE = ["20 days of paid annual leave", "10 days of paid annual leave"]
TEXTS = [
    "Unrelated text.",
    "Full-time get 20 days   of paid\nannual leave.",
    "Part-time: 10 days of paid annual leave.",
]


def test_matching_ignores_case_and_whitespace():
    assert m.contains_evidence("A  B\nC", "a b c")


def test_recall_counts_found_evidence_phrases():
    assert m.evidence_recall_at_k(TEXTS, EVIDENCE, 1) == 0.0
    assert m.evidence_recall_at_k(TEXTS, EVIDENCE, 2) == 0.5
    assert m.evidence_recall_at_k(TEXTS, EVIDENCE, 3) == 1.0


def test_precision_and_reciprocal_rank():
    assert m.precision_at_k(TEXTS, EVIDENCE, 3) == pytest.approx(2 / 3)
    assert m.reciprocal_rank(TEXTS, EVIDENCE) == 0.5
    assert m.reciprocal_rank(["x"], EVIDENCE) == 0.0


def test_ndcg_is_one_for_a_perfect_ranking_and_lower_otherwise():
    perfect = [TEXTS[1], TEXTS[2], TEXTS[0]]
    assert m.ndcg_at_k(perfect, EVIDENCE, 3) == pytest.approx(1.0)
    assert m.ndcg_at_k(TEXTS, EVIDENCE, 3) < 1.0


def test_percentile_and_mean():
    assert m.percentile([1, 2, 3, 4, 5], 50) == 3
    assert m.percentile([1, 2, 3, 4, 5], 95) == 5
    assert m.mean([]) == 0.0
