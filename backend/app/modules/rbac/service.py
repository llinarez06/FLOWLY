"""RBAC evaluation and role management (pure logic, uses repositories).

Public interface of the module: other modules may import these functions,
never ``rbac.repository`` directly.

Anti-escalation rules (OWASP A01):
- Only a super_admin can assign system roles (super_admin).
- A non super_admin can only grant (in a role) or assign (to a user) the
  permissions they already hold themselves.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Iterable, Sequence
from typing import Any, Protocol
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.domain.permissions import all_permissions
from app.modules.rbac.models import Role, UserRole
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

RESERVED_ROLE_NAMES = frozenset({"super_admin", "superadmin", "root", "admin_plataforma"})


class PermissionActor(Protocol):
    id: UUID
    tenant_id: UUID
    role_ids: list[UUID]
    is_super_admin: bool


def _granted(perms: Any) -> dict[str, set[str]]:
    modulos: dict[str, Any] = perms.get("modulos", {}) if isinstance(perms, dict) else {}
    out: dict[str, set[str]] = {}
    for module, actions in modulos.items():
        if isinstance(actions, dict):
            granted = {a for a, v in actions.items() if v is True}
            if granted:
                out[module] = granted
    return out


_ROLE_CACHE_TTL = 30.0
_role_cache_lock = threading.Lock()
_role_perms_cache: dict[UUID, tuple[float, dict[str, set[str]]]] = {}


def invalidate_role_cache(role_id: UUID | None = None) -> None:
    """Invalida la caché de permisos al editar o eliminar un rol (PERF-04)."""
    with _role_cache_lock:
        if role_id is None:
            _role_perms_cache.clear()
        else:
            _role_perms_cache.pop(role_id, None)


def _load_roles_granted(db: Session, role_ids: Sequence[UUID]) -> list[dict[str, set[str]]]:
    unique_ids = list(dict.fromkeys(role_ids))
    if not unique_ids:
        return []
    now = time.monotonic()
    hits: dict[UUID, dict[str, set[str]]] = {}
    missing: list[UUID] = []
    with _role_cache_lock:
        for rid in unique_ids:
            entry = _role_perms_cache.get(rid)
            if entry is not None and entry[0] > now:
                hits[rid] = entry[1]
            else:
                missing.append(rid)
    if missing:
        rows = db.execute(select(Role.id, Role.permissions).where(Role.id.in_(missing))).all()
        exp = now + _ROLE_CACHE_TTL
        with _role_cache_lock:
            for rid, perms in rows:
                parsed = _granted(perms)
                _role_perms_cache[rid] = (exp, parsed)
                hits[rid] = parsed
    return [hits[rid] for rid in unique_ids if rid in hits]


def has_permission(db: Session, role_ids: Sequence[UUID], module: str, action: str) -> bool:
    """Return True if ANY of the user's roles grants ``module.action``."""
    if not role_ids:
        return False
    return any(
        action in granted.get(module, set()) for granted in _load_roles_granted(db, role_ids)
    )


def effective_permissions(
    db: Session, role_ids: Sequence[UUID], *, is_super_admin: bool = False
) -> dict[str, set[str]]:
    """Union of every permission granted by the user's roles."""
    if is_super_admin:
        return all_permissions()
    merged: dict[str, set[str]] = {}
    if not role_ids:
        return merged
    for granted in _load_roles_granted(db, role_ids):
        for module, actions in granted.items():
            merged.setdefault(module, set()).update(actions)
    return merged


def _missing(requested: dict[str, set[str]], held: dict[str, set[str]]) -> list[str]:
    return sorted(
        f"{module}.{action}"
        for module, actions in requested.items()
        for action in actions
        if action not in held.get(module, set())
    )


def assert_can_grant(db: Session, actor: PermissionActor, permissions: dict[str, Any]) -> None:
    """Block granting permissions the actor does not hold (privilege escalation)."""
    if actor.is_super_admin:
        return
    held = effective_permissions(db, actor.role_ids)
    missing = _missing(_granted(permissions), held)
    if missing:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No puede otorgar permisos que usted no posee: " + ", ".join(missing[:12]),
        )


def assert_can_assign_roles(db: Session, actor: PermissionActor, roles: Iterable[Role]) -> None:
    """Block assigning system roles or roles broader than the actor's permissions."""
    if actor.is_super_admin:
        return
    held = effective_permissions(db, actor.role_ids)
    for role in roles:
        if role.is_system:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Solo un super_admin puede asignar el rol de sistema «{role.name}»",
            )
        missing = _missing(_granted(role.permissions), held)
        if missing:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    f"No puede asignar el rol «{role.name}»: incluye permisos que usted no "
                    "posee (" + ", ".join(missing[:8]) + ")"
                ),
            )


def resolve_tenant_roles(db: Session, tenant_id: UUID, role_ids: Iterable[UUID]) -> list[Role]:
    roles: list[Role] = []
    for role_id in dict.fromkeys(role_ids):
        role = _get_role(db, role_id)
        if role is None or role.tenant_id != tenant_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uno de los roles indicados no existe en este tenant",
            )
        roles.append(role)
    return roles


def list_roles(db: Session, tenant_id: UUID) -> Sequence[Role]:
    return _list_roles(db, tenant_id)


def role_user_counts(db: Session, tenant_id: UUID) -> dict[UUID, int]:
    rows = db.execute(
        select(UserRole.role_id, func.count(UserRole.user_id))
        .join(Role, Role.id == UserRole.role_id)
        .where(Role.tenant_id == tenant_id)
        .group_by(UserRole.role_id)
    ).all()
    return {role_id: int(count) for role_id, count in rows}


def get_role(db: Session, role_id: UUID) -> Role | None:
    """Public accessor used by other modules (users, tenants)."""
    return _get_role(db, role_id)


def assign_role(db: Session, user_id: UUID, role_id: UUID) -> None:
    """Public way for other modules to assign a role to a user."""
    _assign_role_to_user(db, user_id, role_id)


def create_empty_role(
    db: Session, *, tenant_id: UUID, name: str, description: str | None = None
) -> Role:
    clean = name.strip()
    if clean.lower() in RESERVED_ROLE_NAMES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"El nombre «{clean}» está reservado por el sistema",
        )
    if get_role_by_name(db, tenant_id, clean) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Ya existe un rol con nombre {clean}",
        )
    return _create_role(
        db,
        tenant_id=tenant_id,
        name=clean,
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
    "RESERVED_ROLE_NAMES",
    "assert_can_assign_roles",
    "assert_can_grant",
    "assign_role",
    "create_empty_role",
    "effective_permissions",
    "ensure_super_admin_role",
    "get_role",
    "has_permission",
    "invalidate_role_cache",
    "list_roles",
    "resolve_tenant_roles",
    "role_user_counts",
]
