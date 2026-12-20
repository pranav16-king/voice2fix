# syntax=docker/dockerfile:1
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    DATASETS_DIR=/app/datasets \
    SQLITE_PATH=/app/data/voice2fix.db \
    QDRANT_LOCAL_PATH=/app/data/qdrant_local \
    UPLOADS_DIR=/app/data/uploads \
    HF_HOME=/app/data/hf_cache \
    PORT=8000

RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    libsndfile1 \
    curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install Python dependencies cleanly without Windows dev/test bloat
COPY backend/requirements.txt /app/requirements.txt
RUN pip install --upgrade pip && pip install --no-cache-dir -r /app/requirements.txt

# Copy ONLY backend application, seeders, and required civic CSV datasets (never .env or local DBs)
COPY backend/app /app/app
COPY backend/assets/3d /app/assets/3d
COPY backend/seed /app/seed
COPY docs/datasets /app/datasets

# Non-root runtime user with writable data volume
RUN useradd --create-home --uid 10001 --shell /bin/bash appuser \
    && mkdir -p /app/data/uploads /app/data/qdrant_local /app/data/hf_cache \
    && chown -R appuser:appuser /app

USER appuser
VOLUME ["/app/data"]
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD curl -fsS "http://127.0.0.1:${PORT:-8000}/health" || exit 1

CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
