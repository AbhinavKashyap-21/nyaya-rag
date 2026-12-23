# Root Dockerfile for Render / Hugging Face / PaaS deployments of Nyaya-RAG Backend
FROM python:3.11-slim AS builder

COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY backend/app ./backend/app
COPY evals ./evals
COPY scripts/bootstrap_corpus.py ./scripts/bootstrap_corpus.py
RUN uv sync --frozen --no-dev


FROM python:3.11-slim AS runtime

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:$PATH" \
    PYTHONPATH="/app:/app/backend" \
    PORT="10000" \
    NYAYA_DB_PATH="/app/data/nyaya_rag.db" \
    NYAYA_CHROMA_DIR="/app/data/chroma" \
    NYAYA_EVAL_DATASET="/app/evals/golden_set.json" \
    FASTEMBED_CACHE_PATH="/app/data/fastembed_cache" \
    MALLOC_ARENA_MAX=2

RUN useradd -m -u 1000 nyaya

COPY --from=builder /app/.venv /app/.venv
COPY --from=builder /app/backend/app /app/backend/app
COPY --from=builder /app/evals /app/evals
COPY --from=builder /app/scripts/bootstrap_corpus.py /app/scripts/bootstrap_corpus.py

RUN mkdir -p /app/data/chroma /app/data/fastembed_cache \
    && chown -R nyaya:nyaya /app

USER nyaya

EXPOSE 10000

CMD ["sh", "-c", "python /app/scripts/bootstrap_corpus.py && uvicorn app.main:app --app-dir /app/backend --host 0.0.0.0 --port ${PORT:-10000} --workers 1"]
