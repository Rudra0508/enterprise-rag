# Backend image: runs both the API and the ingestion worker (different commands).
FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy \
    PATH="/app/.venv/bin:$PATH" FASTEMBED_CACHE_PATH=/models PYTHONUNBUFFERED=1

# Dependencies first, so rebuilds are fast when only the code changes.
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project
COPY src ./src
COPY migrations ./migrations
COPY scripts ./scripts
COPY alembic.ini ./
RUN uv sync --frozen --no-dev

RUN useradd --create-home app \
    && mkdir -p /models /app/uploads_data \
    && chown -R app /models /app/uploads_data
USER app
EXPOSE 8000
CMD ["uvicorn", "enterprise_rag.main:app", "--host", "0.0.0.0", "--port", "8000"]
