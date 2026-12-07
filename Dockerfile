# syntax=docker/dockerfile:1.7
# Despliegue todo-en-uno de Flowly (Frontend React + Backend FastAPI en una sola URL).
# Ideal para Seenode, Render, Railway o cualquier PaaS con soporte Docker.

# ---------------------------------------------------------------------------
# Etapa 1: Compilar el frontend con Vite apuntando al mismo origen (/api/v1)
# ---------------------------------------------------------------------------
FROM node:20-alpine AS frontend-build

WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci

COPY frontend/ ./
ARG VITE_API_BASE_URL=/api/v1
ENV VITE_API_BASE_URL=${VITE_API_BASE_URL}
RUN npm run build

# ---------------------------------------------------------------------------
# Etapa 2: Runtime Python (FastAPI + Alembic + Tesseract OCR + SPA compilada)
# ---------------------------------------------------------------------------
FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    FRONTEND_DIST_DIR=/app/static_frontend

# tesseract-ocr-spa: OCR local de cédula/RIF (los documentos no salen del servidor)
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential libpq-dev curl tesseract-ocr tesseract-ocr-spa \
    && rm -rf /var/lib/apt/lists/*

RUN useradd --create-home --shell /bin/bash gdd \
    && mkdir -p /var/gdd/storage \
    && chown -R gdd:gdd /var/gdd

WORKDIR /app

COPY backend/pyproject.toml ./
COPY backend/app ./app
RUN pip install --upgrade pip && pip install .

COPY backend/alembic.ini ./
COPY backend/alembic ./alembic
COPY backend/docker-entrypoint.sh ./
COPY --from=frontend-build /frontend/dist ./static_frontend

RUN sed -i 's/\r$//' docker-entrypoint.sh \
    && chmod +x docker-entrypoint.sh \
    && chown -R gdd:gdd /app

USER gdd
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=25s --retries=5 \
    CMD curl -fsS "http://localhost:${PORT:-${APP_PORT:-8000}}/health" || exit 1

CMD ["./docker-entrypoint.sh"]
