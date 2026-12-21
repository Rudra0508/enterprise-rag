# Enterprise RAG: document question answering with citations

A multi-user web app where a team uploads internal documents and asks questions. Answers use only the
retrieved text, cite their sources (file and page) and say so when the documents do not contain the
answer. It runs fully locally: the language model runs in Ollama, so no API key is needed.

> A student-built, production-minded prototype. It has automated tests, an evaluation harness and a
> Docker setup, but it has not been load-tested or security-reviewed.

## Features
- Accounts with email verification (6-digit code), login, token refresh, password reset, rate limits, lockout
- Workspaces with roles (admin, editor, viewer) and knowledge bases
- Document upload (PDF, DOCX, TXT) with background ingestion: parse, chunk, embed, index, retry, delete
- Hybrid search (meaning + BM25 keywords, merged with RRF), cross-encoder reranking, query rewriting for follow-ups
- A bounded LangGraph loop that retries a weak search with new wording (max 2 retries, max 4 model calls)
- Verified citations, honest "not enough evidence" answers, conversation history, thumbs up/down feedback
- Light, dark and system theme options in the web interface
- Evaluation harness with 53 questions, retrieval metrics, a restricted-workspace leak check and explicit forbidden-claim checks

## Architecture
```mermaid
flowchart LR
  B[Browser: React] -->|/api| N[nginx or Vite proxy] --> A[FastAPI]
  A --> P[(PostgreSQL)]
  A --> R[(Redis)]
  A --> Q[(Qdrant)]
  A -->|enqueue| W[RQ worker]
  W --> Q
  W --> P
  A --> O[Ollama LLM]
```

Question flow: `rewrite (only for follow-ups) -> hybrid search -> rerank -> evidence check -> answer -> verify citations`.
If the evidence is weak the graph retries with new wording, then gives up with "not enough evidence".
Design decisions are in [docs/decisions.md](docs/decisions.md).

## Requirements
Python 3.12 + [uv](https://docs.astral.sh/uv/), Node 20+, Docker Desktop, and
[Ollama](https://ollama.com) with a model: `ollama pull granite4.2:8b` (about 5 GB; use `granite4.2:3b` on small machines).

## Run it for development
Copy `.env.example` to `.env` and set `SECRET_KEY` (any long random text). Then:

```bash
docker compose up -d                       # PostgreSQL, Redis, Qdrant, Mailpit
uv sync
uv run alembic upgrade head
uv run uvicorn enterprise_rag.main:app --reload     # API on :8000   (terminal 1)
uv run python scripts/worker.py                     # ingestion worker (terminal 2)
cd frontend && npm install && npm run dev           # web app on :3000 (terminal 3)
```
Open http://localhost:3000. Verification and reset emails appear in Mailpit at http://localhost:8025.
API docs: http://localhost:8000/docs.

## Run everything in Docker
```bash
docker compose down                                   # stop the development services first
docker compose -f docker-compose.full.yml up --build
```
`.env` needs `SECRET_KEY`, `POSTGRES_USER`, `POSTGRES_PASSWORD` and `POSTGRES_DB`. Ollama keeps running on your computer.
App: http://localhost:3000, Mailpit: http://localhost:8025. The first document upload downloads the small embedding models.

## Using the app
1. Sign up, enter the code from Mailpit, log in.
2. Create a workspace, then a knowledge base.
3. Documents tab: upload files and wait for status `indexed`.
4. Chat tab: ask a question. A local model can take a minute or two. Click a citation to see its source text.

## Important settings (`.env`)
| Setting | Default | Meaning |
|---|---|---|
| `OLLAMA_MODEL` | `granite4.2:8b` | Model used for answers |
| `LLM_TIMEOUT_SECONDS` | `180` | Raise to 300 on slow machines |
| `RETRIEVAL_TOP_K` | `5` | Chunks sent to the model |
| `MIN_RERANK_SCORE` | `0.0` | Relevance bar. The evaluation suggests `-2` |
| `MAX_RETRIEVAL_RETRIES` | `2` | Extra searches with new wording |
| `CHUNK_SIZE` / `CHUNK_OVERLAP` | `1000` / `150` | Characters per chunk. Re-index after changing |

## Tests and evaluation
```bash
uv run pytest                                  # 105 tests (backend, search, workspace isolation, harness)
cd frontend && npm run build                   # type-check and build the web app
uv run python scripts/run_eval.py              # retrieval evaluation (fast)
uv run python scripts/run_eval.py --answers --limit 3   # also run the model (slow)
```
Results from the 53-question evaluation set (24 lookup and 10 comparison questions for retrieval):

| Configuration | Recall@1 | MRR | nDCG@5 | Latency p50 | Leaked chunks |
|---|---|---|---|---|---|
| vector only | 0.76 | 0.88 | 0.81 | 8 ms | 0 |
| keyword only | 0.97 | 0.99 | 0.89 | 1 ms | 0 |
| hybrid (RRF) | 0.88 | 0.94 | 0.85 | 9 ms | 0 |
| hybrid + reranker | 0.97 | 0.99 | 0.89 | 3405 ms | 0 |

Recall@3 and Recall@5 are 1.00 for every configuration, so only rank 1 separates them. The questions and
documents are synthetic and share wording, which favours keyword search, so these numbers show how the
configurations compare, not accuracy on real documents. The reranker adds about 3.4 s per question.

## Security notes
- Every search filters by workspace and knowledge base on the server. The model cannot change the filters.
- Retrieved text is treated as untrusted: it sits inside delimited source blocks and the prompt says to ignore instructions in it.
- Passwords are hashed with Argon2. The refresh token is an httpOnly cookie. Logins and OTPs are rate limited.
- Uploads are checked by content, not just extension, and size limited.
- Do not upload confidential documents to a demo deployment.

## Limitations
- Scanned PDFs (no text layer) fail with a clear message. There is no OCR.
- PDF headings and tables are not detected (`pypdf`); DOCX headings are.
- A local 8B model on a CPU answers in about a minute. There is no streaming yet.
- No clarifying questions for ambiguous queries; the ambiguous evaluation questions are only listed, not scored.
- The workspace "invite" adds an already registered user by email.
- Not load-tested; single worker.

## Demo script (4 minutes)
1. Sign up and log in; create a workspace and knowledge base.
2. Upload a policy PDF and watch the status reach `indexed`.
3. Ask a specific question; open the cited source.
4. Ask a follow-up ("and per night?") and show it is rewritten.
5. Ask something not covered and show "Not enough evidence".
6. Show the evaluation table and the 0 leaked chunks.

## Project layout
```
src/enterprise_rag/  api/ services/ db/ schemas/ core/   web API, business rules, database
                     rag/                                parsing, chunking, search, reranking, LLM client
                     agents/rag_graph.py                 the LangGraph question workflow
                     evaluation/                         metrics and harness
frontend/            React + Vite + TypeScript + Tailwind
evals/               corpus, questions.jsonl, results/
migrations/ scripts/ tests/ docs/
```
