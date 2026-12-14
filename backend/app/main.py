"""FastAPI app entrypoint.

Wires config, logging, middleware, security headers, exception handlers
and routers. Kept intentionally small — the app grows by mounting
module routers under /api/v1.
"""

from __future__ import annotations

import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from slowapi.errors import RateLimitExceeded
from sqlalchemy import text
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response
from starlette.types import Scope
from structlog.contextvars import bind_contextvars, clear_contextvars

from app.api.router import api_router
from app.core.config import settings
from app.core.database import engine
from app.core.exceptions import register_exception_handlers, unhandled_problem
from app.core.logging import configure_logging, log
from app.core.rate_limit import limiter
from app.core.request_context import RequestInfo, set_request_info

# SEC-13: solo aceptar X-Request-ID seguro para prevenir log/header injection.
_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")

# SEC-09: CSP estricta para la SPA servida todo-en-uno (equivalente a frontend/nginx.conf).
_SPA_CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: blob:; frame-src 'self' blob:; font-src 'self' data:; "
    "connect-src 'self'; frame-ancestors 'none'; object-src 'none'; "
    "base-uri 'self'; form-action 'self'"
)
_API_CSP = "default-src 'none'; frame-ancestors 'none'"

# PERF-04: resultado cacheado al arranque (evita leer alembic.ini en cada /health).
_migrations_pending: bool = False


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    global _migrations_pending
    configure_logging()
    log.info("app.starting", env=settings.APP_ENV)
    pending = _pending_migrations()
    _migrations_pending = pending is not None
    if pending:
        log.error(
            "app.migrations_pending",
            head=pending,
            fix="alembic upgrade head  (Docker: docker compose exec backend alembic upgrade head)",
        )
    else:
        from app.modules.tenants.service import ensure_platform_admin

        ensure_platform_admin()
    yield
    log.info("app.stopping")


class RequestIdMiddleware(BaseHTTPMiddleware):
    """Assigns a validated request_id, binds it to structlog context and echoes it back."""

    async def dispatch(self, request: Request, call_next):  # type: ignore[no-untyped-def]
        raw_rid = (request.headers.get("X-Request-ID") or "").strip()
        rid = raw_rid if _REQUEST_ID_RE.match(raw_rid) else uuid4().hex
        request.state.request_id = rid
        bind_contextvars(request_id=rid)
        set_request_info(
            RequestInfo(
                ip=request.client.host if request.client else None,
                user_agent=(request.headers.get("user-agent") or "")[:512] or None,
                request_id=rid,
            )
        )
        try:
            response = await call_next(request)
        finally:
            clear_contextvars()
        response.headers["X-Request-ID"] = rid
        return response


class ErrorBoundaryMiddleware(BaseHTTPMiddleware):
    """Convierte errores no controlados en JSON DENTRO de la pila de CORS.

    Sin esto, Starlette responde el 500 desde la capa más externa, sin
    cabeceras CORS, y el navegador solo ve «TypeError: Failed to fetch».
    """

    async def dispatch(self, request: Request, call_next):  # type: ignore[no-untyped-def]
        try:
            return await call_next(request)
        except Exception as exc:
            return unhandled_problem(request, exc)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):  # type: ignore[no-untyped-def]
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains"
        response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
        response.headers["X-Permitted-Cross-Domain-Policies"] = "none"
        if request.url.path.startswith("/assets/"):
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        else:
            response.headers["Cache-Control"] = response.headers.get("Cache-Control", "no-store")
        if request.url.path.startswith("/api/"):
            response.headers["Content-Security-Policy"] = _API_CSP
        elif not request.url.path.startswith("/assets/"):
            response.headers["Content-Security-Policy"] = _SPA_CSP
        return response


app = FastAPI(
    title="Flowly API",
    version="0.1.0",
    lifespan=lifespan,
    openapi_url="/api/v1/openapi.json" if settings.docs_enabled else None,
    docs_url="/docs" if settings.docs_enabled else None,
    redoc_url="/redoc" if settings.docs_enabled else None,
)

# Rate limiter wiring (slowapi) con respuesta RFC-7807 en español.
app.state.limiter = limiter


