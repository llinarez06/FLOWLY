"""Tenants service: provisioning (create tenant + super_admin role + admin)."""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import set_current_tenant
from app.core.security import validate_password_strength
from app.modules.rbac.service import ensure_super_admin_role
from app.modules.tenants import repository as repo
from app.modules.tenants.models import Tenant
from app.modules.users.service import create_user, get_by_email


def list_tenants(db: Session) -> Sequence[Tenant]:
    return repo.list_tenants(db)


def get_tenant(db: Session, tenant_id: UUID) -> Tenant | None:
    return repo.get_by_id(db, tenant_id)


def get_by_slug(db: Session, slug: str) -> Tenant | None:
    """Public accessor used by the auth module during login."""
    return repo.get_by_slug(db, slug)


def create_tenant(
    db: Session,
    *,
    slug: str,
    name: str,
    admin_email: str | None,
    admin_full_name: str | None,
    admin_password: str | None,
) -> Tenant:
    if repo.get_by_slug(db, slug) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Ya existe un tenant con slug {slug}",
        )

    tenant = repo.create(db, slug=slug, name=name)

    # Super-admin role + admin user: el tenant debe quedar operativo de una vez.
    set_current_tenant(db, tenant.id)
    role = ensure_super_admin_role(db, tenant.id)

    if admin_email:
        if admin_password is None or admin_full_name is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Para crear el admin inicial se requieren email, nombre y password",
            )
        problems = validate_password_strength(admin_password)
        if problems:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"errors": problems},
            )
        if get_by_email(db, tenant.id, admin_email) is None:
            create_user(
                db,
                tenant_id=tenant.id,
                email=admin_email,
                password=admin_password,
                full_name=admin_full_name,
                role_ids=[role.id],
                commit=False,
            )

    db.commit()
    return tenant


def update_tenant(db: Session, tenant: Tenant, *, name: str | None, active: bool | None) -> Tenant:
    if name is not None:
        tenant.name = name
    if active is not None:
        tenant.active = active
    db.commit()
    return tenant


__all__ = ["create_tenant", "get_by_slug", "get_tenant", "list_tenants", "update_tenant"]
