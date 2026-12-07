"""Tenants service: provisioning (create tenant + super_admin role + admin)."""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import session_scope, set_current_tenant
from app.core.logging import log
from app.core.security import hash_password, password_policy_message, validate_password_strength
from app.modules.rbac.service import assign_role, ensure_super_admin_role
from app.modules.tenants import repository as repo
from app.modules.tenants.models import Tenant
from app.modules.users import repository as users_repo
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
        problems = validate_password_strength(
            admin_password, email=admin_email, full_name=admin_full_name
        )
        if problems:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=password_policy_message(problems),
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


def ensure_platform_admin() -> None:
    """Crea de forma idempotente el tenant de plataforma y su super_admin inicial.

    Se ejecuta al arrancar la API cuando el tenant/usuario inicial aún no existe
    (p. ej. primer despliegue en Seenode) sin inyectar datos demo de negocio.
    La contraseña temporal configurada en SEED_ADMIN_PASSWORD se acepta aunque
    use palabras simples porque el usuario deberá cambiarla al primer ingreso.
    """
    slug = settings.platform_tenant_slug.lower()
    email = settings.SEED_ADMIN_EMAIL.strip().lower()
    password = settings.SEED_ADMIN_PASSWORD
    if not slug or not email or not password:
        return
    try:
        with session_scope() as db:
            tenant = repo.get_by_slug(db, slug)
            if tenant is None:
                tenant = repo.create(db, slug=slug, name=settings.SEED_TENANT_NAME)
                log.info("bootstrap.platform_tenant_created", slug=slug)
            set_current_tenant(db, tenant.id)
            role = ensure_super_admin_role(db, tenant.id)
            if get_by_email(db, tenant.id, email) is None:
                user = users_repo.create(
                    db,
                    tenant_id=tenant.id,
                    email=email,
                    password_hash=hash_password(password),
                    full_name="Super Administrador",
                    must_change_password=True,
                )
                assign_role(db, user.id, role.id)
                log.info("bootstrap.platform_admin_created", tenant=slug, email=email)
    except Exception as exc:
        log.warning("bootstrap.platform_admin_skipped", error=str(exc))


def update_tenant(db: Session, tenant: Tenant, *, name: str | None, active: bool | None) -> Tenant:
    if active is False and tenant.slug == settings.platform_tenant_slug:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No se puede desactivar el tenant principal de la plataforma",
        )
    if name is not None:
        tenant.name = name
    if active is not None:
        tenant.active = active
    db.commit()
    return tenant


__all__ = ["create_tenant", "get_by_slug", "get_tenant", "list_tenants", "update_tenant"]
