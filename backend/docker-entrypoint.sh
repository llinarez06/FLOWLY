#!/bin/sh
# Production entrypoint: migrate, seed idempotently, then serve.
#
# Migraciones y seed usan MIGRATION_DATABASE_URL (rol dueño del esquema);
# la API se sirve con DATABASE_URL (rol sin SUPERUSER ni BYPASSRLS).
set -eu

echo "[entrypoint] aplicando migraciones Alembic..."
alembic upgrade head

echo "[entrypoint] ejecutando seed idempotente..."
if [ -n "${MIGRATION_DATABASE_URL:-}" ]; then
  DATABASE_URL="$MIGRATION_DATABASE_URL" python -m app.seed
else
  python -m app.seed
fi

echo "[entrypoint] iniciando API..."
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-${APP_PORT:-8000}}" --no-server-header --proxy-headers
