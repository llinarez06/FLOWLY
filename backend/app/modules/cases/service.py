"""Casos / expedientes: casos de uso.

The case metadata is validated against the field definitions of its
``CaseDefinition`` before it is persisted.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.domain.fields import validate_metadata
from app.modules.audit import service as audit
from app.modules.audit.service import Actor
from app.modules.cases import repository as repo
from app.modules.cases.models import Case
from app.modules.dictionaries import service as dictionaries
from app.modules.taxonomy import service as taxonomy
from app.modules.taxonomy.models import CaseDefinition


def _validate(
    db: Session, tenant_id: UUID, campos: list[dict[str, Any]], datos: dict[str, Any]
) -> dict[str, Any]:
    resolved = dictionaries.resolve_fields(db, tenant_id, campos)
    cleaned, errors = validate_metadata(resolved, datos)
    if errors:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="; ".join(errors),
        )
    return cleaned


def list_cases(
    db: Session,
    tenant_id: UUID,
    *,
    definicion_id: UUID | None = None,
    activa: bool | None = None,
) -> Sequence[Case]:
    return repo.list_cases(db, tenant_id, definicion_id=definicion_id, activa=activa)


def get_case(db: Session, tenant_id: UUID, case_id: UUID) -> Case | None:
    return repo.get_case(db, tenant_id, case_id)


def get_case_or_404(db: Session, tenant_id: UUID, case_id: UUID) -> Case:
    case = repo.get_case(db, tenant_id, case_id)
    if case is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Caso no encontrado")
    return case


def _active_definition(db: Session, tenant_id: UUID, definition_id: UUID) -> CaseDefinition:
    definition = taxonomy.get_definition(db, tenant_id, definition_id)
    if definition is None or not definition.activo:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Definición de caso no encontrada o inactiva",
        )
    return definition


def create_case(
    db: Session,
    *,
    tenant_id: UUID,
    definicion_id: UUID,
    codigo: str,
    nombre: str,
    datos: dict[str, Any],
    actor: Actor | None = None,
) -> Case:
    definition = _active_definition(db, tenant_id, definicion_id)
    if repo.get_by_code(db, tenant_id, codigo) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Ya existe un caso con código {codigo}",
        )
    cleaned = _validate(db, tenant_id, definition.campos, datos)
    case = repo.create(
        db,
        tenant_id=tenant_id,
        definicion_id=definition.id,
        codigo=codigo,
        nombre=nombre,
        datos=cleaned,
    )
    if actor is not None:
        audit.record_by(
            db,
            actor,
            "caso.creado",
            "caso",
            entidad_id=case.id,
            caso_id=case.id,
            descripcion=f"Creó el expediente {codigo} · {nombre}",
            detalles={"definicion": definition.nombre},
        )
    from app.modules.notifications import service as notifications

    notifications.emit(
        db,
        tenant_id=tenant_id,
        modulo="entidades",
        categoria="caso_creado",
        severidad="info",
        titulo=f"Nuevo expediente: {codigo}",
        mensaje=f"{nombre} ({definition.nombre})",
        ruta=f"/cases/{case.id}",
        entidad_tipo="caso",
        entidad_id=case.id,
        actor_nombre=actor.full_name if actor else "",
    )
    db.commit()
    return repo.get_case(db, tenant_id, case.id) or case


def update_case(
    db: Session,
    case: Case,
    *,
    nombre: str | None,
    datos: dict[str, Any] | None,
    activa: bool | None,
    actor: Actor | None = None,
) -> Case:
    cambios: dict[str, Any] = {}
    if nombre is not None and nombre != case.nombre:
        cambios["nombre"] = {"antes": case.nombre, "despues": nombre}
        case.nombre = nombre
    if datos is not None:
        cleaned = _validate(db, case.tenant_id, case.definicion.campos, datos)
        changed = sorted(
            k for k in set(cleaned) | set(case.datos) if cleaned.get(k) != case.datos.get(k)
        )
        if changed:
            cambios["metadata"] = changed
        case.datos = cleaned
    if activa is not None and activa != case.activa:
        cambios["activa"] = {"antes": case.activa, "despues": activa}
        case.activa = activa
    if actor is not None and cambios:
        audit.record_by(
            db,
            actor,
            "caso.actualizado",
            "caso",
            entidad_id=case.id,
            caso_id=case.id,
            descripcion=f"Actualizó el expediente {case.codigo}",
            detalles=cambios,
        )
    db.commit()
    return repo.get_case(db, case.tenant_id, case.id) or case


def deactivate_case(db: Session, case: Case, actor: Actor | None = None) -> Case:
    case.activa = False
    if actor is not None:
        audit.record_by(
            db,
            actor,
            "caso.desactivado",
            "caso",
            entidad_id=case.id,
            caso_id=case.id,
            descripcion=f"Desactivó el expediente {case.codigo}",
        )
    db.commit()
    return case


def register_view(db: Session, case: Case, actor: Actor) -> None:
    """Deja constancia de quién consultó el expediente (trazabilidad de acceso)."""
    if audit.recently_recorded(db, case.tenant_id, actor.id, "caso.consultado", case.id):
        return
    audit.record_by(
        db,
        actor,
        "caso.consultado",
        "caso",
        entidad_id=case.id,
        caso_id=case.id,
        descripcion=f"Consultó el expediente {case.codigo}",
    )
    db.commit()


def detail(case: Case) -> dict[str, Any]:
    definition = case.definicion
    return {
        "id": case.id,
        "definicion_id": case.definicion_id,
        "definicion_nombre": definition.nombre,
        "codigo": case.codigo,
        "nombre": case.nombre,
        "datos": case.datos,
        "activa": case.activa,
        "created_at": case.created_at,
        "updated_at": case.updated_at,
        "campos_definicion": definition.campos,
        "categorias": definition.categorias,
    }


__all__ = [
    "Case",
    "create_case",
    "deactivate_case",
    "detail",
    "get_case",
    "get_case_or_404",
    "list_cases",
    "register_view",
    "update_case",
]
