# DataLens backend: FastAPI + uvicorn (CPU-only; GPU libs are an optional extra).
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Install dependencies from the project metadata, then the application code.
COPY pyproject.toml ./
COPY app ./app
# The image supports both databases: SQLite by default, PostgreSQL via DATABASE_URL.
RUN pip install --upgrade pip && pip install ".[postgres]"
# Operational scripts (backup/restore) are available inside the container.
COPY scripts ./scripts

# Non-root runtime user.
RUN useradd --create-home --uid 10001 appuser \
    && mkdir -p /data \
    && chown -R appuser:appuser /data /app
USER appuser

# Persistent state lives on one volume: SQLite DB, datasets, artifacts,
# assistant secrets and the Parquet cache.
ENV DATA_DIR=/data \
    DATABASE_PATH=/data/workbench.db \
    DATASETS_DIR=/data/datasets \
    ML_ARTIFACTS_DIR=/data/ml_artifacts \
    DATASET_CACHE_DIR=/data/cache \
    ASSISTANT_SECRETS_PATH=/data/assistant_secrets.json

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=25s --retries=3 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health', timeout=4).status == 200 else 1)"

# Single worker on purpose: SQLite + in-process caches/rate limiter assume one
# backend instance. Proxy headers let the app see https behind a TLS proxy.
# $PORT is honoured for platforms that assign one (Render, Railway, …);
# it defaults to 8000 for Docker Compose and local runs.
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1 --proxy-headers --forwarded-allow-ips '*'"]
