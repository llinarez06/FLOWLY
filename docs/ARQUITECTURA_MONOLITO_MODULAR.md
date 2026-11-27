# Arquitectura — Monolito modular (GDD)

## 1. Decisión arquitectónica

El sistema se despliega como **un solo backend FastAPI** (un único proceso/imagen) y **un solo frontend React**, pero el código se organiza en **módulos de negocio con límites explícitos**. Esto evita los costos operativos de microservicios en esta etapa y, al mismo tiempo, permite extraer un módulo a servicio propio en el futuro sin reescribir su lógica.

```
Proyecto_Gestor_Documental_Dinamico/
├── backend/                     # Una sola aplicación desplegable
│   ├── app/
│   │   ├── main.py              # Bootstrap: config, middleware, lifespan
│   │   ├── api/
│   │   │   └── router.py        # Composition root: monta todos los módulos
│   │   ├── core/                # Infraestructura transversal compartida
│   │   │   ├── config.py
│   │   │   ├── database.py      # Engine + sesión + RLS por tenant
│   │   │   ├── deps.py          # Dependencias FastAPI (auth, permisos)
│   │   │   ├── security.py      # JWT, bcrypt, fortaleza de contraseña
│   │   │   ├── redis.py         # Revocación de tokens
│   │   │   ├── rate_limit.py
│   │   │   ├── exceptions.py    # RFC-7807
│   │   │   ├── storage.py       # Driver local de archivos (documentos)
│   │   │   └── logging.py
│   │   ├── domain/              # Reglas puras sin infraestructura
│   │   │   ├── fields.py        # Definiciones de campo y validación de metadata
│   │   │   └── permissions.py   # Catálogo de permisos
│   │   └── modules/             # Módulos de negocio (bounded contexts)
│   │       ├── auth/            # login, refresh, logout, cambio de clave
│   │       ├── users/           # CRUD de usuarios del tenant
│   │       ├── tenants/         # provisionamiento multi-tenant
│   │       ├── rbac/            # roles, permisos, asignación
│   │       ├── dictionaries/    # diccionarios y elementos para desplegables
│   │       ├── taxonomy/        # definiciones de caso, campos y categorías
│   │       ├── cases/           # casos/expedientes y su metadata
│   │       └── documents/       # archivos y metadata por categoría
│   │           ├── api.py       # Capa HTTP (router)
│   │           ├── schemas.py   # Contratos Pydantic
│   │           ├── service.py   # Casos de uso (interfaz pública)
│   │           ├── repository.py# Persistencia (privada del módulo)
│   │           └── models.py    # ORM del módulo
│   ├── alembic/                 # Migraciones versionadas
│   ├── tests/
│   ├── Dockerfile               # targets: dev y runtime
│   └── docker-entrypoint.sh
├── frontend/                    # SPA React + Vite
│   ├── src/
│   │   ├── core/                # Cliente API, store de sesión
│   │   ├── components/          # UI compartida
│   │   ├── shell/               # Layout / navegación
│   │   └── modules/             # Un folder por módulo de negocio
│   │       ├── auth/
│   │       ├── dashboard/
│   │       ├── dictionaries/
│   │       ├── taxonomy/
│   │       ├── cases/
│   │       ├── documents/
│   │       ├── audit/
│   │       └── rbac/
│   ├── Dockerfile               # build + Nginx (producción)
│   └── Dockerfile.dev           # Vite dev server
├── docs/
├── docker-compose.yml           # Desarrollo (hot reload)
└── docker-compose.prod.yml      # Producción (imágenes autocontenidas)
```

## 2. Reglas de dependencia

1. **Dentro de un módulo**, el flujo es `api -> service -> repository -> models`.
   - `api.py` no contiene reglas de negocio.
   - `repository.py` no conoce HTTP ni lanza `HTTPException`.
2. **Entre módulos**, solo se importa `service` (y `schemas` si aplica).
   - ❌ `from app.modules.users.repository import ...`
   - ✅ `from app.modules.users.service import get_by_email`
3. **`app/core`** puede importar servicios de módulos para dependencias de FastAPI (`deps.py`), porque es el borde de la aplicación. Los módulos no deben importar `app.core.deps`.
4. **`app/domain`** no importa ORM, FastAPI ni base de datos.
5. **`app/api/router.py`** es el único composition root HTTP. `main.py` no conoce routers individuales.
6. **`seed.py` / scripts** son composition roots de infraestructura: pueden usar repositorios porque orquestan varios módulos fuera de una request.

### Dependencias del dominio documental

```
dictionaries -> domain.fields (opciones para campos dictionary)
taxonomy     -> dictionaries.service (validar referencias) + domain.fields
cases        -> taxonomy.service + dictionaries.service (resolver opciones)
documents    -> cases.service + taxonomy.service + dictionaries.service
                + domain.fields + core.storage
```

`dictionaries` no conoce taxonomía, casos ni documentos. `taxonomy` no conoce casos ni documentos; `cases` no conoce documentos. Así se evita cualquier ciclo y cada módulo puede extraerse a un servicio si hiciera falta.

## 3. Flujo de una request

```
HTTP -> CORSMiddleware -> RequestId -> SecurityHeaders
     -> router del módulo (api.py)
     -> dependencia get_current_user (JWT + Redis + RLS del tenant)
     -> require_permission (rbac.service)
     -> service.py (reglas de negocio)
     -> repository.py (SQLAlchemy)
     -> PostgreSQL (RLS por tenant_id)
```

## 4. Multi-tenancy

- Todas las tablas de negocio tienen `tenant_id`.
- Cada request ejecuta `set_config('app.current_tenant', <uuid>, true)` antes de consultar; PostgreSQL RLS filtra por ese valor.
- El `tenant_id` viaja dentro del JWT (`tid`) y **nunca** se acepta desde el body.
- El rol `super_admin` es de sistema y hace bypass de la evaluación de permisos.

## 5. Añadir un módulo nuevo (checklist)

Ejemplo: `documents`.

1. Crear `backend/app/modules/documents/` con `models.py`, `schemas.py`, `repository.py`, `service.py`, `api.py`, `__init__.py`.
2. Definir el `router` en `api.py` con `prefix="/documents"`.
3. Añadir el módulo al catálogo de permisos si requiere acciones nuevas (`app/domain/permissions.py`).
4. Registrar el router en `app/api/router.py`.
5. Crear la migración Alembic e importar los modelos en `alembic/env.py`.
6. Añadir tests en `backend/tests/`.
7. En frontend, crear `src/modules/documents/` con la página y registrar la ruta en `src/App.tsx`.

## 6. Qué falta vs. la Spec

El repositorio cubre el núcleo (auth, RBAC, tenants, usuarios) y entidades/expedientes. Los módulos documentales, diccionarios, productos, tareas, alertas, RRHH, pagos, reportes y auditoría **aún no existen**; su lugar en la arquitectura ya está definido por la checklist anterior. Ver `docs/ANALISIS_ESTADO_Y_BRECHAS.md`.
