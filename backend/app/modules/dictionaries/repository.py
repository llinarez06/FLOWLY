from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.modules.dictionaries.models import Dictionary, DictionaryItem


def list_dictionaries(db: Session, tenant_id: UUID) -> Sequence[Dictionary]:
    stmt = (
        select(Dictionary)
        .where(Dictionary.tenant_id == tenant_id)
        .order_by(Dictionary.nombre)
        .options(selectinload(Dictionary.items))
    )
    return db.execute(stmt).scalars().all()


def get_dictionary(db: Session, tenant_id: UUID, dictionary_id: UUID) -> Dictionary | None:
    stmt = (
        select(Dictionary)
        .where(Dictionary.id == dictionary_id, Dictionary.tenant_id == tenant_id)
        .options(selectinload(Dictionary.items))
    )
    return db.execute(stmt).scalar_one_or_none()


def get_dictionary_by_name(db: Session, tenant_id: UUID, nombre: str) -> Dictionary | None:
    stmt = select(Dictionary).where(Dictionary.tenant_id == tenant_id, Dictionary.nombre == nombre)
    return db.execute(stmt).scalar_one_or_none()


def get_dictionaries(
    db: Session, tenant_id: UUID, dictionary_ids: set[UUID]
) -> Sequence[Dictionary]:
    if not dictionary_ids:
        return []
    stmt = (
        select(Dictionary)
        .where(Dictionary.tenant_id == tenant_id, Dictionary.id.in_(dictionary_ids))
        .options(selectinload(Dictionary.items))
    )
    return db.execute(stmt).scalars().all()


def create_dictionary(
    db: Session,
    *,
    tenant_id: UUID,
    nombre: str,
    descripcion: str | None,
    activo: bool,
    items: list[tuple[str, int, bool]],
) -> Dictionary:
    dictionary = Dictionary(
        tenant_id=tenant_id,
        nombre=nombre,
        descripcion=descripcion,
        activo=activo,
    )
    for valor, orden, item_activo in items:
        dictionary.items.append(
            DictionaryItem(tenant_id=tenant_id, valor=valor, orden=orden, activo=item_activo)
        )
    db.add(dictionary)
    db.flush()
    return dictionary


def replace_items(db: Session, dictionary: Dictionary, items: list[tuple[str, int, bool]]) -> None:
    for item in list(dictionary.items):
        db.delete(item)
    db.flush()
    for valor, orden, item_activo in items:
        dictionary.items.append(
            DictionaryItem(
                tenant_id=dictionary.tenant_id,
                valor=valor,
                orden=orden,
                activo=item_activo,
            )
        )
    db.flush()
