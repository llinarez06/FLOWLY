"""Rate limiter (slowapi) shared across routers.

Uses memory storage by default (works without Redis, single process).
For horizontal scaling, set RATE_LIMIT_STORAGE_URI=redis://host:6379/1.
Empty or malformed URIs fall back safely to ``memory://`` so PaaS deployments
without a Redis add-on never fail with HTTP 500.
"""

from __future__ import annotations

from slowapi import Limiter
from slowapi.util import get_remote_address

from app.core.config import settings

_VALID_SCHEMES = ("memory://", "redis://", "rediss://", "unix://")


def _resolve_storage_uri() -> str:
    uri = (settings.RATE_LIMIT_STORAGE_URI or "").strip()
    if uri.startswith(_VALID_SCHEMES):
        return uri
    return "memory://"


_storage_uri = _resolve_storage_uri()
_storage_options: dict[str, object] = (
    {"socket_connect_timeout": 1, "socket_timeout": 1}
    if _storage_uri.startswith(("redis://", "rediss://", "unix://"))
    else {}
)

limiter = Limiter(
    key_func=get_remote_address,
    default_limits=[],
    storage_uri=_storage_uri,
    storage_options=_storage_options,  # type: ignore[arg-type]
    in_memory_fallback_enabled=True,
)
