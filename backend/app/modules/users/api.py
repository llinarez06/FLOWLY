"""Users endpoints: CRUD, deactivate, unlock, revoke sessions, and reset password."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.deps import CurrentUser, get_db, require_permission
from app.modules.users import service
from app.modules.users.models import User
from app.modules.users.schemas import PasswordReset, UserCreate, UserRead, UserUpdate

router = APIRouter(prefix="/users", tags=["users"])


def _get_or_404(tenant_id: UUID, user_id: UUID, db: Session) -> User:
    user = service.get_user(db, tenant_id, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Usuario no encontrado")
    return user


@router.get("", response_model=list[UserRead])
def list_users(
    current: CurrentUser = Depends(require_permission("usuarios", "leer")),
    db: Session = Depends(get_db),
) -> list[User]:
    return list(service.list_users(db, current.tenant_id))


@router.post("", response_model=UserRead, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: UserCreate,
    current: CurrentUser = Depends(require_permission("usuarios", "crear")),
    db: Session = Depends(get_db),
) -> object:
    return service.create_user(
        db,
        tenant_id=current.tenant_id,
        email=payload.email,
        full_name=payload.full_name,
        password=payload.password,
        role_ids=payload.role_ids,
        sucursal_id=payload.sucursal_id,
        actor=current,
    )


@router.get("/{user_id}", response_model=UserRead)
def get_user(
    user_id: UUID,
    current: CurrentUser = Depends(require_permission("usuarios", "leer")),
    db: Session = Depends(get_db),
) -> object:
    return _get_or_404(current.tenant_id, user_id, db)


@router.patch("/{user_id}", response_model=UserRead)
def update_user(
    user_id: UUID,
    payload: UserUpdate,
    current: CurrentUser = Depends(require_permission("usuarios", "editar")),
    db: Session = Depends(get_db),
) -> object:
    user = _get_or_404(current.tenant_id, user_id, db)
    return service.update_user(
        db,
        user,
        full_name=payload.full_name,
        active=payload.active,
        role_ids=payload.role_ids,
        password=payload.password,
        sucursal_id=payload.sucursal_id,
        update_sucursal="sucursal_id" in payload.model_fields_set,
        actor=current,
    )


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def deactivate_user(
    user_id: UUID,
    current: CurrentUser = Depends(require_permission("usuarios", "eliminar")),
    db: Session = Depends(get_db),
) -> None:
    user = _get_or_404(current.tenant_id, user_id, db)
    if user.id == current.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No puedes desactivar tu propia cuenta",
        )
    service.deactivate_user(db, user, actor=current)


@router.post("/{user_id}/reset-password", response_model=UserRead)
def reset_password(
    user_id: UUID,
    payload: PasswordReset,
    current: CurrentUser = Depends(require_permission("usuarios", "resetear_password")),
    db: Session = Depends(get_db),
) -> object:
    user = _get_or_404(current.tenant_id, user_id, db)
    return service.reset_password(db, user, payload.new_password, actor=current)


@router.post("/{user_id}/unlock", response_model=UserRead)
def unlock_user(
    user_id: UUID,
    current: CurrentUser = Depends(require_permission("usuarios", "editar")),
    db: Session = Depends(get_db),
) -> object:
    user = _get_or_404(current.tenant_id, user_id, db)
    return service.unlock_user(db, user, actor=current)


@router.post("/{user_id}/revoke-sessions", response_model=UserRead)
def revoke_sessions(
    user_id: UUID,
    current: CurrentUser = Depends(require_permission("usuarios", "editar")),
    db: Session = Depends(get_db),
) -> object:
    user = _get_or_404(current.tenant_id, user_id, db)
    return service.revoke_sessions(db, user, actor=current)
