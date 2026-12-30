# syntax=docker/dockerfile:1
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    DATASETS_DIR=/app/datasets \
    QDRANT_LOCAL_PATH=/app/data/qdrant_local \
    UPLOADS_DIR=/app/data/uploads \
    PORT=8000

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    libsndfile1 \
    libgomp1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install Python dependencies cleanly without Windows dev/test bloat
COPY Team_Name/01_Source_Code/Backend/requirements.txt /app/requirements.txt
RUN pip install --upgrade pip && pip install --no-cache-dir -r /app/requirements.txt

# Copy ONLY backend application, seeders, and required civic CSV datasets (never .env or local DBs)
COPY Team_Name/01_Source_Code/Backend/app /app/app
COPY Team_Name/01_Source_Code/Backend/assets/3d /app/assets/3d
COPY Team_Name/01_Source_Code/Backend/seed /app/seed
COPY Team_Name/01_Source_Code/Database/datasets /app/datasets
ENV AUTO_SEED_DATASETS=true

# Non-root runtime user with writable data volume
RUN useradd --create-home --uid 10001 --shell /bin/bash appuser \
    && mkdir -p /app/data/uploads /app/data/qdrant_local \
    && chown -R appuser:appuser /app

USER appuser
VOLUME ["/app/data"]
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD curl -fsS "http://127.0.0.1:${PORT:-8000}/health" || exit 1

CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --ws-max-size 65536 --proxy-headers --forwarded-allow-ips \"${FORWARDED_ALLOW_IPS:-127.0.0.1,::1,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16,100.64.0.0/10}\""]
