# Docker — GDD

## Requisitos

- Docker Desktop con contenedores Linux.
- **En WSL:** si `docker` no existe dentro de la distro (Docker Desktop sin integración WSL), usa `docker.exe`. El proyecto está en `/mnt/c/...`, por lo que el contexto de build es accesible desde Windows.

Verificación:

```bash
docker.exe version
docker.exe compose version
```

## Desarrollo (hot reload)

```bash
cp .env.example .env      # solo la primera vez
docker.exe compose up --build
```

Servicios:

| Servicio  | URL                        | Notas |
|-----------|----------------------------|-------|
| Frontend  | http://localhost:5173      | Vite con HMR |
| Backend   | http://localhost:8000      | Swagger en `/docs` |
| Health    | http://localhost:8000/health | |
| Postgres  | localhost:5432             | usuario/password del `.env` |
| Redis     | localhost:6379             | |

El backend ejecuta al arrancar: `alembic upgrade head` → `python -m app.seed` → `uvicorn --reload`.

Credenciales seed:

- Tenant: `demo`
- Email: `admin@demo.bitconsulting.com`
- Password: `ChangeMe123!` (el sistema obliga a cambiarla en el primer login).

Comandos útiles:

```bash
docker.exe compose ps
docker.exe compose logs -f backend
docker.exe compose down            # conserva volúmenes
docker.exe compose down -v         # borra BD y storage
```

## Producción (imágenes autocontenidas)

Antes de usarlo, cambia en `.env` como mínimo:

- `SECRET_KEY` (genera una con `python -c "import secrets; print(secrets.token_urlsafe(64))"`).
- `POSTGRES_PASSWORD`.
- `SEED_ADMIN_PASSWORD`.
- `APP_ENV=production` (el compose de producción ya lo fija).

```bash
docker.exe compose -f docker-compose.prod.yml up -d --build
```

- Frontend: http://localhost:8080 (Nginx sirve la SPA y hace proxy de `/api` → `backend:8000`).
- API: http://localhost:8000.
- No hay bind mounts ni `--reload`; las migraciones y el seed corren en `docker-entrypoint.sh`.

> `APP_ENV=production` exige que `SECRET_KEY` no contenga `CHANGE_ME`; si no, el backend se niega a arrancar (comportamiento intencional).

## Qué se añadió para dockerizar

- `backend/Dockerfile` multi-stage (`dev` y `runtime`) con usuario no-root, healthcheck y `curl`.
- `backend/.dockerignore` y `frontend/.dockerignore`.
- `backend/docker-entrypoint.sh` (migraciones + seed + uvicorn).
- `frontend/Dockerfile` de producción (build Vite + Nginx) y `frontend/nginx.conf` con proxy `/api`.
- `frontend/Dockerfile.dev` usando `npm ci` y `package-lock.json`.
- `docker-compose.prod.yml`.
- Healthchecks y `depends_on: condition: service_healthy` en el compose de desarrollo.
- `RATE_LIMIT_STORAGE_URI=redis://redis:6379/1` para rate limiting compartido.

## Problemas típicos

| Síntoma | Causa / solución |
|---|---|
| `docker: command not found` en WSL | Activa la integración WSL en Docker Desktop o usa `docker.exe`. |
| `port is already allocated` | Otro proceso usa 5432/6379/8000/5173. Cambia el mapeo o detén el proceso. |
| Backend reinicia con `SECRET_KEY must be a real value` | Estás en `APP_ENV=production` con el secreto de ejemplo. Cámbialo. |
| Frontend no ve la API | En dev, `VITE_API_BASE_URL` debe ser `http://localhost:8000/api/v1`. En prod se compila como `/api/v1` y Nginx hace proxy. |
| Migraciones fallan | Revisa `DATABASE_URL` y que Postgres esté `healthy`. |

## Documentos y storage

- Los archivos se guardan en el volumen `storage_data` (`/var/gdd/storage`), organizados por tenant/caso/categoría.
- `MAX_UPLOAD_MB` controla el tamaño máximo por archivo (25 MB por defecto).
- La migración `0003_taxonomy_documents` crea `definiciones_caso`, `categorias_caso`, `casos` y `documentos`.
- El seed crea una taxonomía demo («Proveedor» con categorías Legal/Fiscal/Comercial) y el caso `PROV-001`.

### Tests

Los tests hacen `downgrade base`/`upgrade head`; usa siempre una base de test:

```bash
docker compose exec -T postgres psql -U gdd -d postgres -c "CREATE DATABASE gdd_test OWNER gdd;"
docker compose exec -T \
  -e DATABASE_URL='postgresql+psycopg://gdd:gdd_dev_only_change_me@postgres:5432/gdd_test' \
  backend pytest
```
