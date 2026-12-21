# Design decisions

Short records of the main choices and why they were made.

1. **FastAPI + SQLAlchemy + Alembic.** Typed request models, generated API docs, and explicit,
   reviewable database migrations.
2. **Workspace isolation is enforced by the server.** Every search filters on `workspace_id` and
   `knowledge_base_id`, taken from the logged-in user's membership. The language model never sees or
   sets these filters. Tests and the evaluation (0 leaked chunks) check it.
3. **Hybrid retrieval (meaning + BM25 keywords) merged with Reciprocal Rank Fusion.** Meaning search
   handles paraphrases; keyword search handles exact names, numbers and IDs.
4. **A cross-encoder reranker decides relevance.** Vector scores are not comparable across queries; the
   reranker score is, so it drives the "is there evidence?" check (`MIN_RERANK_SCORE`).
5. **Citations are verified in code.** The model may only cite sources that were in its prompt; any
   other citation is dropped, and an answer without a valid citation becomes "not enough evidence".
6. **Bounded agent loop (LangGraph).** At most 2 retries and 4 model calls per question, so a weak
   search cannot run away.
7. **Local model through Ollama.** No API key and no data leaves the machine. Trade-off: slow on a CPU,
   so the UI shows progress and the timeout is long.
8. **Refresh token in an httpOnly cookie, access token in memory.** JavaScript cannot read the refresh
   token. The browser talks to `/api` on its own address (Vite / nginx proxy), so no CORS setup.
9. **Evidence labels, not confidence percentages.** "Supported by N sources" or "Not enough evidence",
   backed by defined logic.
