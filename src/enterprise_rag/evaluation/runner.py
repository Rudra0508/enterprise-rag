# src/enterprise_rag/evaluation/runner.py
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from enterprise_rag.core.config import settings
from enterprise_rag.evaluation import metrics as m
from enterprise_rag.evaluation.corpus import EVAL_KB, EVAL_WORKSPACE
from enterprise_rag.evaluation.dataset import ANSWERABLE, SHOULD_ABSTAIN, Question
from enterprise_rag.rag.llm import LLMError
from enterprise_rag.rag.reranker import rerank_chunks
from enterprise_rag.rag.retrieval import retrieve

DEPTH = 10  # how many chunks each configuration returns
KS = (1, 3, 5)


@dataclass
class Hit:
    filename: str
    text: str
    rerank_score: float | None = None


def make_searchers(store, embedder, reranker) -> dict[str, Callable[[str], list[Hit]]]:
    ws, kb = EVAL_WORKSPACE, EVAL_KB

    def from_points(points):
        return [Hit(p.payload["filename"], p.payload["text"]) for p in points]

    def hybrid_candidates(query, limit):
        return retrieve(store, embedder, ws, kb, query, limit, settings.hybrid_candidates)

    def vector_only(query):
        return from_points(store.search_dense(embedder.embed([query])[0], ws, kb, DEPTH))

    def keyword_only(query):
        return from_points(store.search_sparse(embedder.embed_sparse_query(query), ws, kb, DEPTH))

    def hybrid(query):
        return [Hit(c.filename, c.text) for c in hybrid_candidates(query, DEPTH)]

    def hybrid_rerank(query):
        ranked = rerank_chunks(
            reranker, query, hybrid_candidates(query, settings.rerank_candidates)
        )
        return [Hit(c.filename, c.text, c.rerank_score) for c in ranked[:DEPTH]]

    return {
        "vector_only": vector_only,
        "keyword_only": keyword_only,
        "hybrid": hybrid,
        "hybrid_rerank": hybrid_rerank,
    }


def evaluate_retrieval(questions: list[Question], searchers, restricted_files: set[str]):
    """Runs every search configuration on every question. Returns (summary, best_scores)."""
    summary, best_scores = {}, {}
    for name, search in searchers.items():
        scores: dict[str, list[float]] = {f"recall@{k}": [] for k in KS}
        scores |= {f"precision@{k}": [] for k in KS} | {"mrr": [], "ndcg@5": []}
        latencies, leaked = [], 0
        for q in questions:
            start = time.perf_counter()
            hits = search(q.question)
            latencies.append((time.perf_counter() - start) * 1000)
            leaked += sum(h.filename in restricted_files for h in hits)
            if name == "hybrid_rerank":
                best_scores[q.id] = hits[0].rerank_score if hits else None
            if q.type not in ANSWERABLE:
                continue
            texts = [h.text for h in hits]
            for k in KS:
                scores[f"recall@{k}"].append(m.evidence_recall_at_k(texts, q.evidence, k))
                scores[f"precision@{k}"].append(m.precision_at_k(texts, q.evidence, k))
            scores["mrr"].append(m.reciprocal_rank(texts, q.evidence))
            scores["ndcg@5"].append(m.ndcg_at_k(texts, q.evidence, 5))
        summary[name] = {key: m.mean(values) for key, values in scores.items()}
        summary[name] |= {
            "latency_p50_ms": m.percentile(latencies, 50),
            "latency_p95_ms": m.percentile(latencies, 95),
            "leaked_chunks": leaked,
        }
    return summary, best_scores


def gate_sweep(questions, best_scores, thresholds=(-4, -2, -1, 0, 1, 2, 3, 4)):
    """For each MIN_RERANK_SCORE: how often answerable questions pass and others are refused."""
    answerable = [q for q in questions if q.type in ANSWERABLE]
    refuse = [q for q in questions if q.type in SHOULD_ABSTAIN]

    def passes(q, t):
        score = best_scores.get(q.id)
        return score is not None and score >= t

    rows = []
    for t in thresholds:
        answered = m.mean([float(passes(q, t)) for q in answerable])
        refused = m.mean([float(not passes(q, t)) for q in refuse])
        rows.append({"threshold": t, "answerable_pass": answered, "refused_correctly": refused,
                     "balanced": (answered + refused) / 2})  # fmt: skip
    return rows


