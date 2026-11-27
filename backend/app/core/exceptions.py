"""RFC-7807 style problem details + centralized exception handlers."""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.logging import log


def _problem(
    request: Request,
    status_code: int,
    slug: str,
    title: str,
    detail: str,
    extra: dict[str, Any] | None = None,
) -> JSONResponse:
    request_id = getattr(request.state, "request_id", "") or request.headers.get("x-request-id", "")
    body: dict[str, Any] = {
        "type": f"https://gdd/errors/{slug}",
        "title": title,
        "status": status_code,
        "detail": detail,
        "instance": request_id,
    }
    if extra:
        body.update(extra)
    return JSONResponse(status_code=status_code, content=body)


def _is_schema_mismatch(exc: BaseException) -> bool:
    """Error típico de código nuevo contra una base sin migrar (tabla/columna inexistente)."""
    seen: BaseException | None = exc
    while seen is not None:
        sqlstate = getattr(seen, "sqlstate", None) or getattr(
            getattr(seen, "orig", None), "sqlstate", None
        )
        if sqlstate in {"42P01", "42703"}:  # undefined_table, undefined_column
            return True
        seen = seen.__cause__ or seen.__context__
    return False


def unhandled_problem(request: Request, exc: BaseException) -> JSONResponse:
    """Respuesta para errores no controlados.

    Se usa desde un middleware INTERNO (ver ``main.py``) para que la respuesta
    pase por CORS: así el navegador muestra el error real en lugar de un
    genérico «Failed to fetch».
    """
    log.error("unhandled_error", error=repr(exc), path=request.url.path, exc_info=exc)
    if _is_schema_mismatch(exc):
        return _problem(
            request,
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "schema-outdated",
            title="Base de datos sin migrar",
            detail=(
                "La base de datos no tiene las migraciones al día. "
                "Ejecute «alembic upgrade head» (en Docker: "
                "docker compose exec backend alembic upgrade head) y reintente."
            ),
        )
    return _problem(
        request,
        status.HTTP_500_INTERNAL_SERVER_ERROR,
        "internal-error",
        title="Error interno",
        detail="Ocurrió un error inesperado en el servidor. Referencia: "
        + (getattr(request.state, "request_id", "") or "—"),
    )


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(StarletteHTTPException)
    async def http_exc_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        slug_map = {401: "unauthorized", 403: "forbidden", 404: "not-found", 409: "conflict"}
        return _problem(
            request,
            exc.status_code,
            slug_map.get(exc.status_code, "http-error"),
            title=str(exc.detail),
            detail=str(exc.detail),
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exc_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
        return _problem(
            request,
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "validation-error",
            title="Datos invalidos",
            detail="La solicitud contiene datos con formato invalido",
            extra={"errors": jsonable_encoder(exc.errors())},
        )

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc: Exception) -> JSONResponse:
        # Respaldo: normalmente lo atrapa ErrorBoundaryMiddleware antes.
        return unhandled_problem(request, exc)
