# scripts/run_eval.py
"""Run the evaluation:
uv run python scripts/run_eval.py                    retrieval only (fast)
uv run python scripts/run_eval.py --answers --limit 12   also run the model (slow)
"""

import argparse
import csv
import json
from collections import Counter
from datetime import datetime
from pathlib import Path

from enterprise_rag.agents.rag_graph import run_rag
from enterprise_rag.core.config import settings
from enterprise_rag.evaluation.corpus import EVAL_KB, EVAL_WORKSPACE, build_index
from enterprise_rag.evaluation.dataset import load_corpus, load_questions, validate
from enterprise_rag.evaluation.runner import (
    evaluate_answers,
    evaluate_retrieval,
    gate_sweep,
    make_searchers,
    render_report,
)  # fmt: skip
from enterprise_rag.rag.embeddings import get_embedder
from enterprise_rag.rag.llm import get_llm
from enterprise_rag.rag.reranker import get_reranker

ROOT = Path(__file__).resolve().parent.parent / "evals"

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--answers", action="store_true", help="also run the language model")
    parser.add_argument("--limit", type=int, default=0, help="questions per type for --answers")
    args = parser.parse_args()

    questions = load_questions(ROOT / "questions.jsonl")
    problems = validate(questions, load_corpus(ROOT / "corpus"))
    if problems:
        raise SystemExit("Dataset problems:\n" + "\n".join(problems))

    embedder, reranker = get_embedder(), get_reranker()
    store = build_index(embedder, ROOT / "corpus", ROOT / "restricted")
    restricted = {p.name for p in (ROOT / "restricted").glob("*.txt")}
    summary, best = evaluate_retrieval(
        questions, make_searchers(store, embedder, reranker), restricted
    )
    sweep = gate_sweep(questions, best)

    answers = None
    if args.answers:
        picked, seen = [], Counter()
        for q in questions:
            if not args.limit or seen[q.type] < args.limit:
                picked.append(q)
                seen[q.type] += 1
        llm = get_llm()
        answers = evaluate_answers(
            picked,
            lambda text: run_rag(text, [], EVAL_WORKSPACE, EVAL_KB, store, embedder, reranker, llm),
        )

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    out = ROOT / "results"
    out.mkdir(exist_ok=True)
    report = render_report(
        dict(Counter(q.type for q in questions)), summary, sweep, answers, settings.ollama_model
    )
    (out / f"report-{stamp}.md").write_text(report, encoding="utf-8")
    (out / f"results-{stamp}.json").write_text(
        json.dumps({"retrieval": summary, "sweep": sweep, "answers": answers}, indent=2),
        encoding="utf-8",
    )
    if answers:
        with open(out / f"answers-{stamp}.csv", "w", newline="", encoding="utf-8") as f:
            rows = [{k: v for k, v in r.items()} for r in answers]
            writer = csv.DictWriter(f, fieldnames=sorted({k for r in rows for k in r}))
            writer.writeheader()
            writer.writerows(rows)
    print(report)
    print(f"Saved to {out}")
