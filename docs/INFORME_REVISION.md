# Informe de revisión e intervención — 2026-11-09

## 1. Alcance revisado

- Backend completo (`app/core`, `app/domain`, `app/modules/*`, `alembic`, `tests`).
- Frontend completo (`src/core`, `src/shell`, `src/components`, `src/modules/*`).
- Docker (`docker-compose.yml`, Dockerfiles), CI (`.github/workflows/ci.yml`), pre-commit y variables de entorno.
- Documentación existente (`README.md`, `docs/ANALISIS_ESTADO_Y_BRECHAS.md`).

## 2. Estructura aplicada: monolito modular

El backend ya tenía una base modular; se consolidó y se hicieron explícitas las reglas:

- Nuevo composition root `backend/app/api/router.py`: `main.py` ya no conoce routers individuales.
- Comunicación entre módulos **solo por `service.py`**:
  - `auth` → `tenants.service` + `users.service`.
  - `tenants` → `users.service` + `rbac.service`.
  - `users` → `rbac.service`.
  - `core/deps.py` → `rbac.service` + `users.service`.
- Se eliminaron imports cruzados a `repository.py` (solo quedan en `seed.py` y fixtures de test, que son composition roots).
- `__init__.py` de cada módulo documenta su interfaz pública.
- Se añadió `docs/ARQUITECTURA_MONOLITO_MODULAR.md` con reglas, flujo de request y checklist para nuevos módulos.

## 3. Docker: qué faltaba y qué se hizo

Faltaba / estaba incompleto:

- El Dockerfile del backend hacía `pip install -e ".[dev]"` antes de copiar `app/` (build frágil) y no tenía target de producción.
- No había `.dockerignore` (se enviaban `node_modules`, `.venv`, tests, etc. al contexto).
- No existía imagen de producción del frontend ni configuración de Nginx/proxy.
- El frontend dev no usaba el lockfile (`npm ci`).
- No había healthcheck del backend en Compose ni espera real a que estuviera sano.
- No existía compose de producción ni entrypoint con migraciones + seed.

Añadido / corregido:

- `backend/Dockerfile` multi-stage: `dev` (hot reload) y `runtime` (sin dev deps).
- `backend/docker-entrypoint.sh`: `alembic upgrade head` → seed → uvicorn.
- `backend/.dockerignore`, `frontend/.dockerignore`.
- `frontend/Dockerfile` (build Vite + Nginx) y `frontend/nginx.conf` con proxy `/api/` → `backend:8000`.
- `frontend/Dockerfile.dev` con `npm ci` y `package-lock.json`.
- `docker-compose.prod.yml` (imágenes autocontenidas, puertos 8080/8000).
- Healthchecks y `depends_on: condition: service_healthy`.
- Rate limiting compartido por Redis (`RATE_LIMIT_STORAGE_URI=redis://redis:6379/1`).
- Imágenes con nombres distintos (`gdd-backend:dev/prod`, `gdd-frontend:dev/prod`) para que un build no pise al otro.

## 4. Bugs reales encontrados y corregidos

1. **Login del seed fallaba con 422**: `admin@demo.local` es un dominio reservado y `email-validator` 2.3 lo rechaza. Se cambió el seed a `admin@demo.bitconsulting.com` (`.env`, `.env.example`, `config.py`, login, README y docs).
2. **CSS roto en desarrollo**: `styles.css` tenía un `*/` anidado dentro del comentario inicial (`/* OFL-1.1 license */`), lo que cerraba el comentario antes de tiempo y hacía que PostCSS devolviera 500. Corregido.
3. **Errores de validación no serializables**: `exc.errors()` incluye objetos `ValueError` en `ctx`; el handler RFC-7807 intentaba serializarlos y lanzaba `TypeError`. Se aplicó `jsonable_encoder`.
4. **Contraseña débil devolvía 422 en vez de 400**: el `min_length` del schema se ejecutaba antes que la regla de negocio. Se dejó la validación de fortaleza en el servicio para responder 400 con detalle.
5. **Crear rol duplicado devolvía 500**: `rbac.service` lanzaba `ValueError`; ahora lanza `HTTPException 409`.

## 5. Verificación ejecutada

| Verificación | Resultado |
|---|---|
| `docker compose config` (dev y prod) | ✅ |
| Build backend dev + runtime | ✅ |
| Build frontend dev + producción (Nginx) | ✅ |
| `pytest` backend | ✅ **32 passed** |
| `ruff check` + `ruff format --check` | ✅ |
| `mypy --strict` | ✅ 45 archivos, 0 errores |
| `npm run typecheck` | ✅ |
| `npm run lint` | ✅ |
| `npm run test:ci` | ✅ 1 test |
| `npm run build` | ✅ |
| Runtime dev (5173 / 8000) | ✅ login + API + SPA |
| Runtime prod (8080 / 8000) | ✅ SPA + proxy `/api` + login |

## 6. Cómo verlo

Desarrollo (ya levantado):

- http://localhost:5173
- Swagger: http://localhost:8000/docs
- Tenant `demo` · `admin@demo.bitconsulting.com` · `ChangeMe123!` (fuerza cambio de contraseña).

Producción local:

```bash
docker compose -f docker-compose.prod.yml up -d --build
# http://localhost:8080
```

## 7. Pendiente funcional (no estructural)

La arquitectura ya tiene el lugar para los siguientes módulos; falta implementarlos:

