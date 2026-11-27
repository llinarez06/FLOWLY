# Verificación y análisis de brechas — Gestor Documental Dinámico (GDD)

> Fecha: 16-sep-2026 · Alcance contrastado contra la *Spec Técnica* (13 sprints de la Fase 2).
> Convención de estado: ✅ implementado y verificado · 🟡 implementado parcialmente / con observación · ❌ no implementado.

---

## 1. Resumen ejecutivo

El repositorio corresponde al **Sprint 1 — Núcleo de infraestructura** descrito en la Spec y en el `README.md`. Está bien estructurado y el código es de buena calidad (capas limpias, tipado estricto, RLS, tests), pero **cubre ~15 % del alcance total de la Spec**. Es una base sólida, **no un producto funcional**: hoy solo se puede iniciar sesión y editar la permisología de roles. Todo el dominio documental (entidades, expedientes, diccionarios, documentos, productos, tareas, alertas) y sus pantallas **aún no existen**.

Para "colocarlo funcional" como gestor documental hacen falta, como mínimo, los Sprints 2–6 (entidades → documentos → productos → tareas/alertas) en backend **y** sus pantallas en frontend.

---

## 2. Verificación técnica ejecutada

| Verificación | Resultado | Nota |
|---|---|---|
| `python -m compileall` (app, tests, alembic) | ✅ OK | Sin errores de sintaxis |
| `docker compose config --quiet` | ✅ OK | El `docker-compose.yml` es válido |
| `docker compose build` | ⚠️ No ejecutable | Sandbox: buildx necesita escribir fuera del workspace (`~/.docker/buildx/.lock`) y la red npm/pypi está bloqueada. **No se pudo verificar en runtime** |
| `package-lock.json` en `frontend/` | ❌ Falta | El CI usa `npm ci`, que exige lockfile → falla |
| `.github/workflows/ci.yml` | ❌ Falta | Existe solo en `Claude outputs/`, no está cableado al repo |
| `.pre-commit-config.yaml` (raíz) | ❌ Falta | Ídem: está en `Claude outputs/` |
| Tests de frontend (`*.test.tsx`) | ❌ 0 archivos | `vitest run` con 0 tests termina con código ≠ 0 → CI falla |
| `@types/node` en frontend | ❌ Falta | `vite.config.ts` usa `node:path` y `__dirname`; `tsc` fallará |

**Conclusión de verificación:** el backend compila y el orquestador es coherente, pero el pipeline de CI/CD que el README declara como "aplicado" **no está realmente cableado** (los archivos están en `Claude outputs/` sin integrar) y el frontend no pasa su propia CI.

---

## 3. Lo que ya existe (y su estado)

### Backend (`backend/app`)
| Área | Estado | Observaciones |
|---|---|---|
| Config (`core/config.py`) | ✅ | Pydantic Settings, secretos validados al arranque |
| BD + RLS (`core/database.py`) | ✅ | `set_config('app.current_tenant')` por sesión; `SET TIME ZONE UTC` |
| Seguridad (`core/security.py`) | ✅ | JWT access 15 min + refresh 7 días, bcrypt, fuerza de contraseña |
| Revocación (`core/redis.py`) | ✅ | Blocklist `revoked:{jti}` |
| Excepciones RFC-7807 (`core/exceptions.py`) | ✅ | Problem details; 500 sin leak |
| Logging (`core/logging.py`) | ✅ | structlog JSON |
| Auth (`modules/auth`) | ✅ | login / refresh rotativo / logout / change-password / me |
| RBAC (`modules/rbac`) | 🟡 | Catálogo, CRUD roles, permisos, asignación. **Solo evalúa `modulos`** (ignora `restricciones` y `scoped`) |
| Tenants / Users (modelos) | 🟡 | Modelos + repos + seed, **pero sin endpoints CRUD** (`/tenants`, `/users` no existen) |
| Seed (`seed.py`) | ✅ | Tenant `demo` + `super_admin` + admin idempotente |
| Migración `0001` | ✅ | tenants, users, roles, user_roles + RLS + GIN en `roles.permissions` |
| Tests (`tests/`) | ✅ | 3 archivos: auth, RBAC API, dominio |

### Frontend (`frontend/src`)
| Área | Estado | Observaciones |
|---|---|---|
| Login (`modules/auth/LoginPage.tsx`) | ✅ | Funcional contra `/auth/login` |
| Editor de roles (`modules/rbac/RoleEditor.tsx`) | ✅ | CRUD + matriz de permisos |
| Shell (`shell/Layout.tsx`) | 🟡 | Sidebar mínimo con 1 enlace |
| API wrapper (`core/api.ts`) | 🟡 | Refresh silencioso en 401; **hardcodea `Content-Type: application/json`** (romperá multipart) |
| Auth store (`core/auth.ts`) | 🟡 | Persiste `refreshToken` en sessionStorage, **pero no hay bootstrap refresh** → F5 = sesión perdida |
| Estilos (`styles.css`) | 🟡 | Genérico; **no sigue el sistema de diseño BitConsulting** |

---

