"""Reusable FastAPI dependencies: DB session, current user, permission check."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from uuid import UUID

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.core.config import settings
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
    sucursal_id: UUID | None = None
    sucursal_codigo: str | None = None
    sucursal_nombre: str | None = None
    sucursal_tipo: str | None = None
    sucursal_empresa_id: UUID | None = None
    sucursal_empresa_nombre: str | None = None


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
            detail="Token inválido",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    if payload.get("type") != "access":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="No es un access token"
        )
    if is_revoked(payload["jti"]):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token revocado")

    try:
        user_id = UUID(payload["sub"])
        tenant_id = UUID(payload["tid"])
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Token inválido"
        ) from exc

    # SEC-02: verificar que la organización (tenant) siga activa en cada petición.
    from app.modules.tenants.service import get_tenant

    tenant = get_tenant(db, tenant_id)
    if tenant is None or not tenant.active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Organización inactiva",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Bind tenant BEFORE any query so RLS applies
    set_current_tenant(db, tenant_id)

    user: User | None = get_with_roles(db, user_id)
    if user is None or not user.active or user.tenant_id != tenant_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Usuario inactivo")

    # Tokens emitidos antes de un cambio/reset de clave o desactivación
    # quedan invalidados al subir token_version.
    if payload.get("ver") != user.token_version:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sesión expirada. Inicie sesión nuevamente.",
            headers={"WWW-Authenticate": "Bearer"},
        )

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
        sucursal_id=user.sucursal_id,
        sucursal_codigo=user.sucursal_codigo,
        sucursal_nombre=user.sucursal_nombre,
        sucursal_tipo=user.sucursal_tipo,
        sucursal_empresa_id=user.sucursal_empresa_id,
        sucursal_empresa_nombre=user.sucursal_empresa_nombre,
    )


def require_super_admin(current: CurrentUser = Depends(get_current_user)) -> CurrentUser:
    """Dependency for tenant-level full administration."""
    if not current.is_super_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Requiere rol super_admin",
        )
    return current


def require_platform_admin(
    current: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CurrentUser:
    """Platform-level operations (tenant provisioning).

    Being super_admin of *a* tenant is not enough: only the super_admins of the
    platform tenant (PLATFORM_TENANT_SLUG) can list, create or edit tenants.
    """
    from app.modules.tenants.service import get_tenant

    tenant = get_tenant(db, current.tenant_id)
    if not current.is_super_admin or tenant is None or tenant.slug != settings.platform_tenant_slug:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Requiere administrador de la plataforma",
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


def require_any_permission(*pairs: tuple[str, str]) -> Callable[..., CurrentUser]:
    """Dependency factory: allow access if the user has ANY of the (module, action) pairs."""

    def _dep(
        current: CurrentUser = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> CurrentUser:
        if current.is_super_admin:
            return current
        if any(has_permission(db, current.role_ids, m, a) for m, a in pairs):
            return current
        needed = " o ".join(f"{m}.{a}" for m, a in pairs)
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Falta permiso: {needed}",
        )

    return _dep
