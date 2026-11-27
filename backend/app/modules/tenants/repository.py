from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.tenants.models import Tenant


def get_by_slug(db: Session, slug: str) -> Tenant | None:
    return db.execute(select(Tenant).where(Tenant.slug == slug)).scalar_one_or_none()


def get_by_id(db: Session, tenant_id: UUID) -> Tenant | None:
    return db.get(Tenant, tenant_id)


def list_tenants(db: Session) -> Sequence[Tenant]:
    return db.execute(select(Tenant).order_by(Tenant.name)).scalars().all()


def create(db: Session, *, slug: str, name: str) -> Tenant:
    tenant = Tenant(slug=slug, name=name)
    db.add(tenant)
    db.flush()
    return tenant
