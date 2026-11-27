"""Contexto de la petición HTTP (IP, user-agent, request-id) para la auditoría.

Se fija en el middleware y se lee desde los servicios sin acoplarlos a FastAPI.
"""

from __future__ import annotations

from contextvars import ContextVar
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class RequestInfo:
    ip: str | None = None
    user_agent: str | None = None
    request_id: str | None = None


_current: ContextVar[RequestInfo | None] = ContextVar("gdd_request_info", default=None)


def set_request_info(info: RequestInfo) -> None:
    _current.set(info)


def get_request_info() -> RequestInfo:
    return _current.get() or RequestInfo()
