"""Redis client and blocklist helpers for token revocation."""

from __future__ import annotations

from redis import Redis

from app.core.config import settings

_client: Redis | None = None


def get_redis() -> Redis:
    global _client
    if _client is None:
        _client = Redis.from_url(settings.REDIS_URL, decode_responses=True)
    return _client


def revoke_token(jti: str, ttl_seconds: int) -> None:
    get_redis().setex(f"revoked:{jti}", ttl_seconds, "1")


def is_revoked(jti: str) -> bool:
    return bool(get_redis().exists(f"revoked:{jti}"))