productos/completitud, tareas, alertas, pagos, reportes y auditoría. Ver `docs/ANALISIS_ESTADO_Y_BRECHAS.md`.

## 8. Skill `diseno-producto-bitconsulting` aplicada

Se aplicó la skill de diseño de producto sin tocar lógica operativa ni datos:

- **Fuentes embebidas:** `frontend/src/fonts.css` contiene Plus Jakarta Sans (200–800) y JetBrains Mono (100–800) como WOFF2 en base64, subconjunto latin, con `font-display: swap`. No hay peticiones a Google Fonts ni a ningún dominio externo.
- **Tipografía y tokens:** se mantienen los tokens de la skill (`--font-ui`, `--font-num`, escala 28/16/15/14/13/12, tintas, chips de estado).
- **Ajustes visuales:** montos de tabla en mono 13 px, etiquetas de filtros 12.5/600, KPI 3 por fila hasta 1560 px (4 desde 1561), sin mayúsculas sostenidas en etiquetas de sección.
- **Corrección detectada en capturas:** el nombre y el correo del usuario se solapaban en el pie del menú; ahora se apilan en dos líneas y el correo se trunca con elipsis.
- **Hot reload:** se activó `server.watch.usePolling` en Vite para que los cambios se detecten de forma confiable con Docker Desktop + bind mount de Windows.

### Verificación visual (Playwright, 1600 y 1366 px)

| Comprobación | Resultado |
|---|---|
| `document.fonts.check('600 16px "Plus Jakarta Sans"')` | ✅ true |
| `document.fonts.check('500 13px "JetBrains Mono"')` | ✅ true |
| Hojas de estilo externas | ✅ ninguna |
| Peticiones externas | ✅ 0 |
| Errores de consola / página | ✅ 0 |
| Desborde horizontal | ✅ 0 |
| Textos/pastillas recortadas | ✅ 0 |
| KPIs y filas de la tabla | ✅ idénticos (solo cambió CSS/fuentes) |

Capturas y reporte: `frontend/visual-check/` (`summary.json` + PNG por pantalla y viewport). Script reproducible: `frontend/scripts/visual-check.cjs`.

## 9. Taxonomía documental y carga de documentos

Se implementó el flujo completo **Case Definition → Categoría → Caso → Documento**:

- Backend: nuevos módulos `taxonomy`, `cases` y `documents`; migración `0003_taxonomy_documents`.
- Tipos de campo: texto, numérico, fecha, fecha/hora, diccionario, tabla con columnas configurables y checkbox.
- Metadata validada en servidor (tipo, obligatoriedad, opciones, claves desconocidas, tablas).
- Carga multipart con storage local (`storage_data`), descarga y borrado; extensiones peligrosas bloqueadas y límite de 25 MB.
- Frontend: builder de campos, gestión de categorías, creación de casos con metadata dinámica, detalle con documentos y formulario de carga con metadata, y listado global de documentos.
- Diccionarios documentales: listas reutilizables con elementos ordenables y estado activo/inactivo; los campos `dictionary` de definiciones y categorías pueden referenciarlas.
- Recursos humanos: definición de caso «Empleado» con categorías configurables (datos personales, contrato y cargo, documentos laborales) y vista `/hr` filtrada.
- Permisos: `taxonomia.*`, `diccionarios.*`, `entidades.*` (casos) y `documentos.*`.

### Verificación

| Check | Resultado |
|---|---|
| Tests backend (incluye taxonomía, diccionarios, casos y documentos) | ✅ **39 passed** |
| `ruff` + `mypy --strict` | ✅ |
| Frontend typecheck / lint / test / build | ✅ |
| Carga real de documento desde la UI (Playwright) | ✅ archivo + metadata visibles y descargables |
| Verificación visual 1600/1366 | ✅ 0 errores, 0 peticiones externas, 0 desbordes |
| Guarda de tests | ✅ `conftest.py` impide ejecutar contra la base de desarrollo |

El script visual ahora recorre panel, diccionarios, taxonomía, casos, documentos, roles, recursos humanos, detalle de caso y formulario de carga; capturas en `frontend/visual-check/`.

> Nota operativa: la base de desarrollo se reinició y re-sembró durante esta sesión para eliminar datos de pruebas. El admin demo vuelve a `admin@demo.bitconsulting.com` / `ChangeMe123!` y exige cambio en el primer login. Para la verificación visual se usa `qa.visual@demo.bitconsulting.com` / `VisualCheck!123`.

## 10. Aplicación visual del skill GROWTH ERP en módulos existentes

Se aplicó el sistema visual del skill a las pantallas ya existentes, sin crear un módulo nuevo:

- Tokens globales: canvas `#F2F7F6`, tarjetas blancas, sombra `0 4px 20px rgba(0,0,0,.03)`, primario teal `#0D9488`, hover `#0F766E`, acento suave `#E6F4F1`.
- Sidebar agrupado en Operación, Configuración y Control; estado activo con fondo menta e indicador teal.
- Topbar con breadcrumb dinámico, indicador de entorno seguro y usuario.
- Hero institucional en el Panel de control con acciones rápidas.
- Botones primarios, focos de formularios, tablas, pastillas y tarjetas KPI heredan la nueva paleta.
- La entrada «Auditoría» permanece como «Pronto»; no se agregó una vista de auditoría.