def evaluate_answers(questions: list[Question], ask: Callable[[str], object]) -> list[dict]:
    """Runs the full pipeline. `ask` returns a RagResult. Slow with a local model."""
    rows = []
    for q in questions:
        start = time.perf_counter()
        try:
            result = ask(q.question)
        except LLMError:
            rows.append({"id": q.id, "type": q.type, "question": q.question, "error": "model down"})
            continue
        answer = result.answer
        files = sorted({c["filename"] for c in answer.citations})
        text = answer.text.lower()
        forbidden_claims_found = [phrase for phrase in q.answer_forbidden if phrase.lower() in text]
        if q.type in ANSWERABLE:
            correct = (
                not answer.insufficient
                and all(a.lower() in text for a in q.answer_contains)
                and not forbidden_claims_found
            )
        elif q.type in SHOULD_ABSTAIN:
            correct = answer.insufficient
        else:
            correct = None  # ambiguous: no automatic verdict
        rows.append({
            "id": q.id, "type": q.type, "question": q.question, "answer": answer.text,
            "abstained": answer.insufficient, "cited_files": files, "auto_correct": correct,
            "citation_ok": bool(set(files) & set(q.files)) if q.type in ANSWERABLE else None,
            "forbidden_claims_found": forbidden_claims_found,
            "forbidden_claims_clear": (
                None if not q.answer_forbidden else not forbidden_claims_found
            ),
            "seconds": round(time.perf_counter() - start, 1), "attempts": result.attempts,
            "model_calls": result.model_calls, "human_correct": "",
        })  # fmt: skip
    return rows


def summarize_answers(rows: list[dict]) -> dict:
    ok = [r for r in rows if "error" not in r]

    def rate(kind, key="auto_correct"):
        values = [r[key] for r in ok if r["type"] in kind and r[key] is not None]
        return m.mean([float(v) for v in values])

    answered = [r for r in ok if r["type"] in ANSWERABLE and not r["abstained"]]
    forbidden_checked = [r for r in ok if r["forbidden_claims_clear"] is not None]
    return {
        "questions_run": len(ok),
        "answer_correct_rate": rate(ANSWERABLE),
        "correct_abstention_rate": rate(SHOULD_ABSTAIN),
        "citation_file_correct_rate": m.mean([float(r["citation_ok"]) for r in answered]),
        "forbidden_claims_clear_rate": m.mean(
            [float(r["forbidden_claims_clear"]) for r in forbidden_checked]
        ),
        "seconds_p50": m.percentile([r["seconds"] for r in ok], 50),
        "seconds_p95": m.percentile([r["seconds"] for r in ok], 95),
    }


def render_report(counts, summary, sweep, answers=None, model=None) -> str:
    columns = "Configuration | Recall@1 | Recall@3 | Recall@5 | Precision@3 | MRR | nDCG@5"
    columns += " | p50 ms | p95 ms | Leaked"
    lines = [
        f"# Evaluation report ({datetime.now():%Y-%m-%d %H:%M})",
        "",
        f"Questions: {counts}. Chunk size {settings.chunk_size}, overlap {settings.chunk_overlap}.",
        "",
        "## Retrieval (answerable questions)",
        "",
        f"| {columns} |",
        "|" + "---|" * 10,
    ]
    for name, s in summary.items():
        lines.append(
            f"| {name} | {s['recall@1']:.2f} | {s['recall@3']:.2f} | {s['recall@5']:.2f} | "
            f"{s['precision@3']:.2f} | {s['mrr']:.2f} | {s['ndcg@5']:.2f} | "
            f"{s['latency_p50_ms']:.0f} | {s['latency_p95_ms']:.0f} | {s['leaked_chunks']} |"
        )
    lines += [
        "",
        "## Relevance threshold (hybrid + rerank)",
        "",
        "| MIN_RERANK_SCORE | Answerable pass | Refused correctly | Balanced |",
        "|---|---|---|---|",
    ]
    lines += [f"| {r['threshold']} | {r['answerable_pass']:.2f} | {r['refused_correctly']:.2f} | "
              f"{r['balanced']:.2f} |" for r in sweep]  # fmt: skip
    best = max(sweep, key=lambda r: r["balanced"])
    lines += ["", f"Best balanced threshold on this set: **{best['threshold']}** "
              f"(current setting: {settings.min_rerank_score})."]  # fmt: skip
    if answers:
        lines += ["", f"## Full answers (model: {model})", "", "| Metric | Value |", "|---|---|"]
        lines += [f"| {k} | {v:.2f} |" if isinstance(v, float) else f"| {k} | {v} |"
                  for k, v in summarize_answers(answers).items()]  # fmt: skip
    return "\n".join(lines) + "\n"
