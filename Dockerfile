# Hugging Face Spaces (Docker SDK) root Dockerfile for Nyaya-RAG Backend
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
RUN uv sync --frozen --no-dev


FROM python:3.11-slim AS runtime

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:$PATH" \
    PYTHONPATH="/app:/app/backend" \
    PORT="7860" \
    NYAYA_DB_PATH="/app/data/nyaya_rag.db" \
    NYAYA_CHROMA_DIR="/app/data/chroma" \
    NYAYA_EVAL_DATASET="/app/evals/golden_set.json" \
    FASTEMBED_CACHE_PATH="/app/data/fastembed_cache"

# Hugging Face Spaces runs containers as uid 1000
RUN useradd -m -u 1000 nyaya

COPY --from=builder /app/.venv /app/.venv
COPY --from=builder /app/backend/app /app/backend/app
COPY --from=builder /app/evals /app/evals

RUN mkdir -p /app/data/chroma /app/data/fastembed_cache \
    && chown -R nyaya:nyaya /app

USER nyaya

EXPOSE 7860

CMD ["sh", "-c", "uvicorn app.main:app --app-dir /app/backend --host 0.0.0.0 --port ${PORT:-7860}"]
