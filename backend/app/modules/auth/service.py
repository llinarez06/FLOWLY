"""Authentication service: login, refresh, logout, change password.

Implements OWASP defenses:
- rate-limited / attempt-locked login (LOGIN_MAX_ATTEMPTS + lockout)
- generic 401 on failure (no user enumeration)
- bcrypt for passwords, JWT for tokens
- refresh token revocation via Redis blocklist
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import set_current_tenant
from app.core.redis import is_revoked, revoke_token
from app.core.security import (
    decode_token,
    hash_password,
    make_token,
    validate_password_strength,
    verify_password,
)
from app.modules.tenants.service import get_by_slug as get_tenant_by_slug
from app.modules.users.models import User
from app.modules.users.service import get_by_email, get_with_roles


class AuthError(HTTPException):
    def __init__(self, detail: str = "Credenciales invalidas") -> None:
        super().__init__(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=detail,
            headers={"WWW-Authenticate": "Bearer"},
        )


def _is_locked(user: User) -> bool:
    return user.locked_until is not None and user.locked_until > datetime.now(UTC)


def _bump_failed(db: Session, user: User) -> None:
    user.failed_login_attempts += 1
    if user.failed_login_attempts >= settings.LOGIN_MAX_ATTEMPTS:
        user.locked_until = datetime.now(UTC) + timedelta(minutes=settings.LOGIN_LOCKOUT_MINUTES)
        user.failed_login_attempts = 0
    db.commit()


def _reset_failed(db: Session, user: User) -> None:
    user.failed_login_attempts = 0
    user.locked_until = None
    user.last_login_at = datetime.now(UTC)
    db.commit()


def login(
    db: Session, *, tenant_slug: str, email: str, password: str
) -> tuple[str, str, int, bool]:
    tenant = get_tenant_by_slug(db, tenant_slug)
    if tenant is None or not tenant.active:
        raise AuthError()

    # Bind tenant to enable RLS for the user query
    set_current_tenant(db, tenant.id)

    user = get_by_email(db, tenant.id, email)
    if user is None or not user.active:
        raise AuthError()
    if _is_locked(user):
        raise AuthError("Cuenta temporalmente bloqueada")

    if not verify_password(password, user.password_hash):
        _bump_failed(db, user)
        raise AuthError()

    _reset_failed(db, user)

    access, _, _ = make_token(user.id, tenant.id, "access")
    refresh, _, _ = make_token(user.id, tenant.id, "refresh")
    return access, refresh, settings.ACCESS_TOKEN_MINUTES * 60, user.must_change_password


def refresh(db: Session, *, refresh_token: str) -> tuple[str, str, int]:
    try:
        payload = decode_token(refresh_token)
    except ValueError as exc:
        raise AuthError(str(exc)) from exc

    if payload.get("type") != "refresh":
        raise AuthError("No es un refresh token")
    if is_revoked(payload["jti"]):
        raise AuthError("Refresh token revocado")

    user_id = UUID(payload["sub"])
    tenant_id = UUID(payload["tid"])
    set_current_tenant(db, tenant_id)

    user = get_with_roles(db, user_id)
    if user is None or not user.active:
        raise AuthError()

    # Rotate: revoke the old refresh and issue new pair
    ttl = int(payload["exp"] - datetime.now(UTC).timestamp())
    if ttl > 0:
        revoke_token(payload["jti"], ttl)

    access, _, _ = make_token(user.id, tenant_id, "access")
    new_refresh, _, _ = make_token(user.id, tenant_id, "refresh")
    return access, new_refresh, settings.ACCESS_TOKEN_MINUTES * 60


def logout(*, refresh_token: str) -> None:
    try:
        payload = decode_token(refresh_token)
    except ValueError:
        return  # silent — nothing to revoke
    ttl = int(payload["exp"] - datetime.now(UTC).timestamp())
    if ttl > 0:
        revoke_token(payload["jti"], ttl)


def change_password(
    db: Session, *, user_id: UUID, current_password: str, new_password: str
) -> None:
    user = get_with_roles(db, user_id)
    if user is None:
        raise AuthError()
    if not verify_password(current_password, user.password_hash):
        raise AuthError("Password actual invalido")
    problems = validate_password_strength(new_password)
    if problems:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"errors": problems},
        )
    user.password_hash = hash_password(new_password)
    user.must_change_password = False
    db.commit()
