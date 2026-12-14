"""Authentication service: login, refresh, logout, change password.

Implements OWASP defenses:
- rate-limited / attempt-locked login (LOGIN_MAX_ATTEMPTS + lockout)
- generic 401 on failure and constant-time path (no user enumeration)
- bcrypt for passwords (rejecting >72 bytes), JWT for tokens
- refresh token rotation + revocation via Redis blocklist
- refresh token reuse detection: a revoked refresh token presented again
  revokes every session of the user (token_version bump)
- token_version bump on password change: other sessions are logged out
- security events written to the tamper-evident audit trail
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, noload

from app.core.config import settings
from app.core.database import set_current_tenant
from app.core.logging import log
from app.core.redis import claim_token_revocation, revoke_token
from app.core.security import (
    decode_token,
    dummy_verify,
    hash_password,
    make_token,
    password_policy_message,
    validate_password_strength,
    verify_password,
)
from app.modules.audit import service as audit
from app.modules.tenants.service import get_by_slug as get_tenant_by_slug
from app.modules.tenants.service import get_tenant
from app.modules.users.models import User
from app.modules.users.service import get_by_email, get_with_roles

GENERIC_LOGIN_ERROR = "Credenciales inválidas"


class AuthError(HTTPException):
    def __init__(self, detail: str = GENERIC_LOGIN_ERROR) -> None:
        super().__init__(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=detail,
            headers={"WWW-Authenticate": "Bearer"},
        )


def _is_locked(user: User) -> bool:
    return user.locked_until is not None and user.locked_until > datetime.now(UTC)


def _audit(db: Session, user: User, accion: str, descripcion: str, **detalles: object) -> None:
    audit.record(
        db,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        actor_nombre=user.full_name,
        accion=accion,
        entidad_tipo="usuario",
        entidad_id=user.id,
        descripcion=descripcion,
        detalles=dict(detalles),
    )


def _bump_failed(db: Session, user: User, *, origen: str) -> bool:
    """Count a failed attempt atomically (FOR UPDATE). Returns True when locked now."""
    locked_user = db.execute(
        select(User)
        .options(noload(User.sucursal))
        .where(User.id == user.id, User.tenant_id == user.tenant_id)
        .with_for_update(of=User)
    ).scalar_one()
    locked_user.failed_login_attempts += 1
    locked_now = False
    if locked_user.failed_login_attempts >= settings.LOGIN_MAX_ATTEMPTS:
        locked_user.locked_until = datetime.now(UTC) + timedelta(
            minutes=settings.LOGIN_LOCKOUT_MINUTES
        )
        locked_user.failed_login_attempts = 0
        locked_now = True
        _audit(
            db,
            locked_user,
            "auth.cuenta_bloqueada",
            f"Cuenta bloqueada {settings.LOGIN_LOCKOUT_MINUTES} min por intentos fallidos",
            origen=origen,
        )
    else:
        _audit(
            db,
            locked_user,
            "auth.login_fallido" if origen == "login" else "auth.password_actual_invalido",
            "Intento de autenticación fallido",
            origen=origen,
            intentos=locked_user.failed_login_attempts,
        )
    db.commit()
    return locked_now


def _reset_failed(db: Session, user: User) -> None:
    user.failed_login_attempts = 0
    user.locked_until = None
    user.last_login_at = datetime.now(UTC)
    _audit(db, user, "auth.login_exitoso", "Inicio de sesión exitoso")
    db.commit()


def _issue_pair(user: User) -> tuple[str, str]:
    access, _, _ = make_token(user.id, user.tenant_id, "access", version=user.token_version)
    refresh, _, _ = make_token(user.id, user.tenant_id, "refresh", version=user.token_version)
    return access, refresh


def _lock_message(user: User) -> str:
    minutes = 1
    if user.locked_until is not None:
        remaining = (user.locked_until - datetime.now(UTC)).total_seconds()
        minutes = max(1, int(remaining // 60) + 1)
    return (
        "Cuenta bloqueada temporalmente por intentos fallidos. "
        f"Intente de nuevo en {minutes} min o solicite el desbloqueo a un administrador."
    )


def login(
    db: Session, *, tenant_slug: str, email: str, password: str
) -> tuple[str, str, int, bool]:
    tenant = get_tenant_by_slug(db, tenant_slug)
    if tenant is None or not tenant.active:
        dummy_verify()
        raise AuthError()

    # Bind tenant to enable RLS for the user query
    set_current_tenant(db, tenant.id)

    user = get_by_email(db, tenant.id, email)
    if user is None or not user.active:
        dummy_verify()  # mismo costo que una verificación real
        raise AuthError()

    password_ok = verify_password(password, user.password_hash)
    if _is_locked(user):
        # Solo quien conoce la clave correcta sabe que la cuenta está bloqueada.
        raise AuthError(_lock_message(user) if password_ok else GENERIC_LOGIN_ERROR)

    if not password_ok:
        _bump_failed(db, user, origen="login")
        raise AuthError()

    _reset_failed(db, user)
    access, refresh = _issue_pair(user)
    return access, refresh, settings.ACCESS_TOKEN_MINUTES * 60, user.must_change_password


def _ttl(payload: dict[str, object]) -> int:
    exp = payload.get("exp")
    if not isinstance(exp, int | float):
        return 0
    return max(0, int(exp - datetime.now(UTC).timestamp()))


def refresh(db: Session, *, refresh_token: str) -> tuple[str, str, int, bool]:
    try:
        payload = decode_token(refresh_token)
    except ValueError as exc:
        raise AuthError("Sesión inválida") from exc

    if payload.get("type") != "refresh":
        raise AuthError("No es un refresh token")

    try:
        user_id = UUID(payload["sub"])
        tenant_id = UUID(payload["tid"])
    except ValueError as exc:
        raise AuthError("Sesión inválida") from exc
    # SEC-02: verificar que el tenant siga activo antes de rotar tokens.
    tenant = get_tenant(db, tenant_id)
    if tenant is None or not tenant.active:
        raise AuthError("Organización inactiva")

    set_current_tenant(db, tenant_id)

    user = get_with_roles(db, user_id)
    if user is None or not user.active or user.tenant_id != tenant_id:
        raise AuthError("Sesión inválida")

    if payload.get("ver") != user.token_version:
        raise AuthError("Sesión expirada. Inicie sesión nuevamente.")

    # SEC-05: consumo atómico (SET ... NX EX) para evitar race condition TOCTOU
    # en rotaciones concurrentes del mismo refresh token.
    ttl = _ttl(payload)
    if ttl > 0 and not claim_token_revocation(payload["jti"], ttl):
        locked_user = db.execute(
            select(User)
            .options(noload(User.sucursal))
            .where(User.id == user.id, User.tenant_id == tenant_id)
            .with_for_update(of=User)
        ).scalar_one_or_none()
        if locked_user is not None and payload.get("ver") == locked_user.token_version:
            locked_user.token_version += 1
            _audit(
                db,
                locked_user,
                "auth.reuso_refresh_detectado",
                "Reuso de refresh token detectado: se cerraron todas las sesiones",
            )
            db.commit()
            log.warning("auth.refresh_reuse_detected", user_id=str(locked_user.id))
        raise AuthError("Sesión revocada. Inicie sesión nuevamente.")

    access, new_refresh = _issue_pair(user)
    return access, new_refresh, settings.ACCESS_TOKEN_MINUTES * 60, user.must_change_password


def _revoke_quietly(token: str | None, expected_type: str) -> None:
    if not token:
        return
    try:
        payload = decode_token(token)
    except ValueError:
        return
    if payload.get("type") != expected_type:
        return
    ttl = _ttl(payload)
    if ttl > 0:
        revoke_token(payload["jti"], ttl)


def logout(*, refresh_token: str, access_token: str | None = None) -> None:
    """Revoke the refresh token and, when provided, the current access token."""
    _revoke_quietly(refresh_token, "refresh")
    _revoke_quietly(access_token, "access")


def change_password(
    db: Session,
    *,
    user_id: UUID,
    current_password: str,
    new_password: str,
    current_access_token: str | None = None,
) -> tuple[str, str, int]:
    user = get_with_roles(db, user_id)
    if user is None:
        raise AuthError()
    if _is_locked(user):
        raise AuthError(_lock_message(user))
    if not verify_password(current_password, user.password_hash):
        locked_now = _bump_failed(db, user, origen="cambio_password")
        raise AuthError(_lock_message(user) if locked_now else "La contraseña actual es inválida")
    if verify_password(new_password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La contraseña nueva debe ser distinta de la actual",
        )
    problems = validate_password_strength(new_password, email=user.email, full_name=user.full_name)
    if problems:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=password_policy_message(problems),
        )
    user.password_hash = hash_password(new_password)
    user.must_change_password = False
    user.failed_login_attempts = 0
    user.password_changed_at = datetime.now(UTC)
    # Cierra las demás sesiones abiertas con la clave anterior.
    user.token_version += 1
    _audit(
        db,
        user,
        "auth.password_cambiado",
        "El usuario cambió su contraseña; se cerraron las demás sesiones",
    )
    db.commit()
    _revoke_quietly(current_access_token, "access")
    access, refresh_tok = _issue_pair(user)
    return access, refresh_tok, settings.ACCESS_TOKEN_MINUTES * 60
