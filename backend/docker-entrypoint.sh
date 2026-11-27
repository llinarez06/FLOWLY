#!/bin/sh
# Production entrypoint: migrate, seed idempotently, then serve.
set -eu

echo "[entrypoint] aplicando migraciones Alembic..."
alembic upgrade head

echo "[entrypoint] ejecutando seed idempotente..."
python -m app.seed

echo "[entrypoint] iniciando API..."
exec uvicorn app.main:app --host 0.0.0.0 --port "${APP_PORT:-8000}"
