# syntax=docker/dockerfile:1.7
FROM python:3.12-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# tesseract-ocr-spa: OCR local de cédula/RIF (los documentos no salen del servidor)
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential libpq-dev curl tesseract-ocr tesseract-ocr-spa \
    && rm -rf /var/lib/apt/lists/*

RUN useradd --create-home --shell /bin/bash gdd \
    && mkdir -p /var/gdd/storage \
    && chown -R gdd:gdd /var/gdd

WORKDIR /app

# ---------------------------------------------------------------------------
# Development target: code is bind-mounted by docker-compose, dependencies
# (including dev tools) are installed here.
# ---------------------------------------------------------------------------
FROM base AS dev

COPY pyproject.toml ./
COPY app ./app
RUN pip install --upgrade pip && pip install -e ".[dev]"

COPY . .
RUN chown -R gdd:gdd /app

USER gdd
EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=5 \
    CMD curl -fsS http://localhost:8000/health || exit 1

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

# ---------------------------------------------------------------------------
# Production target: no dev dependencies, no bind mounts, migrations + seed
# run through the entrypoint on startup.
# ---------------------------------------------------------------------------
FROM base AS runtime

COPY pyproject.toml ./
COPY app ./app
RUN pip install --upgrade pip && pip install .

COPY alembic.ini ./
COPY alembic ./alembic
COPY docker-entrypoint.sh ./
RUN chmod +x docker-entrypoint.sh && chown -R gdd:gdd /app

USER gdd
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=5 \
    CMD curl -fsS http://localhost:8000/health || exit 1

CMD ["./docker-entrypoint.sh"]
