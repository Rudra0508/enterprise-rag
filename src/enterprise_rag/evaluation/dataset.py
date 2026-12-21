# src/enterprise_rag/evaluation/dataset.py
import json
from dataclasses import dataclass, field
from pathlib import Path

from enterprise_rag.evaluation.metrics import contains_evidence

ANSWERABLE = {"lookup", "comparison"}
SHOULD_ABSTAIN = {"unanswerable", "permission"}
TYPES = ANSWERABLE | SHOULD_ABSTAIN | {"ambiguous"}


@dataclass
class Question:
    id: str
    type: str
    question: str
    evidence: list[str] = field(default_factory=list)  # phrases a retrieved chunk must contain
    files: list[str] = field(default_factory=list)  # documents that hold the evidence
    answer_contains: list[str] = field(default_factory=list)  # words a correct answer includes
    answer_forbidden: list[str] = field(default_factory=list)  # unsupported claims to reject


def load_questions(path: Path) -> list[Question]:
    lines = path.read_text(encoding="utf-8").splitlines()
    return [Question(**json.loads(line)) for line in lines if line.strip()]


def load_corpus(directory: Path) -> dict[str, str]:
    return {p.name: p.read_text(encoding="utf-8") for p in sorted(directory.glob("*.txt"))}


def validate(questions: list[Question], corpus: dict[str, str]) -> list[str]:
    """Returns a list of problems. An empty list means the dataset is consistent."""
    problems = []
    ids = [q.id for q in questions]
    if len(ids) != len(set(ids)):
        problems.append("duplicate question ids")
    for q in questions:
        if q.type not in TYPES:
            problems.append(f"{q.id}: unknown type {q.type!r}")
        if q.type in ANSWERABLE:
            if not q.evidence or not q.files or not q.answer_contains:
                problems.append(f"{q.id}: answerable questions need evidence, files and answers")
            for phrase in q.evidence:
                if not any(contains_evidence(corpus.get(f, ""), phrase) for f in q.files):
                    problems.append(f"{q.id}: evidence {phrase!r} not found in {q.files}")
        elif q.evidence or q.files or q.answer_contains or q.answer_forbidden:
            problems.append(f"{q.id}: {q.type} questions must not have answer labels or evidence")
    return problems
