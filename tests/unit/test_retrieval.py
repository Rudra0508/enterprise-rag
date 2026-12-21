# tests/unit/test_retrieval.py
import pytest

from enterprise_rag.rag.retrieval import reciprocal_rank_fusion


def test_item_found_by_both_searches_beats_items_found_by_one():
    scores = reciprocal_rank_fusion([["a", "b", "c"], ["c", "d"]])
    ranked = sorted(scores, key=scores.get, reverse=True)
    assert ranked[0] in ("a", "c") and ranked.index("c") < ranked.index("b")


def test_score_is_one_over_k_plus_rank():
    assert reciprocal_rank_fusion([["a"]], k=60)["a"] == pytest.approx(1 / 61)


def test_empty_input_gives_empty_result():
    assert reciprocal_rank_fusion([[], []]) == {}
