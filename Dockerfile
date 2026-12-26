# ---- Stage 1: Build React 19 + Vite frontend ----
FROM node:22-alpine AS frontend-builder
WORKDIR /build/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# ---- Stage 2: Install Python 3.12 backend deps with uv ----
FROM python:3.12-slim AS backend-builder
COPY --from=ghcr.io/astral-sh/uv:0.7.12 /uv /bin/uv
WORKDIR /app/backend
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY backend/app ./app
COPY backend/migrations ./migrations
COPY backend/alembic.ini backend/seed_cli.py ./
RUN uv sync --frozen --no-dev

# ---- Stage 3: Minimal non-root runtime image ----
FROM python:3.12-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/app/backend/.venv/bin:$PATH" \
    PORT=8000 \
    DATASET_DIR=/app/twiggy_genie_v1

RUN groupadd --system appuser && useradd --system --gid appuser appuser
WORKDIR /app

COPY --from=backend-builder --chown=appuser:appuser /app/backend /app/backend
COPY --from=frontend-builder --chown=appuser:appuser /build/frontend/dist /app/frontend/dist
COPY --chown=appuser:appuser twiggy_genie_v1 /app/twiggy_genie_v1

# Copy generated eval report if present (safe placeholder skipped cleanly via glob)
COPY --chown=appuser:appuser backend/evals/ /app/backend/evals/

USER appuser
WORKDIR /app/backend
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
  CMD python -c "import os, urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\", 8000)}/health')"

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
