"""Users service: create, list, update, deactivate, reset password.

Business rules (password strength, email uniqueness, role scoping) live here;
the API layer only validates input and maps the response.

This is the module's public interface: other modules use these functions and
never touch ``users.repository`` directly.
"""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.security import hash_password, validate_password_strength
from app.modules.rbac.service import assign_role, get_role
from app.modules.users import repository as repo
from app.modules.users.models import User


def _ensure_email_free(db: Session, tenant_id: UUID, email: str) -> None:
    if repo.get_by_email(db, tenant_id, email) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Ya existe un usuario con el correo {email}",
        )


def _validate_password(password: str) -> None:
    problems = validate_password_strength(password)
    if problems:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"errors": problems},
        )


def _assign_roles(db: Session, tenant_id: UUID, user_id: UUID, role_ids: list[UUID]) -> None:
    for role_id in role_ids:
        role = get_role(db, role_id)
        if role is None or role.tenant_id != tenant_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Rol {role_id} no pertenece al tenant",
            )
        assign_role(db, user_id, role_id)


def get_by_email(db: Session, tenant_id: UUID, email: str) -> User | None:
    """Public accessor: authentication and tenant provisioning."""
    return repo.get_by_email(db, tenant_id, email)


def get_with_roles(db: Session, user_id: UUID) -> User | None:
    """Public accessor: token validation / auth bootstrap."""
    return repo.get_user_with_roles(db, user_id)


def create_user(
    db: Session,
    *,
    tenant_id: UUID,
    email: str,
    full_name: str,
    password: str,
    role_ids: list[UUID] | None = None,
    commit: bool = True,
) -> User:
    _ensure_email_free(db, tenant_id, email)
    _validate_password(password)
    user = repo.create(
        db,
        tenant_id=tenant_id,
        email=email,
        password_hash=hash_password(password),
        full_name=full_name,
        must_change_password=True,
    )
    _assign_roles(db, tenant_id, user.id, role_ids or [])
    if not commit:
        db.flush()
        return user
    db.commit()
    return repo.get_user_with_roles(db, user.id) or user


def list_users(db: Session, tenant_id: UUID) -> Sequence[User]:
    return repo.list_users(db, tenant_id)


def get_user(db: Session, tenant_id: UUID, user_id: UUID) -> User | None:
    return repo.get_by_id(db, tenant_id, user_id)


def update_user(
    db: Session,
    user: User,
    *,
    full_name: str | None,
    active: bool | None,
    role_ids: list[UUID] | None,
    password: str | None,
) -> User:
    if full_name is not None:
        user.full_name = full_name
    if active is not None:
        user.active = active
    if password is not None:
        _validate_password(password)
        user.password_hash = hash_password(password)
        user.must_change_password = True
    if role_ids is not None:
        repo.delete_user_roles(db, user.id)
        _assign_roles(db, user.tenant_id, user.id, role_ids)
    db.commit()
    return repo.get_user_with_roles(db, user.id) or user


def deactivate_user(db: Session, user: User) -> User:
    user.active = False
    db.commit()
    return user


def reset_password(db: Session, user: User, new_password: str) -> User:
    _validate_password(new_password)
    user.password_hash = hash_password(new_password)
    user.must_change_password = True
    user.failed_login_attempts = 0
    user.locked_until = None
    db.commit()
    return user


__all__ = [
    "User",
    "create_user",
    "deactivate_user",
    "get_by_email",
    "get_user",
    "get_with_roles",
    "list_users",
    "reset_password",
    "update_user",
]
