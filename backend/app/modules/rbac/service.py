"""RBAC evaluation and role management (pure logic, uses repositories).

Public interface of the module: other modules may import these functions,
never ``rbac.repository`` directly.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.rbac.models import Role
from app.modules.rbac.repository import (
    assign_role_to_user as _assign_role_to_user,
)
from app.modules.rbac.repository import (
    create_role as _create_role,
)
from app.modules.rbac.repository import (
    get_role as _get_role,
)
from app.modules.rbac.repository import (
    get_role_by_name,
)
from app.modules.rbac.repository import (
    list_roles as _list_roles,
)


def has_permission(db: Session, role_ids: Sequence[UUID], module: str, action: str) -> bool:
    """Return True if ANY of the user's roles grants ``module.action``.

    Restrictions on the role can strip the permission (blocked folders,
    document types, etc.). Kept simple in Sprint 1 — full ACL cascade
    lands in the entities sprint.
    """
    if not role_ids:
        return False
    stmt = select(Role.permissions).where(Role.id.in_(list(role_ids)))
    for (perms,) in db.execute(stmt):
        modulos: dict[str, Any] = perms.get("modulos", {}) if isinstance(perms, dict) else {}
        actions = modulos.get(module, {})
        if actions.get(action) is True:
            return True
    return False


def list_roles(db: Session, tenant_id: UUID) -> Sequence[Role]:
    return _list_roles(db, tenant_id)


def get_role(db: Session, role_id: UUID) -> Role | None:
    """Public accessor used by other modules (users, tenants)."""
    return _get_role(db, role_id)


def assign_role(db: Session, user_id: UUID, role_id: UUID) -> None:
    """Public way for other modules to assign a role to a user."""
    _assign_role_to_user(db, user_id, role_id)


def create_empty_role(
    db: Session, *, tenant_id: UUID, name: str, description: str | None = None
) -> Role:
    if get_role_by_name(db, tenant_id, name) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Ya existe un rol con nombre {name}",
        )
    return _create_role(
        db,
        tenant_id=tenant_id,
        name=name,
        description=description,
        permissions={"modulos": {}, "restricciones": {}, "scoped": {}},
    )


def ensure_super_admin_role(db: Session, tenant_id: UUID) -> Role:
    """Idempotent — creates the system super_admin role on tenant provisioning."""
    existing = get_role_by_name(db, tenant_id, "super_admin")
    if existing is not None:
        return existing
    return _create_role(
        db,
        tenant_id=tenant_id,
        name="super_admin",
        description="Rol de sistema: acceso total. No editable.",
        permissions={},  # bypass en get_current_user via is_super_admin
        is_system=True,
    )


__all__ = [
    "assign_role",
    "create_empty_role",
    "ensure_super_admin_role",
    "get_role",
    "has_permission",
    "list_roles",
]
