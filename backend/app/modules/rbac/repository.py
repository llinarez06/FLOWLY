from __future__ import annotations

from collections.abc import Sequence
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.rbac.models import Role, UserRole


def list_roles(db: Session, tenant_id: UUID) -> Sequence[Role]:
    stmt = select(Role).where(Role.tenant_id == tenant_id).order_by(Role.name)
    return db.execute(stmt).scalars().all()


def get_role(db: Session, role_id: UUID) -> Role | None:
    return db.get(Role, role_id)


def get_role_by_name(db: Session, tenant_id: UUID, name: str) -> Role | None:
    stmt = select(Role).where(Role.tenant_id == tenant_id, Role.name == name)
    return db.execute(stmt).scalar_one_or_none()


def create_role(
    db: Session,
    *,
    tenant_id: UUID,
    name: str,
    description: str | None,
    permissions: dict[str, Any],
    is_system: bool = False,
) -> Role:
    role = Role(
        tenant_id=tenant_id,
        name=name,
        description=description,
        permissions=permissions,
        is_system=is_system,
    )
    db.add(role)
    db.flush()
    return role


def assign_role_to_user(db: Session, user_id: UUID, role_id: UUID) -> None:
    exists = db.execute(
        select(UserRole).where(UserRole.user_id == user_id, UserRole.role_id == role_id)
    ).scalar_one_or_none()
    if exists is None:
        db.add(UserRole(user_id=user_id, role_id=role_id))
        db.flush()
