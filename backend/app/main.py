"""FastAPI app entrypoint.

Wires config, logging, middleware, security headers, exception handlers
and routers. Kept intentionally small — the app grows by mounting
module routers under /api/v1.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from structlog.contextvars import bind_contextvars, clear_contextvars

from app.api.router import api_router
from app.core.config import settings
from app.core.exceptions import register_exception_handlers, unhandled_problem
from app.core.logging import configure_logging, log
from app.core.rate_limit import limiter
from app.core.request_context import RequestInfo, set_request_info


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    configure_logging()
    log.info("app.starting", env=settings.APP_ENV)
    pending = _pending_migrations()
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
    """Assigns a request_id, binds it to structlog context and echoes it back."""

    async def dispatch(self, request: Request, call_next):  # type: ignore[no-untyped-def]
        rid = (request.headers.get("X-Request-ID") or uuid4().hex)[:64]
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
            response.headers["Content-Security-Policy"] = (
                "default-src 'none'; frame-ancestors 'none'"
            )
        return response


app = FastAPI(
    title="Flowly API",
    version="0.1.0",
    lifespan=lifespan,
    openapi_url="/api/v1/openapi.json" if settings.docs_enabled else None,
    docs_url="/docs" if settings.docs_enabled else None,
    redoc_url="/redoc" if settings.docs_enabled else None,
)

# Rate limiter wiring (slowapi)
app.state.limiter = limiter
app.add_exception_handler(
    RateLimitExceeded,
    _rate_limit_exceeded_handler,  # type: ignore[arg-type]
)

# El último en agregarse es el más externo: CORS envuelve a todos, y
# ErrorBoundary (el más interno) garantiza que hasta un 500 lleve CORS.
app.add_middleware(ErrorBoundaryMiddleware)
app.add_middleware(RequestIdMiddleware)
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

register_exception_handlers(app)

# All business routers are mounted through a single composition root.
app.include_router(api_router, prefix="/api/v1")


def _pending_migrations() -> str | None:
    """Revisión head del código si la base está atrasada; None si está al día."""
    try:
        from pathlib import Path

        from alembic.config import Config
        from alembic.runtime.migration import MigrationContext
        from alembic.script import ScriptDirectory

        from app.core.database import engine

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


@app.get("/health", tags=["_infra"])
def health() -> dict[str, str]:
    pending = _pending_migrations()
    if pending:
        return {
            "status": "degraded",
            "detail": f"Migraciones pendientes: ejecute «alembic upgrade head» (head={pending})",
        }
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


def _mount_spa(target_app: FastAPI, spa_dir: Path) -> None:
    assets_dir = spa_dir / "assets"
    if assets_dir.is_dir():
        target_app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="spa-assets")

    @target_app.get("/{full_path:path}", include_in_schema=False)
    def serve_spa(full_path: str) -> FileResponse:
        if full_path == "api" or full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not Found")
        if full_path:
            target = (spa_dir / full_path).resolve()
            if target.is_relative_to(spa_dir) and target.is_file():
                return FileResponse(target)
        return FileResponse(spa_dir / "index.html")


_SPA_DIR = _resolve_spa_dir()
if _SPA_DIR is not None:
    _mount_spa(app, _SPA_DIR)
