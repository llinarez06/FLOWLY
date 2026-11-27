"""JWT + password hashing utilities.

Access tokens are short-lived (15 min), refresh tokens are long-lived
(7 days) and revocable via Redis blocklist. Passwords use bcrypt.
"""

from __future__ import annotations

import secrets
from datetime import UTC, datetime, timedelta
from typing import Any, Literal
from uuid import UUID

from jose import JWTError, jwt
from passlib.context import CryptContext

from app.core.config import settings

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

TokenType = Literal["access", "refresh"]


def hash_password(plain: str) -> str:
    return pwd_context.hash(plain)


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)


def make_token(
    subject: UUID,
    tenant_id: UUID,
    token_type: TokenType,
    extra: dict[str, Any] | None = None,
) -> tuple[str, str, datetime]:
    """Return (jwt, jti, expires_at). jti lets us revoke via Redis."""
    now = datetime.now(UTC)
    expires = now + (
        timedelta(minutes=settings.ACCESS_TOKEN_MINUTES)
        if token_type == "access"  # noqa: S105
        else timedelta(days=settings.REFRESH_TOKEN_DAYS)
    )
    jti = secrets.token_urlsafe(16)
    payload: dict[str, Any] = {
        "sub": str(subject),
        "tid": str(tenant_id),
        "type": token_type,
        "jti": jti,
        "iat": int(now.timestamp()),
        "exp": int(expires.timestamp()),
    }
    if extra:
        payload.update(extra)
    encoded = jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
    return encoded, jti, expires


def decode_token(token: str) -> dict[str, Any]:
    try:
        decoded: dict[str, Any] = jwt.decode(
            token, settings.SECRET_KEY, algorithms=[settings.JWT_ALGORITHM]
        )
        return decoded
    except JWTError as exc:  # pragma: no cover - re-raised as HTTPException upstream
        raise ValueError(f"Invalid token: {exc}") from exc


def validate_password_strength(password: str) -> list[str]:
    """Return a list of failed rules; empty list = OK."""
    problems: list[str] = []
    if len(password) < settings.PASSWORD_MIN_LENGTH:
        problems.append(f"debe tener al menos {settings.PASSWORD_MIN_LENGTH} caracteres")
    if not any(c.islower() for c in password):
        problems.append("debe incluir minusculas")
    if not any(c.isupper() for c in password):
        problems.append("debe incluir mayusculas")
    if not any(c.isdigit() for c in password):
        problems.append("debe incluir digitos")
    if not any(not c.isalnum() for c in password):
        problems.append("debe incluir un caracter especial")
    return problems