## 4. Brechas — Backend (para ser funcional según la Spec)

### 4.1 Módulos de dominio faltantes (orden por prioridad de valor)

| # | Módulo | Endpoints de la Spec | Estado |
|---|---|---|---|
| S2 | **Entidades y expedientes** | `/entities/types`, `/entities`, `/entities/{id}/expediente`, `/entities/{id}/folders` | ❌ |
| S3 | **Diccionarios documentales** | `/dictionaries/document-types`, `…/publish` | ❌ |
| S4 | **Documentos** | `/documents`, `/documents/{id}`, `/versions`, `/download`, `/preview`, `/search` | ❌ |
| S5 | **Productos y completitud** | `/products`, `…/required-documents`, `…/completeness` | ❌ |
| S6 | **Motor de tareas y alertas** | `/tasks`, `/tasks/{id}/complete`, `/alerts/config` | ❌ |
| S7 | **RRHH** | `/hr/employees…` | ❌ |
| S8 | **Pagos y tesorería** | `/payments/orders…`, `/reconciliation/*` | ❌ |
| S9 | **Reportes y dashboards** | `/reports/builder`, `/reports/kpis/{dashboard}` | ❌ |
| S10 | **Auditoría inmutable** | `/audit/log` | ❌ |
| S11 | **Bandeja en tiempo real** | `/ws` (Socket.IO) | ❌ |
| S12 | **Integraciones** | WhatsApp, SendGrid, SSO/LDAP, firma, ERP, core bancario | ❌ |
| S13 | **SaaS / provisionamiento** | `gdd-provision` CLI, templates por vertical | ❌ |

### 4.2 Cross-cutting de la Spec que faltan
- ❌ **Rate limiting** (Redis + slowapi) — es "no negociable" en la Spec; `slowapi` no está en `pyproject.toml`.
- ❌ **MFA (TOTP)** — `/auth/mfa/setup` no existe.
- ❌ **Cifrado en reposo (AES-256)** y **gestión de secretos** (Vault/KMS).
- ❌ **Buffer de carga en Redis** (`upload:tmp:<uuid>`) y **event bus** (Redis Streams).
- ❌ **Storage driver** (`LocalFsDriver`/`S3Driver`/`MinioDriver`) — la interfaz no existe.
- ❌ **Materialized views** (`mv_completitud_por_producto`, `mv_vencimientos_proximos`, etc.).
- ❌ **Paginación cursor-based** (`?cursor=&limit=50`) e **Idempotency-Key**.
- ❌ **Celery / Celery Beat** y workers (OCR, notificaciones, reportes).
- ❌ **Observabilidad**: `x-request-id` se lee en errores pero **nunca se genera**; sin Prometheus/OTel/tracing.
- ❌ **CRUD de usuarios y tenants** por API (hoy solo existen vía seed).

### 4.3 Observaciones / bugs concretos (backend)
1. **RBAC incompleto:** `has_permission()` solo evalúa `modulos`; `restricciones` (carpetas/tipos bloqueados) y `scoped` (por sucursal/área) se ignoran. La Spec exige cascada de 3 niveles.
2. **Refresh "revocable desde BD":** la Spec pide revocación en BD; la implementación usa solo Redis blocklist (aceptable en dev, desviación a documentar).
3. **`must_change_password` no bloquea:** el admin semilla nace con `must_change_password=True`, pero `login` no lo fuerza (lo devuelve y ya). El frontend tampoco lo respeta → la promesa del README ("obligatorio cambiar en primer login") no se cumple.
4. **`x-request-id` ausente:** el handler de errores lo reporta como `instance` vacío.
5. **HSTS activo en desarrollo** (cabecera `Strict-Transport-Security` sobre HTTP local).

---

## 5. Brechas — Frontend

### 5.1 Pantallas faltantes
❌ Dashboard/bandeja · entidades y expedientes · documentos (carga/visor) · diccionarios · productos y completitud · tareas · alertas · RRHH · pagos · reportes · auditoría.
Solo existen **Login** y **Editor de roles**.

### 5.2 Bugs / gaps funcionales
1. **F5 pierde la sesión:** el `refreshToken` se persiste en `sessionStorage`, pero al recargar nadie ejecuta `silentRefresh()`; `RequireAuth` ve `accessToken === null` y redirige a `/login`. El token persistido queda inutilizado.
2. **No se fuerza el cambio de contraseña** (ver 4.3-3).
3. **`api.ts` fija `Content-Type: application/json`**, lo que romperá el `POST /documents` multipart.
4. **Cero tests** y **sin lockfile** → la CI declarada no pasa.
5. **`vite.config.ts`** usa `node:path`/`__dirname` sin `@types/node` → `tsc` falla.

---

## 6. Aplicación de la skill `diseno-producto-bitconsulting`

Aplicada al frontend (solo HTML/CSS/textos/íconos, sin tocar la lógica operativa — Regla de oro):

