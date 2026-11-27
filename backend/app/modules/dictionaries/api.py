"""Diccionarios documentales: listas configurables para campos desplegables."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.deps import CurrentUser, get_db, require_permission
from app.core.patching import UNSET
from app.modules.dictionaries import service
from app.modules.dictionaries.models import Dictionary
from app.modules.dictionaries.schemas import (
    DictionaryCreate,
    DictionaryRead,
    DictionaryUpdate,
)

router = APIRouter(prefix="/dictionaries", tags=["dictionaries"])


@router.get("", response_model=list[DictionaryRead])
def list_dictionaries(
    current: CurrentUser = Depends(require_permission("diccionarios", "leer")),
    db: Session = Depends(get_db),
) -> list[Dictionary]:
    return list(service.list_dictionaries(db, current.tenant_id))


@router.post("", response_model=DictionaryRead, status_code=status.HTTP_201_CREATED)
def create_dictionary(
    payload: DictionaryCreate,
    current: CurrentUser = Depends(require_permission("diccionarios", "crear")),
    db: Session = Depends(get_db),
) -> Dictionary:
    return service.create_dictionary(
        db,
        tenant_id=current.tenant_id,
        nombre=payload.nombre,
        descripcion=payload.descripcion,
        activo=payload.activo,
        items=payload.items,
    )


@router.get("/{dictionary_id}", response_model=DictionaryRead)
def get_dictionary(
    dictionary_id: UUID,
    current: CurrentUser = Depends(require_permission("diccionarios", "leer")),
    db: Session = Depends(get_db),
) -> Dictionary:
    return service.get_dictionary_or_404(db, current.tenant_id, dictionary_id)


@router.patch("/{dictionary_id}", response_model=DictionaryRead)
def update_dictionary(
    dictionary_id: UUID,
    payload: DictionaryUpdate,
    current: CurrentUser = Depends(require_permission("diccionarios", "editar")),
    db: Session = Depends(get_db),
) -> Dictionary:
    dictionary = service.get_dictionary_or_404(db, current.tenant_id, dictionary_id)
    return service.update_dictionary(
        db,
        dictionary,
        nombre=payload.nombre,
        descripcion=(payload.descripcion if "descripcion" in payload.model_fields_set else UNSET),
        activo=payload.activo,
        items=payload.items,
    )


@router.delete("/{dictionary_id}", status_code=status.HTTP_204_NO_CONTENT)
def deactivate_dictionary(
    dictionary_id: UUID,
    current: CurrentUser = Depends(require_permission("diccionarios", "eliminar")),
    db: Session = Depends(get_db),
) -> None:
    dictionary = service.get_dictionary_or_404(db, current.tenant_id, dictionary_id)
    service.deactivate_dictionary(db, dictionary)
