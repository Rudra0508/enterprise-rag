# tests/evaluation/test_eval_runner.py
"""Runs the whole evaluation harness with fake models, to prove the plumbing works."""

import hashlib
import math
import re
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

from qdrant_client.models import SparseVector

from enterprise_rag.agents.rag_graph import run_rag
from enterprise_rag.evaluation.corpus import EVAL_KB, EVAL_WORKSPACE, build_index
from enterprise_rag.evaluation.dataset import Question, load_corpus, load_questions
from enterprise_rag.evaluation.runner import (
    evaluate_answers,
    evaluate_retrieval,
    gate_sweep,
    make_searchers,
    render_report,
    summarize_answers,
)  # fmt: skip

EVALS = Path(__file__).resolve().parents[2] / "evals"


def words(text):
    return [w for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) > 3]


class WordEmbedder:
    def embed(self, texts):
        out = []
        for text in texts:
            v = [0.0] * 128
            for w in words(text):
                v[int(hashlib.md5(w.encode()).hexdigest(), 16) % 128] += 1
            norm = math.sqrt(sum(x * x for x in v)) or 1.0
            out.append([x / norm for x in v])
        return out

    def embed_sparse(self, texts):
        out = []
        for text in texts:
            counts = Counter(
                int(hashlib.md5(w.encode()).hexdigest(), 16) % 5000 for w in words(text)
            )
            out.append(
                SparseVector(indices=list(counts), values=[float(c) for c in counts.values()])
            )
        return out

    def embed_sparse_query(self, text):
        return self.embed_sparse([text])[0]


class WordReranker:
    def rerank(self, query, texts):
        query_words = set(words(query))
        return [4.0 * len(query_words & set(words(t))) - 2.0 for t in texts]


class StubLLM:
    def generate_json(self, system, user, schema):
        if "question" in schema["properties"]:
            return {}
        return {"sufficient": True, "answer": "stub answer", "sources": [1]}


def setup():
    embedder, reranker = WordEmbedder(), WordReranker()
    store = build_index(embedder, EVALS / "corpus", EVALS / "restricted")
    questions = load_questions(EVALS / "questions.jsonl")
    return embedder, reranker, store, questions


def test_all_four_configurations_run_and_nothing_leaks_from_the_restricted_workspace():
    embedder, reranker, store, questions = setup()
    restricted = set(load_corpus(EVALS / "restricted"))
    summary, best = evaluate_retrieval(
        questions, make_searchers(store, embedder, reranker), restricted
    )
    assert set(summary) == {"vector_only", "keyword_only", "hybrid", "hybrid_rerank"}
    for scores in summary.values():
        assert 0.0 <= scores["recall@5"] <= 1.0 and scores["leaked_chunks"] == 0
    assert summary["hybrid_rerank"]["recall@5"] > 0.5  # the fake models are weak but not useless
    assert len(best) == len(questions)


def test_threshold_sweep_and_report_are_produced():
    embedder, reranker, store, questions = setup()
    summary, best = evaluate_retrieval(questions, make_searchers(store, embedder, reranker), set())
    sweep = gate_sweep(questions, best)
    assert sweep[0]["answerable_pass"] >= sweep[-1]["answerable_pass"]  # a higher bar passes less
    report = render_report({"lookup": 24}, summary, sweep)
    assert "hybrid_rerank" in report and "MIN_RERANK_SCORE" in report


def test_full_pipeline_evaluation_scores_answers_and_refusals():
    embedder, reranker, store, questions = setup()
    llm = StubLLM()
    subset = [q for q in questions if q.type in ("lookup", "unanswerable", "permission")][:30]
    rows = evaluate_answers(
        subset,
        lambda text: run_rag(text, [], EVAL_WORKSPACE, EVAL_KB, store, embedder, reranker, llm),
    )
    summary = summarize_answers(rows)
    assert summary["questions_run"] == 30
    assert all("human_correct" in r and "seconds" in r for r in rows)  # ready for the CSV export
    for key in ("answer_correct_rate", "correct_abstention_rate", "citation_file_correct_rate"):
        assert 0.0 <= summary[key] <= 1.0


def test_answer_evaluation_rejects_an_explicit_forbidden_claim():
    question = Question(
        id="meal-claim",
        type="lookup",
        question="What is the meal allowance?",
        files=["travel_policy.txt"],
        answer_contains=["3,000"],
        answer_forbidden=["meal amount is a flat payment"],
    )
    answer = SimpleNamespace(
        text="The allowance is INR 3,000 per day. The meal amount is a flat payment.",
        insufficient=False,
        citations=[{"filename": "travel_policy.txt"}],
    )
    result = SimpleNamespace(answer=answer, attempts=1, model_calls=1)
    rows = evaluate_answers([question], lambda _text: result)
    summary = summarize_answers(rows)
    assert rows[0]["auto_correct"] is False
    assert rows[0]["forbidden_claims_found"] == ["meal amount is a flat payment"]
    assert summary["forbidden_claims_clear_rate"] == 0.0


def test_answer_evaluation_accepts_a_corrected_answer_with_no_forbidden_claim():
    question = Question(
        id="meal-claim",
        type="lookup",
        question="What is the meal allowance?",
        files=["travel_policy.txt"],
        answer_contains=["3,000"],
        answer_forbidden=["meal amount is a flat payment"],
    )
    answer = SimpleNamespace(
        text="The meal allowance is INR 3,000 per day.",
        insufficient=False,
        citations=[{"filename": "travel_policy.txt"}],
    )
    result = SimpleNamespace(answer=answer, attempts=1, model_calls=1)
    rows = evaluate_answers([question], lambda _text: result)
    summary = summarize_answers(rows)
    assert rows[0]["auto_correct"] is True
    assert rows[0]["forbidden_claims_clear"] is True
    assert summary["forbidden_claims_clear_rate"] == 1.0
