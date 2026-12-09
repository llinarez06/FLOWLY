"""RBAC endpoints: catalog, roles CRUD, role assignment (with anti-escalation & audit)."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.deps import CurrentUser, get_current_user, get_db, require_permission
from app.domain.permissions import catalog_as_dict
from app.modules.audit import service as audit
from app.modules.rbac import repository as repo
from app.modules.rbac import service
from app.modules.rbac.models import Role
from app.modules.rbac.schemas import CatalogEntry, PermissionSet, RoleCreate, RoleRead, RoleUpdate

router = APIRouter(prefix="/rbac", tags=["rbac"])


def _serialize_role(role: Role, user_count: int) -> dict[str, object]:
    return {
        "id": role.id,
        "name": role.name,
        "description": role.description,
        "permissions": role.permissions or {},
        "is_system": role.is_system,
        "user_count": user_count,
        "created_at": role.created_at,
    }


@router.get("/catalog", response_model=list[CatalogEntry])
def get_catalog(_: CurrentUser = Depends(get_current_user)) -> list[dict[str, object]]:
    """Permission catalog (drives the frontend role editor)."""
    return catalog_as_dict()


@router.get("/roles", response_model=list[RoleRead])
def list_roles(
    current: CurrentUser = Depends(require_permission("rbac", "leer")),
    db: Session = Depends(get_db),
) -> list[dict[str, object]]:
    roles = list(service.list_roles(db, current.tenant_id))
    counts = service.role_user_counts(db, current.tenant_id)
    return [_serialize_role(r, counts.get(r.id, 0)) for r in roles]


@router.post("/roles", response_model=RoleRead, status_code=status.HTTP_201_CREATED)
def create_role(
    payload: RoleCreate,
    current: CurrentUser = Depends(require_permission("rbac", "crear")),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    perms_dict = payload.permissions.model_dump()
    if payload.permissions.modulos:
        service.assert_can_grant(db, current, perms_dict)
    role = service.create_empty_role(
        db, tenant_id=current.tenant_id, name=payload.name, description=payload.description
    )
    if payload.permissions.modulos:
        role.permissions = perms_dict
    audit.record_by(
        db,
        current,
        "rbac.rol_creado",
        "rol",
        entidad_id=role.id,
        descripcion=f"Creó el rol «{role.name}»",
    )
    db.commit()
    db.refresh(role)
    return _serialize_role(role, 0)


@router.put("/roles/{role_id}", response_model=RoleRead)
def update_role(
    role_id: UUID,
    payload: RoleUpdate,
    current: CurrentUser = Depends(require_permission("rbac", "editar")),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    role = repo.get_role(db, role_id)
    if role is None or role.tenant_id != current.tenant_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Rol no encontrado")
    if role.is_system:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No se pueden modificar roles de sistema",
        )
    if payload.name is not None:
        clean = payload.name.strip()
        if clean.lower() in service.RESERVED_ROLE_NAMES:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"El nombre «{clean}» está reservado por el sistema",
            )
        existing = repo.get_role_by_name(db, current.tenant_id, clean)
        if existing is not None and existing.id != role.id:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Ya existe un rol con nombre {clean}",
            )
        role.name = clean
    if payload.description is not None:
        role.description = payload.description.strip() or None
    if payload.permissions is not None:
        perms_dict = payload.permissions.model_dump()
        service.assert_can_grant(db, current, perms_dict)
        role.permissions = perms_dict
    audit.record_by(
        db,
        current,
        "rbac.rol_actualizado",
        "rol",
        entidad_id=role.id,
        descripcion=f"Actualizó el rol «{role.name}»",
    )
    db.commit()
    service.invalidate_role_cache(role.id)
    db.refresh(role)
    counts = service.role_user_counts(db, current.tenant_id)
    return _serialize_role(role, counts.get(role.id, 0))


@router.put("/roles/{role_id}/permissions", response_model=RoleRead)
def set_role_permissions(
    role_id: UUID,
    payload: PermissionSet,
    current: CurrentUser = Depends(require_permission("rbac", "editar")),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    role = repo.get_role(db, role_id)
    if role is None or role.tenant_id != current.tenant_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Rol no encontrado")
    if role.is_system:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No se pueden modificar roles de sistema",
        )
    perms_dict = payload.model_dump()
    service.assert_can_grant(db, current, perms_dict)
    role.permissions = perms_dict
    audit.record_by(
        db,
        current,
        "rbac.permisos_actualizados",
        "rol",
        entidad_id=role.id,
        descripcion=f"Actualizó los permisos del rol «{role.name}»",
        detalles={"modulos": sorted(payload.modulos.keys())},
    )
    db.commit()
    service.invalidate_role_cache(role.id)
    db.refresh(role)
    counts = service.role_user_counts(db, current.tenant_id)
    return _serialize_role(role, counts.get(role.id, 0))


@router.delete("/roles/{role_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_role(
    role_id: UUID,
    current: CurrentUser = Depends(require_permission("rbac", "eliminar")),
    db: Session = Depends(get_db),
) -> None:
    role = repo.get_role(db, role_id)
    if role is None or role.tenant_id != current.tenant_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Rol no encontrado")
    if role.is_system:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No se pueden eliminar roles de sistema",
        )
    counts = service.role_user_counts(db, current.tenant_id)
    if counts.get(role.id, 0) > 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "No se puede eliminar un rol asignado a usuarios. "
                "Reasigne esos usuarios primero."
            ),
        )
    role_name = role.name
    db.delete(role)
    audit.record_by(
        db,
        current,
        "rbac.rol_eliminado",
        "rol",
        entidad_id=role_id,
        descripcion=f"Eliminó el rol «{role_name}»",
    )
    db.commit()
    service.invalidate_role_cache(role_id)


@router.post("/users/{user_id}/roles/{role_id}", status_code=status.HTTP_204_NO_CONTENT)
def assign_role(
    user_id: UUID,
    role_id: UUID,
    current: CurrentUser = Depends(require_permission("rbac", "asignar")),
    db: Session = Depends(get_db),
) -> None:
    from app.modules.users.service import get_with_roles

    role = repo.get_role(db, role_id)
    if role is None or role.tenant_id != current.tenant_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Rol no encontrado")
    target_user = get_with_roles(db, user_id)
    if target_user is None or target_user.tenant_id != current.tenant_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Usuario no encontrado")
    # SEC-10: un usuario no super_admin nunca puede alterar roles de un super_admin.
    target_is_super = any(r.is_system and r.name == "super_admin" for r in target_user.roles)
    if target_is_super and not current.is_super_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Solo un super_admin puede modificar los roles de otro super_admin",
        )
    service.assert_can_assign_roles(db, current, [role])
    if any(r.id == role_id for r in target_user.roles):
        return
    repo.assign_role_to_user(db, user_id, role_id)
    audit.record_by(
        db,
        current,
        "rbac.rol_asignado",
        "usuario",
        entidad_id=user_id,
        descripcion=f"Asignó el rol «{role.name}» a {target_user.email}",
    )
    db.commit()
    service.invalidate_role_cache(role_id)
