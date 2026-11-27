# Gestor Documental Dinámico (GDD)

Sistema Dinámico de Gestión Documental y Expedientes — BitConsulting.

> Multi-industria: Retail, Banca, Aduana, Petróleo. Un core, cero re-desarrollo entre verticales.

## Stack

- **Backend:** Python 3.12 + FastAPI + SQLAlchemy 2 + Alembic
- **Base de datos:** PostgreSQL 16 con JSONB, índices GIN y Row Level Security multi-tenant
- **Cache y colas:** Redis + Celery (reservado para sprints siguientes)
- **Frontend:** React 18 + TypeScript (strict) + Vite
- **Contenedores:** Docker Compose (dev/prod)

## Arquitectura: monolito modular

El backend es **una sola aplicación desplegable** organizada en módulos con límites explícitos. Cada módulo expone `service.py` como interfaz pública y mantiene su `repository.py` como detalle privado.

```
backend/app/
├── main.py          # bootstrap FastAPI
├── api/router.py    # composition root de routers
├── core/            # configuración, DB/RLS, seguridad, logging, errores
├── domain/          # reglas puras (campos dinámicos, catálogo de permisos)
└── modules/         # auth · users · tenants · rbac · dictionaries · taxonomy · cases · documents
    └── <módulo>/    # api · schemas · service · repository · models
```

Reglas y guía para añadir módulos: [`docs/ARQUITECTURA_MONOLITO_MODULAR.md`](docs/ARQUITECTURA_MONOLITO_MODULAR.md).

### Taxonomía documental

1. **Definición de caso**: campos de metadata del caso + categorías.
2. **Categoría**: campos de metadata que se piden al cargar un documento.
3. **Caso/Expediente**: instancia de una definición, con su metadata y documentos.
4. **Documento**: archivo + metadata validada contra la categoría.

Tipos de campo: texto, numérico, fecha, fecha/hora, diccionario, tabla con columnas configurables y checkbox. Ver [`docs/TAXONOMIA_DOCUMENTAL.md`](docs/TAXONOMIA_DOCUMENTAL.md).

## Arranque rápido

### Opción A — Docker (recomendada)

```bash
cp .env.example .env   # solo la primera vez
docker compose up --build
```

> En WSL, si `docker` no está integrado en la distro, usa `docker.exe compose up --build`.

Con almacenamiento S3 local (MinIO) y antivirus: `docker compose --profile s3 --profile antivirus up --build`
y en `.env` `STORAGE_DRIVER=s3` y `CLAMAV_HOST=clamav`.

- Frontend: http://localhost:5173
- Backend/OpenAPI: http://localhost:8000/docs
- Health: http://localhost:8000/health

El contenedor del backend aplica migraciones y ejecuta el seed de forma idempotente.

### Opción B — Producción local (imágenes autocontenidas)

```bash
docker compose -f docker-compose.prod.yml up -d --build
```

- Frontend: http://localhost:8080 (Nginx + proxy `/api`)
- API: http://localhost:8000

Antes de usarla, cambia `SECRET_KEY`, `POSTGRES_PASSWORD` y `SEED_ADMIN_PASSWORD` en `.env`. Detalle en [`docs/DOCKER.md`](docs/DOCKER.md).

## Credenciales iniciales

- Tenant: `demo`
- Email: `admin@demo.bitconsulting.com`
- Password: `ChangeMe123!` → el backend obliga a cambiarla en el primer login.

## Estado funcional

| Área | Estado |
|---|---|
| Autenticación JWT (access + refresh rotativo, revocación Redis) | ✅ |
| RBAC configurable (roles + catálogo de permisos) | ✅ |
| Multi-tenancy (`tenant_id` + RLS PostgreSQL) | ✅ |
| CRUD de usuarios y tenants | ✅ |
| Taxonomía dinámica: definiciones de caso, campos tipados y categorías | ✅ |
| Diccionarios documentales configurables para listas desplegables | ✅ |
| Casos/expedientes con metadata dinámica validada | ✅ |
| Documentos: carga, metadata por categoría, descarga y borrado | ✅ |
| Almacenamiento S3/MinIO cifrado (SSE-KMS, SHA-256, versionado) + antivirus | ✅ |
| OCR local de cédula y RIF (fecha de vencimiento) | ✅ |
| Tareas y bandeja por usuario o cola de rol | ✅ |
| Workflows tipo BPM con SLA y acciones configurables | ✅ |
| Alertas de documentos vencidos y por vencer | ✅ |
| Reportes personalizados sobre la metadata + dashboard estratégico/operativo | ✅ |
| Auditoría inmutable con cadena de hashes y trazabilidad por caso/documento | ✅ |
| Recursos humanos como definición de caso «Empleado» con categorías | ✅ |
| Frontend: login, dashboard, taxonomía, diccionarios, casos, documentos, RRHH y roles | ✅ |
| Productos y completitud, pagos y tesorería, notificaciones | ❌ pendiente |

Detalle de brechas: [`docs/ANALISIS_ESTADO_Y_BRECHAS.md`](docs/ANALISIS_ESTADO_Y_BRECHAS.md).

- Módulos operativos (tareas, workflows, OCR, alertas, reportes, auditoría): [`docs/MODULOS_OPERATIVOS.md`](docs/MODULOS_OPERATIVOS.md)
- Hosting seguro y almacenamiento S3 (AWS y on-premise con MinIO): [`docs/ARQUITECTURA_DESPLIEGUE_SEGURO.md`](docs/ARQUITECTURA_DESPLIEGUE_SEGURO.md)
- Infraestructura como código del bucket: [`infra/terraform/aws-s3-documentos`](infra/terraform/aws-s3-documentos)

## Desarrollo sin Docker

Requiere Python 3.12, Node 20, PostgreSQL 16 y Redis.

```bash
# Backend
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
alembic upgrade head
python -m app.seed
uvicorn app.main:app --reload

# Frontend (otra terminal)
cd frontend
npm ci
npm run dev
```

## Verificación

Los tests de backend hacen `downgrade base` + `upgrade head`: **nunca** deben
apuntar a la base de desarrollo. El `conftest.py` lo bloquea si la URL no
contiene `test`.

```bash
# Backend: crear una base de test y ejecutar contra ella
docker compose exec -T postgres psql -U gdd -d postgres -c "CREATE DATABASE gdd_test OWNER gdd;"
docker compose exec -T \
  -e DATABASE_URL='postgresql+psycopg://gdd:gdd_dev_only_change_me@postgres:5432/gdd_test' \
  -e REDIS_URL='redis://redis:6379/0' \
  backend pytest

# Frontend
cd frontend && npm run lint && npm run typecheck && npm run test:ci && npm run build
```

## Estructura del repositorio

```
backend/     API FastAPI modular + migraciones + tests
frontend/    SPA React por módulos
docs/        Arquitectura, despliegue seguro, módulos operativos, taxonomía, Docker y brechas
infra/       MinIO (init) y Terraform del bucket S3 de documentos
docker-compose.yml        Desarrollo
docker-compose.prod.yml   Producción
```

## Buenas prácticas aplicadas

- **Arquitectura:** API → servicio → dominio → repositorio, con dependencias entre módulos solo por `service`.
- **Programación:** `ruff`, `mypy --strict`, tests, pre-commit.
- **Seguridad:** OWASP Top 10, JWT corto + refresh rotativo, bcrypt, secretos fuera del código, RLS multi-tenant, rate limiting.
- **Escalabilidad:** stateless, índices GIN sobre JSONB, listo para colas Celery.