@app.exception_handler(RateLimitExceeded)
async def rate_limit_handler(request: Request, exc: RateLimitExceeded) -> JSONResponse:
    return JSONResponse(
        status_code=429,
        content={
            "type": "https://gdd/errors/rate-limit",
            "title": "Límite de solicitudes excedido",
            "status": 429,
            "detail": (
                "Has realizado demasiadas solicitudes seguidas. "
                "Espera un momento e intenta de nuevo."
            ),
            "instance": getattr(request.state, "request_id", ""),
        },
    )

# El último en agregarse es el más externo: CORS envuelve a todos, y
# ErrorBoundary (el más interno) garantiza que hasta un 500 lleve CORS.
app.add_middleware(ErrorBoundaryMiddleware)
app.add_middleware(RequestIdMiddleware)
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(GZipMiddleware, minimum_size=1000)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
)

register_exception_handlers(app)

# All business routers are mounted through a single composition root.
app.include_router(api_router, prefix="/api/v1")


def _pending_migrations() -> str | None:
    """Revisión head del código si la base está atrasada; None si está al día."""
    try:
        from alembic.config import Config
        from alembic.runtime.migration import MigrationContext
        from alembic.script import ScriptDirectory

        ini = Path(__file__).resolve().parent.parent / "alembic.ini"
        cfg = Config(str(ini))
        cfg.set_main_option("script_location", str(ini.parent / "alembic"))
        head = ScriptDirectory.from_config(cfg).get_current_head()
        with engine.connect() as conn:
            current = MigrationContext.configure(conn).get_current_revision()
        return head if current != head else None
    except Exception as exc:  # el chequeo nunca debe tumbar la API
        log.warning("health.migration_check_failed", error=str(exc))
        return None


@app.get("/health/live", tags=["_infra"])
def health_live() -> dict[str, str]:
    """Liveness probe ultraligero (sin consultas a BD ni disco)."""
    return {"status": "ok"}


@app.get("/health", tags=["_infra"])
def health() -> dict[str, str]:
    """Readiness probe sin exposición de versiones internas ni comandos (SEC-12 / PERF-04)."""
    if _migrations_pending:
        return {"status": "degraded"}
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception as exc:
        log.warning("health.db_check_failed", error=str(exc))
        return {"status": "degraded"}
    return {"status": "ok"}


def _resolve_spa_dir() -> Path | None:
    """Devuelve el directorio dist/ del frontend si está empaquetado junto a la API."""
    candidates: list[Path] = []
    if settings.FRONTEND_DIST_DIR.strip():
        candidates.append(Path(settings.FRONTEND_DIST_DIR.strip()))
    candidates.append(Path(__file__).resolve().parent.parent / "static_frontend")
    for candidate in candidates:
        resolved = candidate.resolve()
        if (resolved / "index.html").is_file():
            return resolved
    return None


class ImmutableStaticFiles(StaticFiles):
    """Activos con hash de Vite servidos con caché inmutable de 1 año."""

    async def get_response(self, path: str, scope: Scope) -> Response:
        response = await super().get_response(path, scope)
        if response.status_code == 200:
            response.headers.setdefault("Cache-Control", "public, max-age=31536000, immutable")
        return response


def _mount_spa(target_app: FastAPI, spa_dir: Path) -> None:
    assets_dir = spa_dir / "assets"
    if assets_dir.is_dir():
        target_app.mount(
            "/assets", ImmutableStaticFiles(directory=str(assets_dir)), name="spa-assets"
        )

    @target_app.get("/{full_path:path}", include_in_schema=False)
    def serve_spa(full_path: str) -> FileResponse:
        if full_path == "api" or full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not Found")
        if full_path:
            target = (spa_dir / full_path).resolve()
            if target.is_relative_to(spa_dir) and target.is_file():
                return FileResponse(target)
        return FileResponse(spa_dir / "index.html", headers={"Cache-Control": "no-cache"})


_SPA_DIR = _resolve_spa_dir()
if _SPA_DIR is not None:
    _mount_spa(app, _SPA_DIR)
