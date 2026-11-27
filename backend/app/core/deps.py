"""Reusable FastAPI dependencies: DB session, current user, permission check."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from uuid import UUID

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.core.database import SessionLocal, set_current_tenant
from app.core.redis import is_revoked
from app.core.security import decode_token
from app.modules.rbac.service import has_permission
from app.modules.users.models import User
from app.modules.users.service import get_with_roles

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")

# Endpoints permitidos aunque el usuario deba cambiar su contraseña.
_PASSWORD_CHANGE_WHITELIST = {
    "/api/v1/auth/me",
    "/api/v1/auth/change-password",
    "/api/v1/auth/logout",
    "/api/v1/auth/refresh",
}


@dataclass(slots=True)
class CurrentUser:
    id: UUID
    tenant_id: UUID
    email: str
    full_name: str
    role_ids: list[UUID]
    is_super_admin: bool


def get_db() -> Iterator[Session]:
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


def get_current_user(
    request: Request,
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> CurrentUser:
    """Decode JWT, check revocation, load user with roles, bind tenant for RLS."""
    try:
        payload = decode_token(token)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    if payload.get("type") != "access":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="No es un access token"
        )
    if is_revoked(payload["jti"]):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token revocado")

    user_id = UUID(payload["sub"])
    tenant_id = UUID(payload["tid"])

    # Bind tenant BEFORE any query so RLS applies
    set_current_tenant(db, tenant_id)

    user: User | None = get_with_roles(db, user_id)
    if user is None or not user.active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Usuario inactivo")

    # OWASP A07: forzar el cambio de contraseña antes de operar.
    if user.must_change_password and request.url.path not in _PASSWORD_CHANGE_WHITELIST:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="password_change_required",
        )

    return CurrentUser(
        id=user.id,
        tenant_id=user.tenant_id,
        email=user.email,
        full_name=user.full_name,
        role_ids=[r.id for r in user.roles],
        is_super_admin=any(r.is_system and r.name == "super_admin" for r in user.roles),
    )


def require_super_admin(current: CurrentUser = Depends(get_current_user)) -> CurrentUser:
    """Dependency for platform-level operations (tenant provisioning)."""
    if not current.is_super_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Requiere rol super_admin",
        )
    return current


def require_permission(module: str, action: str) -> Callable[..., CurrentUser]:
    """Dependency factory: enforce a permission on the current user."""

    def _dep(
        current: CurrentUser = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> CurrentUser:
        if current.is_super_admin:
            return current
        if not has_permission(db, current.role_ids, module, action):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Falta permiso: {module}.{action}",
            )
        return current

    return _dep
