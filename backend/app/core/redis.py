"""Redis client and blocklist helpers for token revocation.

When Redis is unavailable (e.g. single-instance PaaS deployments without a Redis
add-on), revocation falls back gracefully to a thread-safe in-memory TTL store
instead of raising HTTP 500. Persistent session invalidation on password change,
reset, deactivation, and refresh reuse is also enforced via ``users.token_version``
in PostgreSQL.

Atomic claim (``claim_token_revocation``) uses Redis ``SET ... NX EX`` (and a
mutex-protected check-and-set in memory) to prevent TOCTOU refresh-token races
(SEC-05).
"""

from __future__ import annotations

import threading
import time

from redis import Redis
from redis.exceptions import RedisError

from app.core.config import settings
from app.core.logging import log

_client: Redis | None = None
_redis_disabled_until: float = 0.0
_mem_lock = threading.Lock()
_mem_revoked: dict[str, float] = {}


_VALID_SCHEMES = ("redis://", "rediss://", "unix://")


def get_redis() -> Redis | None:
    global _client
    url = (settings.REDIS_URL or "").strip()
    if not url.startswith(_VALID_SCHEMES):
        return None
    if _client is None:
        _client = Redis.from_url(
            url,
            decode_responses=True,
            socket_connect_timeout=1.0,
            socket_timeout=1.0,
        )
    return _client


def _mem_prune(now: float) -> None:
    expired = [k for k, exp in _mem_revoked.items() if exp <= now]
    for k in expired:
        _mem_revoked.pop(k, None)


def _mem_revoke(jti: str, ttl_seconds: int) -> None:
    now = time.monotonic()
    with _mem_lock:
        _mem_prune(now)
        _mem_revoked[jti] = now + max(1, ttl_seconds)


def _mem_claim_revocation(jti: str, ttl_seconds: int) -> bool:
    """Atomically mark ``jti`` as revoked. Returns False if it was already revoked."""
    now = time.monotonic()
    with _mem_lock:
        _mem_prune(now)
        exp = _mem_revoked.get(jti)
        if exp is not None and exp > now:
            return False
        _mem_revoked[jti] = now + max(1, ttl_seconds)
        return True


def _mem_is_revoked(jti: str) -> bool:
    now = time.monotonic()
    with _mem_lock:
        exp = _mem_revoked.get(jti)
        if exp is None:
            return False
        if exp <= now:
            _mem_revoked.pop(jti, None)
            return False
        return True


def _try_redis() -> Redis | None:
    global _redis_disabled_until
    if time.monotonic() < _redis_disabled_until:
        return None
    try:
        return get_redis()
    except (RedisError, ValueError, OSError) as exc:
        _mark_redis_unavailable(exc)
        return None


def _mark_redis_unavailable(exc: Exception) -> None:
    global _redis_disabled_until
    _redis_disabled_until = time.monotonic() + 60.0
    log.warning("redis.unavailable_fallback_memory", error=str(exc))


def revoke_token(jti: str, ttl_seconds: int) -> None:
    client = _try_redis()
    if client is not None:
        try:
            client.setex(f"revoked:{jti}", max(1, ttl_seconds), "1")
            return
        except (RedisError, ValueError, OSError) as exc:
            _mark_redis_unavailable(exc)
    _mem_revoke(jti, ttl_seconds)


def claim_token_revocation(jti: str, ttl_seconds: int) -> bool:
    """Atomically revoke a single-use token (e.g. refresh rotation).

    Returns ``True`` if this caller won the atomic claim, or ``False`` if the
    token had already been revoked (indicating replay/reuse).
    """
    ttl = max(1, ttl_seconds)
    if _mem_is_revoked(jti):
        return False
    client = _try_redis()
    if client is not None:
        try:
            claimed = client.set(f"revoked:{jti}", "1", ex=ttl, nx=True)
            return bool(claimed)
        except (RedisError, ValueError, OSError) as exc:
            _mark_redis_unavailable(exc)
    return _mem_claim_revocation(jti, ttl)


def is_revoked(jti: str) -> bool:
    if _mem_is_revoked(jti):
        return True
    client = _try_redis()
    if client is not None:
        try:
            return bool(client.exists(f"revoked:{jti}"))
        except (RedisError, ValueError, OSError) as exc:
            _mark_redis_unavailable(exc)
    return False