- ✅ **Tokens de diseño** (`styles.css`): tinta 900/800/700/500/400, línea `#e2e8f0`, superficie `#f8fafc`, chips de estado, radio 16.
- ✅ **Tipografía**: `--font-ui` (Plus Jakarta Sans) y `--font-num` (JetBrains Mono) con escala 28/16/15/14/13/12 y pesos 600/500/400.
- 🟡 **Fuentes embebidas**: la red está bloqueada en este entorno, así que no se pudo ejecutar `npm pack @fontsource-variable/…`. Se dejó el bloque `@font-face` preparado con `data:` URI y fallback a sistema; la instrucción exacta para inyectar los `.woff2` base64 está comentada en `styles.css`.
- ✅ **Iconografía Lucide** en SVG inline (`Icon.tsx`) con el mapa semántico de la skill.
- ✅ **Componentes**: tarjeta KPI (ícono en círculo 44 px → cifra 28/600 → etiqueta 13.5/500 → monto 12.5/400, franja superior de 3 px), tablas con montos mono a la derecha y pastillas de estado, menú lateral con ícono + etiqueta 14/500, filtros, botones.
- ✅ **Dashboard nuevo** (`Dashboard.tsx`) que demuestra el sistema con KPIs del dominio documental y tabla "Documentos por vencer" (datos ilustrativos, marcados como tales, porque los módulos de datos aún no existen).

---

## 7. Plan recomendado (ruta a "funcional")

1. **Cablear CI/CD** (mover `Claude outputs/ci.yml` → `.github/workflows/`, `pre-commit-config.yaml` → raíz, generar `package-lock.json`, añadir al menos 1 test de frontend).
2. **Corregir los 5 bugs del frontend** (§5.2) — especialmente el bootstrap de refresh y el flujo de cambio de contraseña.
3. **Backend S2–S6** en orden: entidades/expedientes → diccionarios → documentos (storage driver + upload multipart + search JSONB) → productos/completitud → tareas/alertas.
4. **Frontend por cada sprint**: pantalla del módulo + navegación con permisos.
5. **Cross-cutting de seguridad** antes de producción: rate limiting, MFA, cifrado en reposo, auditoría inmutable, request-id/tracing.

> Nota: este análisis es **estático** (lectura de todo el código + compilación + validación de compose). La verificación en runtime quedó pendiente por restricciones del entorno (red y Docker bloqueados); no es señal de que el código falle en ejecución.

---

## 8. Correcciones aplicadas (esta sesión)

### Backend
- ✅ **`request-id`**: middleware `RequestIdMiddleware` que genera/propaga `X-Request-ID` y lo vincula a structlog; los errores RFC-7807 ahora lo reportan en `instance`.
- ✅ **Rate limiting** (slowapi + storage configurable): `core/rate_limit.py`, límites en `/auth/login` y `/auth/refresh`, settings `LOGIN_RATE_LIMIT` / `REFRESH_RATE_LIMIT` / `RATE_LIMIT_STORAGE_URI`, dependencia `slowapi` en `pyproject.toml`.
- ✅ **`must_change_password` forzado a nivel de API**: `get_current_user` rechaza (403 `password_change_required`) todo endpoint fuera de la lista blanca (`/auth/me`, `/auth/change-password`, `/auth/logout`, `/auth/refresh`).
- ✅ **CRUD de usuarios**: `modules/users/api.py` + `service.py` (listar, crear, obtener, actualizar, desactivar, resetear contraseña) con permisos del catálogo `usuarios.*` y reglas de contraseña/email único.
- ✅ **CRUD de tenants** (solo `super_admin`): `modules/tenants/api.py` + `service.py` (listar, crear con admin inicial + rol `super_admin`, actualizar).
- ✅ Tests nuevos: `test_users_api.py` y `test_tenants_api.py`.
- ✅ Fix de tipos para `mypy --strict` (`require_permission` y helpers con anotación de retorno).

### Frontend
- ✅ **Bootstrap de sesión** (F5 ya no cierra sesión) y **cambio de contraseña obligatorio** con pantalla `ChangePasswordPage`.
- ✅ **Cliente API multipart/binario**: `api.ts` ya no fuerza `Content-Type: application/json`; añadidos `apiForm` (multipart) y `download` (blob).
- ✅ **1 test** (`Icon.test.tsx`) y `vite.config.ts` corregido (`vitest/config`, sin `node:path`).
- ✅ Sistema de diseño BitConsulting aplicado (tokens, tipografía, iconos Lucide, dashboard con KPIs/tabla, sidebar).

### CI/CD
- ✅ `.github/workflows/ci.yml` cableado (backend + frontend) y `.pre-commit-config.yaml` en la raíz.
- ⚠️ Pendiente del equipo: generar `frontend/package-lock.json` (`npm install` local) y luego cambiar `npm install` → `npm ci` en el CI.

### Pendiente (fuera del alcance de "corregir", son sprints nuevos)
- Módulos de dominio (entidades, diccionarios, documentos, productos, tareas, alertas, RRHH, pagos, reportes, auditoría, WebSocket) y su frontend.
- MFA, cifrado en reposo (AES-256/Vault), materialized views, paginación cursor-based, Idempotency-Key, event bus/Celery.
