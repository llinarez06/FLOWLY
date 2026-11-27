"""RBAC endpoints: catalog, roles CRUD, role assignment."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.deps import CurrentUser, get_current_user, get_db, require_permission
from app.domain.permissions import catalog_as_dict
from app.modules.rbac import repository as repo
from app.modules.rbac import service
from app.modules.rbac.models import Role
from app.modules.rbac.schemas import CatalogEntry, PermissionSet, RoleCreate, RoleRead, RoleUpdate

router = APIRouter(prefix="/rbac", tags=["rbac"])


@router.get("/catalog", response_model=list[CatalogEntry])
def get_catalog(_: CurrentUser = Depends(get_current_user)) -> list[dict[str, object]]:
    """Permission catalog (drives the frontend role editor)."""
    return catalog_as_dict()


@router.get("/roles", response_model=list[RoleRead])
def list_roles(
    current: CurrentUser = Depends(require_permission("rbac", "leer")),
    db: Session = Depends(get_db),
) -> list[Role]:
    return list(service.list_roles(db, current.tenant_id))


@router.post("/roles", response_model=RoleRead, status_code=status.HTTP_201_CREATED)
def create_role(
    payload: RoleCreate,
    current: CurrentUser = Depends(require_permission("rbac", "crear")),
    db: Session = Depends(get_db),
) -> object:
    role = service.create_empty_role(
        db, tenant_id=current.tenant_id, name=payload.name, description=payload.description
    )
    if payload.permissions.modulos:
        role.permissions = payload.permissions.model_dump()
    db.commit()
    db.refresh(role)
    return role


@router.put("/roles/{role_id}", response_model=RoleRead)
def update_role(
    role_id: UUID,
    payload: RoleUpdate,
    current: CurrentUser = Depends(require_permission("rbac", "editar")),
    db: Session = Depends(get_db),
) -> object:
    role = repo.get_role(db, role_id)
    if role is None or role.tenant_id != current.tenant_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Rol no encontrado")
    if role.is_system:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No se pueden modificar roles de sistema",
        )
    if payload.name is not None:
        role.name = payload.name
    if payload.description is not None:
        role.description = payload.description
    if payload.permissions is not None:
        role.permissions = payload.permissions.model_dump()
    db.commit()
    db.refresh(role)
    return role


@router.put("/roles/{role_id}/permissions", response_model=RoleRead)
def set_role_permissions(
    role_id: UUID,
    payload: PermissionSet,
    current: CurrentUser = Depends(require_permission("rbac", "editar")),
    db: Session = Depends(get_db),
) -> object:
    role = repo.get_role(db, role_id)
    if role is None or role.tenant_id != current.tenant_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Rol no encontrado")
    if role.is_system:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No se pueden modificar roles de sistema",
        )
    role.permissions = payload.model_dump()
    db.commit()
    db.refresh(role)
    return role


@router.post("/users/{user_id}/roles/{role_id}", status_code=status.HTTP_204_NO_CONTENT)
def assign_role(
    user_id: UUID,
    role_id: UUID,
    current: CurrentUser = Depends(require_permission("rbac", "asignar")),
    db: Session = Depends(get_db),
) -> None:
    role = repo.get_role(db, role_id)
    if role is None or role.tenant_id != current.tenant_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Rol no encontrado")
    repo.assign_role_to_user(db, user_id, role_id)
    db.commit()
