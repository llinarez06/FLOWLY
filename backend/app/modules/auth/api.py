"""Auth endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.deps import CurrentUser, get_current_user, get_db
from app.core.rate_limit import limiter
from app.modules.auth import service
from app.modules.auth.schemas import (
    ChangePasswordRequest,
    LoginRequest,
    RefreshRequest,
    TokenPair,
)
from app.modules.rbac.service import effective_permissions

router = APIRouter(prefix="/auth", tags=["auth"])


def _bearer(request: Request) -> str | None:
    header = request.headers.get("authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        return None
    return token.strip()


@router.post("/login", response_model=TokenPair)
@limiter.limit(settings.LOGIN_RATE_LIMIT)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)) -> TokenPair:
    access, refresh, expires, must_change = service.login(
        db, tenant_slug=payload.tenant_slug, email=payload.email, password=payload.password
    )
    return TokenPair(
        access_token=access,
        refresh_token=refresh,
        expires_in=expires,
        must_change_password=must_change,
    )


@router.post("/refresh", response_model=TokenPair)
@limiter.limit(settings.REFRESH_RATE_LIMIT)
def refresh(payload: RefreshRequest, request: Request, db: Session = Depends(get_db)) -> TokenPair:
    access, new_refresh, expires, must_change = service.refresh(
        db, refresh_token=payload.refresh_token
    )
    return TokenPair(
        access_token=access,
        refresh_token=new_refresh,
        expires_in=expires,
        must_change_password=must_change,
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
@limiter.limit(settings.REFRESH_RATE_LIMIT)
def logout(payload: RefreshRequest, request: Request) -> None:
    # Revoca el refresh token y también el access token en uso (si se envía).
    service.logout(refresh_token=payload.refresh_token, access_token=_bearer(request))


@router.post("/change-password", response_model=TokenPair)
@limiter.limit(settings.PASSWORD_CHANGE_RATE_LIMIT)
def change_password(
    payload: ChangePasswordRequest,
    request: Request,
    current: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TokenPair:
    access, refresh_tok, expires = service.change_password(
        db,
        user_id=current.id,
        current_password=payload.current_password,
        new_password=payload.new_password,
        current_access_token=_bearer(request),
    )
    # Devuelve una sesión nueva: las anteriores quedan invalidadas.
    return TokenPair(
        access_token=access,
        refresh_token=refresh_tok,
        expires_in=expires,
        must_change_password=False,
    )


@router.get("/me")
def me(
    current: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    from app.modules.tenants.service import get_tenant

    perms = effective_permissions(db, current.role_ids, is_super_admin=current.is_super_admin)
    tenant = get_tenant(db, current.tenant_id)
    is_platform_admin = bool(
        current.is_super_admin
        and tenant is not None
        and tenant.slug == settings.platform_tenant_slug
    )
    return {
        "id": str(current.id),
        "tenant_id": str(current.tenant_id),
        "tenant_slug": tenant.slug if tenant else "",
        "tenant_name": tenant.name if tenant else "",
        "email": current.email,
        "full_name": current.full_name,
        "role_ids": [str(r) for r in current.role_ids],
        "is_super_admin": current.is_super_admin,
        "is_platform_admin": is_platform_admin,
        "sucursal_id": str(current.sucursal_id) if current.sucursal_id else None,
        "sucursal_codigo": current.sucursal_codigo,
        "sucursal_nombre": current.sucursal_nombre,
        "sucursal_tipo": current.sucursal_tipo,
        "sucursal_empresa_id": (
            str(current.sucursal_empresa_id) if current.sucursal_empresa_id else None
        ),
        "sucursal_empresa_nombre": current.sucursal_empresa_nombre,
        "permissions": {module: sorted(actions) for module, actions in sorted(perms.items())},
    }
