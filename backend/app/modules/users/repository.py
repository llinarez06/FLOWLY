from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.orm import Session, joinedload

from app.modules.users.models import User


def get_by_email(db: Session, tenant_id: UUID, email: str) -> User | None:
    stmt = (
        select(User)
        .where(User.tenant_id == tenant_id, User.email == email.lower())
        .options(joinedload(User.roles))
    )
    return db.execute(stmt).unique().scalar_one_or_none()


def get_user_with_roles(db: Session, user_id: UUID) -> User | None:
    stmt = select(User).where(User.id == user_id).options(joinedload(User.roles))
    return db.execute(stmt).unique().scalar_one_or_none()


def get_by_id(db: Session, tenant_id: UUID, user_id: UUID) -> User | None:
    stmt = (
        select(User)
        .where(User.id == user_id, User.tenant_id == tenant_id)
        .options(joinedload(User.roles))
    )
    return db.execute(stmt).unique().scalar_one_or_none()


def list_users(db: Session, tenant_id: UUID) -> Sequence[User]:
    stmt = (
        select(User)
        .where(User.tenant_id == tenant_id)
        .order_by(User.full_name)
        .options(joinedload(User.roles))
    )
    return db.execute(stmt).unique().scalars().all()


def create(
    db: Session,
    *,
    tenant_id: UUID,
    email: str,
    password_hash: str,
    full_name: str,
    must_change_password: bool = True,
    sucursal_id: UUID | None = None,
) -> User:
    user = User(
        tenant_id=tenant_id,
        email=email.lower(),
        password_hash=password_hash,
        full_name=full_name,
        must_change_password=must_change_password,
        sucursal_id=sucursal_id,
    )
    db.add(user)
    db.flush()
    return user


def delete_user_roles(db: Session, user_id: UUID) -> None:
    from app.modules.rbac.models import UserRole

    db.execute(delete(UserRole).where(UserRole.user_id == user_id))
