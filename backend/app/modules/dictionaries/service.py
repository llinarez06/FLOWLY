"""Diccionarios documentales: casos de uso.

Además del CRUD, este módulo resuelve las opciones de los campos
``dictionary`` de definiciones y categorías a partir de sus elementos
configurables. Así una lista como «Tipo de documento» se mantiene en un
solo lugar y se reutiliza en todos los formularios.
"""

from __future__ import annotations

from collections.abc import Sequence
from copy import deepcopy
from typing import Any
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.patching import UNSET, Unset
from app.modules.dictionaries import repository as repo
from app.modules.dictionaries.models import Dictionary
from app.modules.dictionaries.schemas import DictionaryItemInput

DescriptionUpdate = str | None | Unset


def _items_payload(items: list[DictionaryItemInput]) -> list[tuple[str, int, bool]]:
    return [(item.valor, item.orden, item.activo) for item in items]


def list_dictionaries(db: Session, tenant_id: UUID) -> Sequence[Dictionary]:
    return repo.list_dictionaries(db, tenant_id)


def get_dictionary(db: Session, tenant_id: UUID, dictionary_id: UUID) -> Dictionary | None:
    return repo.get_dictionary(db, tenant_id, dictionary_id)


def get_dictionary_or_404(db: Session, tenant_id: UUID, dictionary_id: UUID) -> Dictionary:
    dictionary = repo.get_dictionary(db, tenant_id, dictionary_id)
    if dictionary is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Diccionario no encontrado"
        )
    return dictionary


def create_dictionary(
    db: Session,
    *,
    tenant_id: UUID,
    nombre: str,
    descripcion: str | None,
    activo: bool,
    items: list[DictionaryItemInput],
) -> Dictionary:
    if repo.get_dictionary_by_name(db, tenant_id, nombre) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Ya existe un diccionario con nombre {nombre}",
        )
    dictionary = repo.create_dictionary(
        db,
        tenant_id=tenant_id,
        nombre=nombre,
        descripcion=descripcion,
        activo=activo,
        items=_items_payload(items),
    )
    db.commit()
    return repo.get_dictionary(db, tenant_id, dictionary.id) or dictionary


def update_dictionary(
    db: Session,
    dictionary: Dictionary,
    *,
    nombre: str | None,
    descripcion: DescriptionUpdate = UNSET,
    activo: bool | None,
    items: list[DictionaryItemInput] | None,
) -> Dictionary:
    if nombre is not None and nombre != dictionary.nombre:
        if repo.get_dictionary_by_name(db, dictionary.tenant_id, nombre) is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Ya existe un diccionario con nombre {nombre}",
            )
        dictionary.nombre = nombre
    if not isinstance(descripcion, Unset):
        dictionary.descripcion = descripcion
    if activo is not None:
        dictionary.activo = activo
    if items is not None:
        try:
            repo.replace_items(db, dictionary, _items_payload(items))
        except IntegrityError as exc:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="No se permiten valores duplicados en el diccionario",
            ) from exc
    db.commit()
    return repo.get_dictionary(db, dictionary.tenant_id, dictionary.id) or dictionary


def deactivate_dictionary(db: Session, dictionary: Dictionary) -> None:
    dictionary.activo = False
    db.commit()


def _uuid_set(raw_ids: set[str]) -> set[UUID]:
    parsed: set[UUID] = set()
    for raw in raw_ids:
        if not raw:
            continue
        try:
            parsed.add(UUID(str(raw)))
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Identificador de diccionario inválido: {raw}",
            ) from exc
    return parsed


def ensure_dictionaries(db: Session, tenant_id: UUID, raw_ids: set[str]) -> None:
    """Valida que las referencias a diccionarios existan en el tenant."""
    ids = _uuid_set(raw_ids)
    if not ids:
        return
    found = {dictionary.id for dictionary in repo.get_dictionaries(db, tenant_id, ids)}
    missing = [str(dictionary_id) for dictionary_id in ids if dictionary_id not in found]
    if missing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=("Diccionario no encontrado: " + ", ".join(sorted(missing))),
        )


def options_map(db: Session, tenant_id: UUID, dictionary_ids: set[UUID]) -> dict[str, list[str]]:
    return {
        str(dictionary.id): [item.valor for item in dictionary.items if item.activo]
        for dictionary in repo.get_dictionaries(db, tenant_id, dictionary_ids)
    }


def _raw_dictionary_ids(fields: list[dict[str, Any]]) -> set[str]:
    raw: set[str] = set()
    for field in fields:
        dictionary_id = field.get("dictionary_id")
        if dictionary_id:
            raw.add(str(dictionary_id))
        for column in field.get("columns") or []:
            column_dictionary_id = column.get("dictionary_id")
            if column_dictionary_id:
                raw.add(str(column_dictionary_id))
    return raw


def _resolve_field(field: dict[str, Any], options: dict[str, list[str]]) -> dict[str, Any]:
    resolved = deepcopy(field)
    dictionary_id = resolved.get("dictionary_id")
    if dictionary_id:
        resolved["options"] = options.get(str(dictionary_id), [])
    for column in resolved.get("columns") or []:
        column_dictionary_id = column.get("dictionary_id")
        if column_dictionary_id:
            column["options"] = options.get(str(column_dictionary_id), [])
    return resolved


def resolve_fields(
    db: Session, tenant_id: UUID, fields: list[dict[str, Any]] | None
) -> list[dict[str, Any]]:
    """Devuelve una copia de ``fields`` con las opciones resueltas."""
    fields = fields or []
    raw_ids = _raw_dictionary_ids(fields)
    if not raw_ids:
        return [deepcopy(field) for field in fields]
    options = options_map(db, tenant_id, _uuid_set(raw_ids))
    return [_resolve_field(field, options) for field in fields]


__all__ = [
    "Dictionary",
    "create_dictionary",
    "deactivate_dictionary",
    "ensure_dictionaries",
    "get_dictionary",
    "get_dictionary_or_404",
    "list_dictionaries",
    "options_map",
    "resolve_fields",
    "update_dictionary",
]
