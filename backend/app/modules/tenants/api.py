"""Tenants endpoints (platform-level: only super_admins of the platform tenant)."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.deps import CurrentUser, get_db, require_platform_admin
from app.modules.tenants import service
from app.modules.tenants.models import Tenant
from app.modules.tenants.schemas import TenantCreate, TenantRead, TenantUpdate

router = APIRouter(prefix="/tenants", tags=["tenants"])


@router.get("", response_model=list[TenantRead])
def list_tenants(
    _: CurrentUser = Depends(require_platform_admin),
    db: Session = Depends(get_db),
) -> list[Tenant]:
    return list(service.list_tenants(db))


@router.post("", response_model=TenantRead, status_code=status.HTTP_201_CREATED)
def create_tenant(
    payload: TenantCreate,
    _: CurrentUser = Depends(require_platform_admin),
    db: Session = Depends(get_db),
) -> object:
    return service.create_tenant(
        db,
        slug=payload.slug,
        name=payload.name,
        admin_email=payload.admin_email,
        admin_full_name=payload.admin_full_name,
        admin_password=payload.admin_password,
    )


@router.patch("/{tenant_id}", response_model=TenantRead)
def update_tenant(
    tenant_id: UUID,
    payload: TenantUpdate,
    _: CurrentUser = Depends(require_platform_admin),
    db: Session = Depends(get_db),
) -> object:
    tenant = service.get_tenant(db, tenant_id)
    if tenant is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tenant no encontrado")
    return service.update_tenant(db, tenant, name=payload.name, active=payload.active)
