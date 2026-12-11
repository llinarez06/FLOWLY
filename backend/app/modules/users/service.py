"""Users service: create, list, update, deactivate, unlock, reset password, revoke sessions.

Business rules (password strength, email uniqueness, role scoping, anti-escalation,
session invalidation, and audit logging) live here; the API layer only validates
input and maps the response.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Protocol
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import (
    hash_password,
    password_policy_message,
    validate_password_strength,
)
from app.modules.audit import service as audit
from app.modules.rbac.service import (
    assert_can_assign_roles,
    assign_role,
    resolve_tenant_roles,
)
from app.modules.users import repository as repo
from app.modules.users.models import User


class UserActor(Protocol):
    id: UUID
    tenant_id: UUID
    full_name: str
    role_ids: list[UUID]
    is_super_admin: bool


def _ensure_email_free(db: Session, tenant_id: UUID, email: str) -> None:
    if repo.get_by_email(db, tenant_id, email) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Ya existe un usuario con el correo {email}",
        )


def _validate_password(password: str, *, email: str, full_name: str) -> None:
    problems = validate_password_strength(password, email=email, full_name=full_name)
    if problems:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=password_policy_message(problems),
        )


def _ensure_can_manage_target(actor: UserActor | None, target: User) -> None:
    """Un usuario no super_admin no puede modificar a un super_admin."""
    if actor is not None and not actor.is_super_admin and target.is_super_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Solo un super_admin puede modificar o administrar cuentas super_admin",
        )


def _count_active_super_admins(db: Session, tenant_id: UUID, exclude_user_id: UUID) -> int:
    return sum(
        1
        for u in repo.list_users(db, tenant_id)
        if u.id != exclude_user_id and u.active and u.is_super_admin
    )


def _ensure_not_last_super_admin(db: Session, user: User) -> None:
    if user.is_super_admin and _count_active_super_admins(db, user.tenant_id, user.id) == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Debe mantenerse al menos un super_admin activo en el tenant",
        )


def _assign_roles(
    db: Session,
    tenant_id: UUID,
    user_id: UUID,
    role_ids: list[UUID],
    *,
    actor: UserActor | None = None,
) -> list[str]:
    roles = resolve_tenant_roles(db, tenant_id, role_ids)
    if actor is not None:
        assert_can_assign_roles(db, actor, roles)
    for role in roles:
        assign_role(db, user_id, role.id)
    return [r.name for r in roles]


def get_by_email(db: Session, tenant_id: UUID, email: str) -> User | None:
    """Public accessor: authentication and tenant provisioning."""
    return repo.get_by_email(db, tenant_id, email)


def get_with_roles(db: Session, user_id: UUID) -> User | None:
    """Public accessor: token validation / auth bootstrap."""
    return repo.get_user_with_roles(db, user_id)


def _resolve_branch(db: Session, tenant_id: UUID, sucursal_id: UUID | None) -> UUID | None:
    if sucursal_id is None:
        return None
    from app.modules.treasury.models import Branch

    branch = db.execute(
        select(Branch).where(Branch.tenant_id == tenant_id, Branch.id == sucursal_id)
    ).unique().scalar_one_or_none()
    if branch is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="La sucursal o tienda seleccionada no existe en esta organización",
        )
    return branch.id


def create_user(
    db: Session,
    *,
    tenant_id: UUID,
    email: str,
    full_name: str,
    password: str,
    role_ids: list[UUID] | None = None,
    sucursal_id: UUID | None = None,
    actor: UserActor | None = None,
    commit: bool = True,
) -> User:
    clean_email = email.strip().lower()
    clean_name = full_name.strip()
    _ensure_email_free(db, tenant_id, clean_email)
    _validate_password(password, email=clean_email, full_name=clean_name)
    roles = resolve_tenant_roles(db, tenant_id, role_ids or [])
    if actor is not None:
        assert_can_assign_roles(db, actor, roles)
    resolved_branch = _resolve_branch(db, tenant_id, sucursal_id)
    user = repo.create(
        db,
        tenant_id=tenant_id,
        email=clean_email,
        password_hash=hash_password(password),
        full_name=clean_name,
        must_change_password=True,
        sucursal_id=resolved_branch,
    )
    for role in roles:
        assign_role(db, user.id, role.id)
    if actor is not None:
        audit.record_by(
            db,
            actor,
            "usuario.creado",
            "usuario",
            entidad_id=user.id,
            descripcion=f"Creó el usuario {user.full_name} ({user.email})",
            detalles={
                "roles": [r.name for r in roles],
                "sucursal_id": str(resolved_branch) if resolved_branch else None,
            },
        )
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
    sucursal_id: UUID | None = None,
    update_sucursal: bool = False,
    actor: UserActor | None = None,
) -> User:
    _ensure_can_manage_target(actor, user)
    changes: list[str] = []

    if full_name is not None:
        user.full_name = full_name.strip()
        changes.append("nombre")

    if active is not None and active != user.active:
        if not active:
            if actor is not None and user.id == actor.id:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="No puedes desactivar tu propia cuenta",
                )
            _ensure_not_last_super_admin(db, user)
            user.token_version += 1
        user.active = active
        changes.append("estado")

    if password is not None:
        _validate_password(password, email=user.email, full_name=user.full_name)
        user.password_hash = hash_password(password)
        user.must_change_password = True
        user.password_changed_at = datetime.now(UTC)
        user.token_version += 1
        changes.append("password")

    if role_ids is not None:
        new_roles = resolve_tenant_roles(db, user.tenant_id, role_ids)
        if actor is not None:
            assert_can_assign_roles(db, actor, new_roles)
        keeps_super = any(r.is_system and r.name == "super_admin" for r in new_roles)
        if user.is_super_admin and not keeps_super:
            _ensure_not_last_super_admin(db, user)
        repo.delete_user_roles(db, user.id)
        for role in new_roles:
            assign_role(db, user.id, role.id)
        changes.append("roles")

    if update_sucursal:
        resolved_branch = _resolve_branch(db, user.tenant_id, sucursal_id)
        if user.sucursal_id != resolved_branch:
            user.sucursal_id = resolved_branch
            changes.append("sucursal")

    if actor is not None and changes:
        audit.record_by(
            db,
            actor,
            "usuario.actualizado",
            "usuario",
            entidad_id=user.id,
            descripcion=f"Actualizó usuario {user.email} ({', '.join(changes)})",
            detalles={"campos": changes},
        )
    db.commit()
    return repo.get_user_with_roles(db, user.id) or user


def deactivate_user(db: Session, user: User, *, actor: UserActor | None = None) -> User:
    _ensure_can_manage_target(actor, user)
    _ensure_not_last_super_admin(db, user)
    user.active = False
    user.token_version += 1
    if actor is not None:
        audit.record_by(
            db,
            actor,
            "usuario.desactivado",
            "usuario",
            entidad_id=user.id,
            descripcion=f"Desactivó el usuario {user.email} y revocó sus sesiones",
        )
    db.commit()
    return user


def reset_password(
    db: Session, user: User, new_password: str, *, actor: UserActor | None = None
) -> User:
    _ensure_can_manage_target(actor, user)
    _validate_password(new_password, email=user.email, full_name=user.full_name)
    user.password_hash = hash_password(new_password)
    user.must_change_password = True
    user.failed_login_attempts = 0
    user.locked_until = None
    user.password_changed_at = datetime.now(UTC)
    user.token_version += 1
    if actor is not None:
        audit.record_by(
            db,
            actor,
            "usuario.password_reseteado",
            "usuario",
            entidad_id=user.id,
            descripcion=f"Reseteó la contraseña de {user.email} e invalidó sus sesiones",
        )
    db.commit()
    return repo.get_user_with_roles(db, user.id) or user


def unlock_user(db: Session, user: User, *, actor: UserActor | None = None) -> User:
    _ensure_can_manage_target(actor, user)
    user.failed_login_attempts = 0
    user.locked_until = None
    if actor is not None:
        audit.record_by(
            db,
            actor,
            "usuario.desbloqueado",
            "usuario",
            entidad_id=user.id,
            descripcion=f"Desbloqueó la cuenta {user.email}",
        )
    db.commit()
    return repo.get_user_with_roles(db, user.id) or user


def revoke_sessions(db: Session, user: User, *, actor: UserActor | None = None) -> User:
    _ensure_can_manage_target(actor, user)
    user.token_version += 1
    if actor is not None:
        audit.record_by(
            db,
            actor,
            "usuario.sesiones_revocadas",
            "usuario",
            entidad_id=user.id,
            descripcion=f"Revocó todas las sesiones activas de {user.email}",
        )
    db.commit()
    return repo.get_user_with_roles(db, user.id) or user


__all__ = [
    "User",
    "create_user",
    "deactivate_user",
    "get_by_email",
    "get_user",
    "get_with_roles",
    "list_users",
    "reset_password",
    "revoke_sessions",
    "unlock_user",
    "update_user",
]
