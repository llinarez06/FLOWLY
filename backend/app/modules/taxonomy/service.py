"""Taxonomía documental: casos de uso de definiciones y categorías.

Public interface of the module: ``cases`` and ``documents`` use these
functions to resolve definitions/categories and validate metadata.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.patching import UNSET, Unset
from app.domain.fields import validate_field_definitions
from app.modules.dictionaries import service as dictionaries
from app.modules.taxonomy import repository as repo
from app.modules.taxonomy.models import CaseCategory, CaseDefinition
from app.modules.taxonomy.schemas import FieldDefinition

DescriptionUpdate = str | None | Unset


def _dictionary_ids(payload: list[dict[str, Any]]) -> set[str]:
    raw: set[str] = set()
    for field in payload:
        dictionary_id = field.get("dictionary_id")
        if dictionary_id:
            raw.add(str(dictionary_id))
        for column in field.get("columns") or []:
            column_dictionary_id = column.get("dictionary_id")
            if column_dictionary_id:
                raw.add(str(column_dictionary_id))
    return raw


def _validated_fields(
    db: Session, tenant_id: UUID, fields: list[FieldDefinition] | None
) -> list[dict[str, Any]]:
    if fields is None:
        return []
    payload = [f.model_dump(mode="json") for f in fields]
    problems = validate_field_definitions(payload)
    if problems:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="; ".join(problems),
        )
    dictionaries.ensure_dictionaries(db, tenant_id, _dictionary_ids(payload))
    return payload


def list_definitions(db: Session, tenant_id: UUID) -> Sequence[CaseDefinition]:
    return repo.list_definitions(db, tenant_id)


def get_definition(db: Session, tenant_id: UUID, definition_id: UUID) -> CaseDefinition | None:
    return repo.get_definition(db, tenant_id, definition_id)


def get_definition_or_404(db: Session, tenant_id: UUID, definition_id: UUID) -> CaseDefinition:
    definition = repo.get_definition(db, tenant_id, definition_id)
    if definition is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Definición de caso no encontrada"
        )
    return definition


def create_definition(
    db: Session,
    *,
    tenant_id: UUID,
    nombre: str,
    descripcion: str | None,
    fields: list[FieldDefinition],
) -> CaseDefinition:
    if repo.get_definition_by_name(db, tenant_id, nombre) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Ya existe una definición de caso con nombre {nombre}",
        )
    definition = repo.create_definition(
        db,
        tenant_id=tenant_id,
        nombre=nombre,
        descripcion=descripcion,
        campos=_validated_fields(db, tenant_id, fields),
    )
    db.commit()
    return repo.get_definition(db, tenant_id, definition.id) or definition


def update_definition(
    db: Session,
    definition: CaseDefinition,
    *,
    nombre: str | None,
    descripcion: DescriptionUpdate = UNSET,
    fields: list[FieldDefinition] | None,
    activo: bool | None,
) -> CaseDefinition:
    if nombre is not None and nombre != definition.nombre:
        if repo.get_definition_by_name(db, definition.tenant_id, nombre) is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Ya existe una definición de caso con nombre {nombre}",
            )
        definition.nombre = nombre
    if not isinstance(descripcion, Unset):
        definition.descripcion = descripcion
    if fields is not None:
        definition.campos = _validated_fields(db, definition.tenant_id, fields)
    if activo is not None:
        definition.activo = activo
    db.commit()
    return repo.get_definition(db, definition.tenant_id, definition.id) or definition


def get_category(db: Session, tenant_id: UUID, category_id: UUID) -> CaseCategory | None:
    return repo.get_category(db, tenant_id, category_id)


def get_category_or_404(db: Session, tenant_id: UUID, category_id: UUID) -> CaseCategory:
    category = repo.get_category(db, tenant_id, category_id)
    if category is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Categoría no encontrada")
    return category


def create_category(
    db: Session,
    definition: CaseDefinition,
    *,
    nombre: str,
    descripcion: str | None,
    fields: list[FieldDefinition],
    orden: int,
    guardar_factura_proveedor: bool = False,
) -> CaseCategory:
    if repo.get_category_by_name(db, definition.id, nombre) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Ya existe una categoría con nombre {nombre} en esta definición",
        )
    if guardar_factura_proveedor:
        repo.clear_invoice_flag_for_definition(db, definition.id)
    category = repo.create_category(
        db,
        tenant_id=definition.tenant_id,
        definicion_id=definition.id,
        nombre=nombre,
        descripcion=descripcion,
        campos=_validated_fields(db, definition.tenant_id, fields),
        orden=orden,
        guardar_factura_proveedor=guardar_factura_proveedor,
    )
    db.commit()
    db.refresh(category)
    return category


def update_category(
    db: Session,
    definition: CaseDefinition,
    category: CaseCategory,
    *,
    nombre: str | None,
    descripcion: DescriptionUpdate = UNSET,
    fields: list[FieldDefinition] | None,
    orden: int | None,
    guardar_factura_proveedor: bool | None = None,
) -> CaseCategory:
    if nombre is not None and nombre != category.nombre:
        if repo.get_category_by_name(db, definition.id, nombre) is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Ya existe una categoría con nombre {nombre} en esta definición",
            )
        category.nombre = nombre
    if not isinstance(descripcion, Unset):
        category.descripcion = descripcion
    if fields is not None:
        category.campos = _validated_fields(db, definition.tenant_id, fields)
    if orden is not None:
        category.orden = orden
    if guardar_factura_proveedor is not None:
        if guardar_factura_proveedor:
            repo.clear_invoice_flag_for_definition(
                db, definition.id, exclude_category_id=category.id
            )
        category.guardar_factura_proveedor = guardar_factura_proveedor
    db.commit()
    db.refresh(category)
    return category


def delete_category(db: Session, category: CaseCategory) -> None:
    try:
        db.delete(category)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="La categoría tiene documentos asociados y no se puede eliminar",
        ) from exc


__all__ = [
    "CaseCategory",
    "CaseDefinition",
    "create_category",
    "create_definition",
    "delete_category",
    "get_category",
    "get_category_or_404",
    "get_definition",
    "get_definition_or_404",
    "list_definitions",
    "update_category",
    "update_definition",
]
