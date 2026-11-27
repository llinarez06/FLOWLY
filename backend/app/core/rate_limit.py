"""Rate limiter (slowapi) shared across routers.

Uses memory storage by default (works without Redis, single process).
For horizontal scaling, set RATE_LIMIT_STORAGE_URI=redis://host:6379/1.
"""

from __future__ import annotations

from slowapi import Limiter
from slowapi.util import get_remote_address

from app.core.config import settings

limiter = Limiter(
    key_func=get_remote_address,
    default_limits=[],
    storage_uri=settings.RATE_LIMIT_STORAGE_URI,
)
