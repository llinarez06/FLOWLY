#!/bin/sh
# Production entrypoint: migrate, seed solo fuera de producción, then serve.
#
# Migraciones usan MIGRATION_DATABASE_URL (rol dueño del esquema);
# la API se sirve con DATABASE_URL (rol sin SUPERUSER ni BYPASSRLS).
set -eu

echo "[entrypoint] aplicando migraciones Alembic..."
alembic upgrade head

# SEC-03: nunca ejecutar el seed demo automáticamente en producción.
APP_ENV_LOWER=$(printf '%s' "${APP_ENV:-development}" | tr '[:upper:]' '[:lower:]')
if [ "$APP_ENV_LOWER" != "production" ] && [ "$APP_ENV_LOWER" != "prod" ]; then
  echo "[entrypoint] ejecutando seed idempotente (entorno no productivo)..."
  if [ -n "${MIGRATION_DATABASE_URL:-}" ]; then
    DATABASE_URL="$MIGRATION_DATABASE_URL" python -m app.seed
  else
    python -m app.seed
  fi
fi

# SEC-04 & PERF-02: confiar en X-Forwarded-For solo desde subredes privadas de proxy
# y habilitar múltiples workers configurables.
FORWARDED_IPS="${FORWARDED_ALLOW_IPS:-127.0.0.1,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16}"
WORKERS="${UVICORN_WORKERS:-2}"

echo "[entrypoint] iniciando API (workers=${WORKERS})..."
exec uvicorn app.main:app \
  --host 0.0.0.0 \
  --port "${PORT:-${APP_PORT:-8000}}" \
  --workers "${WORKERS}" \
  --no-server-header \
  --proxy-headers \
  --forwarded-allow-ips "${FORWARDED_IPS}"
