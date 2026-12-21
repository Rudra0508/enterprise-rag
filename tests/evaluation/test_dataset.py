# tests/evaluation/test_dataset.py
from pathlib import Path

from enterprise_rag.evaluation.dataset import load_corpus, load_questions, validate

EVALS = Path(__file__).resolve().parents[2] / "evals"


def test_the_committed_dataset_is_consistent_and_large_enough():
    questions = load_questions(EVALS / "questions.jsonl")
    assert len(questions) >= 50
    types = {q.type for q in questions}
    assert types == {"lookup", "comparison", "ambiguous", "unanswerable", "permission"}
    assert validate(questions, load_corpus(EVALS / "corpus")) == []


def test_restricted_documents_are_not_part_of_the_normal_corpus():
    corpus, restricted = load_corpus(EVALS / "corpus"), load_corpus(EVALS / "restricted")
    assert restricted and not set(corpus) & set(restricted)
    questions = load_questions(EVALS / "questions.jsonl")
    assert not any(f in restricted for q in questions for f in q.files)  # no question cites them
