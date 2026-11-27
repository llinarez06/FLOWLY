from __future__ import annotations

from collections.abc import Sequence
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.modules.taxonomy.models import CaseCategory, CaseDefinition


def list_definitions(db: Session, tenant_id: UUID) -> Sequence[CaseDefinition]:
    stmt = (
        select(CaseDefinition)
        .where(CaseDefinition.tenant_id == tenant_id)
        .order_by(CaseDefinition.nombre)
        .options(selectinload(CaseDefinition.categorias))
    )
    return db.execute(stmt).scalars().all()


def get_definition(db: Session, tenant_id: UUID, definition_id: UUID) -> CaseDefinition | None:
    stmt = (
        select(CaseDefinition)
        .where(CaseDefinition.id == definition_id, CaseDefinition.tenant_id == tenant_id)
        .options(selectinload(CaseDefinition.categorias))
    )
    return db.execute(stmt).scalar_one_or_none()


def get_definition_by_name(db: Session, tenant_id: UUID, nombre: str) -> CaseDefinition | None:
    stmt = select(CaseDefinition).where(
        CaseDefinition.tenant_id == tenant_id, CaseDefinition.nombre == nombre
    )
    return db.execute(stmt).scalar_one_or_none()


def create_definition(
    db: Session,
    *,
    tenant_id: UUID,
    nombre: str,
    descripcion: str | None,
    campos: list[dict[str, Any]],
) -> CaseDefinition:
    definition = CaseDefinition(
        tenant_id=tenant_id, nombre=nombre, descripcion=descripcion, campos=campos
    )
    db.add(definition)
    db.flush()
    return definition


def get_category(db: Session, tenant_id: UUID, category_id: UUID) -> CaseCategory | None:
    stmt = select(CaseCategory).where(
        CaseCategory.id == category_id, CaseCategory.tenant_id == tenant_id
    )
    return db.execute(stmt).scalar_one_or_none()


def get_category_by_name(db: Session, definition_id: UUID, nombre: str) -> CaseCategory | None:
    stmt = select(CaseCategory).where(
        CaseCategory.definicion_id == definition_id, CaseCategory.nombre == nombre
    )
    return db.execute(stmt).scalar_one_or_none()


def create_category(
    db: Session,
    *,
    tenant_id: UUID,
    definicion_id: UUID,
    nombre: str,
    descripcion: str | None,
    campos: list[dict[str, Any]],
    orden: int,
    guardar_factura_proveedor: bool = False,
) -> CaseCategory:
    category = CaseCategory(
        tenant_id=tenant_id,
        definicion_id=definicion_id,
        nombre=nombre,
        descripcion=descripcion,
        campos=campos,
        orden=orden,
        guardar_factura_proveedor=guardar_factura_proveedor,
    )
    db.add(category)
    db.flush()
    return category


def clear_invoice_flag_for_definition(
    db: Session, definition_id: UUID, *, exclude_category_id: UUID | None = None
) -> None:
    stmt = select(CaseCategory).where(
        CaseCategory.definicion_id == definition_id,
        CaseCategory.guardar_factura_proveedor.is_(True),
    )
    if exclude_category_id is not None:
        stmt = stmt.where(CaseCategory.id != exclude_category_id)
    for cat in db.execute(stmt).scalars():
        cat.guardar_factura_proveedor = False
