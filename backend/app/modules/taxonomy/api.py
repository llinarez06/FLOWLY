"""Case definitions (taxonomía) y categorías."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.deps import CurrentUser, get_db, require_permission
from app.core.patching import UNSET
from app.modules.taxonomy import service
from app.modules.taxonomy.models import CaseCategory, CaseDefinition
from app.modules.taxonomy.schemas import (
    CaseDefinitionCreate,
    CaseDefinitionRead,
    CaseDefinitionUpdate,
    CategoryCreate,
    CategoryRead,
    CategoryUpdate,
)

router = APIRouter(prefix="/case-definitions", tags=["taxonomy"])


@router.get("", response_model=list[CaseDefinitionRead])
def list_definitions(
    current: CurrentUser = Depends(require_permission("taxonomia", "leer")),
    db: Session = Depends(get_db),
) -> list[CaseDefinition]:
    return list(service.list_definitions(db, current.tenant_id))


@router.post("", response_model=CaseDefinitionRead, status_code=status.HTTP_201_CREATED)
def create_definition(
    payload: CaseDefinitionCreate,
    current: CurrentUser = Depends(require_permission("taxonomia", "crear")),
    db: Session = Depends(get_db),
) -> CaseDefinition:
    return service.create_definition(
        db,
        tenant_id=current.tenant_id,
        nombre=payload.nombre,
        descripcion=payload.descripcion,
        fields=payload.campos,
    )


@router.get("/{definition_id}", response_model=CaseDefinitionRead)
def get_definition(
    definition_id: UUID,
    current: CurrentUser = Depends(require_permission("taxonomia", "leer")),
    db: Session = Depends(get_db),
) -> CaseDefinition:
    return service.get_definition_or_404(db, current.tenant_id, definition_id)


@router.patch("/{definition_id}", response_model=CaseDefinitionRead)
def update_definition(
    definition_id: UUID,
    payload: CaseDefinitionUpdate,
    current: CurrentUser = Depends(require_permission("taxonomia", "editar")),
    db: Session = Depends(get_db),
) -> CaseDefinition:
    definition = service.get_definition_or_404(db, current.tenant_id, definition_id)
    return service.update_definition(
        db,
        definition,
        nombre=payload.nombre,
        descripcion=(payload.descripcion if "descripcion" in payload.model_fields_set else UNSET),
        fields=payload.campos,
        activo=payload.activo,
    )


@router.delete("/{definition_id}", status_code=status.HTTP_204_NO_CONTENT)
def deactivate_definition(
    definition_id: UUID,
    current: CurrentUser = Depends(require_permission("taxonomia", "eliminar")),
    db: Session = Depends(get_db),
) -> None:
    definition = service.get_definition_or_404(db, current.tenant_id, definition_id)
    service.update_definition(
        db,
        definition,
        nombre=None,
        fields=None,
        activo=False,
    )


# --- Categorías de la definición ---


@router.post(
    "/{definition_id}/categories",
    response_model=CategoryRead,
    status_code=status.HTTP_201_CREATED,
)
def create_category(
    definition_id: UUID,
    payload: CategoryCreate,
    current: CurrentUser = Depends(require_permission("taxonomia", "crear")),
    db: Session = Depends(get_db),
) -> CaseCategory:
    definition = service.get_definition_or_404(db, current.tenant_id, definition_id)
    return service.create_category(
        db,
        definition,
        nombre=payload.nombre,
        descripcion=payload.descripcion,
        fields=payload.campos,
        orden=payload.orden,
        guardar_factura_proveedor=payload.guardar_factura_proveedor,
    )


@router.patch(
    "/{definition_id}/categories/{category_id}",
    response_model=CategoryRead,
)
def update_category(
    definition_id: UUID,
    category_id: UUID,
    payload: CategoryUpdate,
    current: CurrentUser = Depends(require_permission("taxonomia", "editar")),
    db: Session = Depends(get_db),
) -> CaseCategory:
    definition = service.get_definition_or_404(db, current.tenant_id, definition_id)
    category = service.get_category_or_404(db, current.tenant_id, category_id)
    if category.definicion_id != definition.id:
        raise HTTPException(status_code=404, detail="Categoría no encontrada")
    return service.update_category(
        db,
        definition,
        category,
        nombre=payload.nombre,
        descripcion=(payload.descripcion if "descripcion" in payload.model_fields_set else UNSET),
        fields=payload.campos,
        orden=payload.orden,
        guardar_factura_proveedor=payload.guardar_factura_proveedor,
    )


@router.delete(
    "/{definition_id}/categories/{category_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_category(
    definition_id: UUID,
    category_id: UUID,
    current: CurrentUser = Depends(require_permission("taxonomia", "eliminar")),
    db: Session = Depends(get_db),
) -> None:
    definition = service.get_definition_or_404(db, current.tenant_id, definition_id)
    category = service.get_category_or_404(db, current.tenant_id, category_id)
    if category.definicion_id != definition.id:
        raise HTTPException(status_code=404, detail="Categoría no encontrada")
    service.delete_category(db, category)
