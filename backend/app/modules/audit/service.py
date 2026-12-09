"""Registro y consulta de la trazabilidad.

Cada evento guarda ``hash = sha256(hash_prev + contenido canónico)``. Romper
o reordenar un evento invalida la cadena desde ese punto, lo que se detecta
con ``verify_chain``. La tabla además es append-only a nivel de BD.

Los eventos se escriben en la MISMA transacción que la operación de negocio:
si la operación falla, no queda un evento huérfano, y viceversa.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterator, Sequence
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol
from uuid import UUID

from sqlalchemy import or_, select, text
from sqlalchemy.orm import Session

from app.core.request_context import get_request_info
from app.modules.audit.models import AuditEvent

GENESIS = "0" * 64


def _canonical(event: AuditEvent) -> str:
    payload = {
        "tenant_id": str(event.tenant_id),
        "actor_id": str(event.actor_id) if event.actor_id else None,
        "accion": event.accion,
        "entidad_tipo": event.entidad_tipo,
        "entidad_id": str(event.entidad_id) if event.entidad_id else None,
        "caso_id": str(event.caso_id) if event.caso_id else None,
        "documento_id": str(event.documento_id) if event.documento_id else None,
        "tarea_id": str(event.tarea_id) if event.tarea_id else None,
        "descripcion": event.descripcion,
        "detalles": event.detalles,
        "created_at": event.created_at.astimezone(UTC).isoformat(),
    }
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)


def _digest(prev: str, event: AuditEvent) -> str:
    return hashlib.sha256((prev + _canonical(event)).encode()).hexdigest()


def record(
    db: Session,
    *,
    tenant_id: UUID,
    actor_id: UUID | None,
    actor_nombre: str,
    accion: str,
    entidad_tipo: str,
    entidad_id: UUID | None = None,
    caso_id: UUID | None = None,
    documento_id: UUID | None = None,
    tarea_id: UUID | None = None,
    descripcion: str = "",
    detalles: dict[str, Any] | None = None,
) -> AuditEvent:
    """Agrega un evento a la cadena del tenant. No hace commit."""
    # PERF-01: lock de 64 bits (hashtextextended) evita colisiones entre tenants distintos.
    db.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 0))"),
        {"k": f"audit:{tenant_id}"},
    )
    prev = db.execute(
        select(AuditEvent.hash)
        .where(AuditEvent.tenant_id == tenant_id)
        .order_by(AuditEvent.seq.desc())
        .limit(1)
    ).scalar_one_or_none()
    info = get_request_info()
    event = AuditEvent(
        tenant_id=tenant_id,
        actor_id=actor_id,
        actor_nombre=actor_nombre[:256],
        accion=accion,
        entidad_tipo=entidad_tipo,
        entidad_id=entidad_id,
        caso_id=caso_id,
        documento_id=documento_id,
        tarea_id=tarea_id,
        descripcion=descripcion,
        detalles=json.loads(json.dumps(detalles or {}, default=str)),
        ip=info.ip,
        user_agent=info.user_agent,
        request_id=info.request_id,
        created_at=datetime.now(UTC),
        hash_prev=prev or GENESIS,
    )
    event.hash = _digest(event.hash_prev, event)
    db.add(event)
    db.flush()
    return event


class Actor(Protocol):
    id: UUID
    tenant_id: UUID
    full_name: str


def record_by(
    db: Session, actor: Actor, accion: str, entidad_tipo: str, **kwargs: Any
) -> AuditEvent:
    """Atajo para registrar un evento hecho por el usuario autenticado."""
    return record(
        db,
        tenant_id=actor.tenant_id,
        actor_id=actor.id,
        actor_nombre=actor.full_name,
        accion=accion,
        entidad_tipo=entidad_tipo,
        **kwargs,
    )


def recently_recorded(
    db: Session,
    tenant_id: UUID,
    actor_id: UUID,
    accion: str,
    entidad_id: UUID,
    *,
    minutes: int = 10,
) -> bool:
    """Evita inundar la bitácora con consultas repetidas del mismo usuario."""
    since = datetime.now(UTC) - timedelta(minutes=minutes)
    stmt = (
        select(AuditEvent.id)
        .where(
            AuditEvent.tenant_id == tenant_id,
            AuditEvent.actor_id == actor_id,
            AuditEvent.accion == accion,
            AuditEvent.entidad_id == entidad_id,
            AuditEvent.created_at >= since,
        )
        .limit(1)
    )
    return db.execute(stmt).first() is not None


def list_events(
    db: Session,
    tenant_id: UUID,
    *,
    caso_id: UUID | None = None,
    documento_id: UUID | None = None,
    actor_id: UUID | None = None,
    accion: str | None = None,
    entidad_tipo: str | None = None,
    desde: datetime | None = None,
    hasta: datetime | None = None,
    limit: int = 200,
    offset: int = 0,
) -> Sequence[AuditEvent]:
    stmt = select(AuditEvent).where(AuditEvent.tenant_id == tenant_id)
    if caso_id is not None:
        stmt = stmt.where(AuditEvent.caso_id == caso_id)
    if documento_id is not None:
        stmt = stmt.where(AuditEvent.documento_id == documento_id)
    if actor_id is not None:
        stmt = stmt.where(AuditEvent.actor_id == actor_id)
    if accion:
        stmt = stmt.where(AuditEvent.accion == accion)
    if entidad_tipo:
        stmt = stmt.where(AuditEvent.entidad_tipo == entidad_tipo)
    if desde is not None:
        stmt = stmt.where(AuditEvent.created_at >= desde)
    if hasta is not None:
        stmt = stmt.where(AuditEvent.created_at <= hasta)
    stmt = stmt.order_by(AuditEvent.seq.desc()).offset(offset).limit(limit)
    return db.execute(stmt).scalars().all()


def iter_events(
    db: Session,
    tenant_id: UUID,
    *,
    caso_id: UUID | None = None,
    documento_id: UUID | None = None,
    desde: datetime | None = None,
    hasta: datetime | None = None,
    limit: int = 50_000,
) -> Iterator[AuditEvent]:
    """Streaming de eventos con yield_per(500) para evitar picos de RAM en CSV (PERF-03)."""
    stmt = select(AuditEvent).where(AuditEvent.tenant_id == tenant_id)
    if caso_id is not None:
        stmt = stmt.where(AuditEvent.caso_id == caso_id)
    if documento_id is not None:
        stmt = stmt.where(AuditEvent.documento_id == documento_id)
    if desde is not None:
        stmt = stmt.where(AuditEvent.created_at >= desde)
    if hasta is not None:
        stmt = stmt.where(AuditEvent.created_at <= hasta)
    stmt = stmt.order_by(AuditEvent.seq.desc()).limit(limit).execution_options(yield_per=500)
    yield from db.execute(stmt).scalars()


def case_trail(
    db: Session, tenant_id: UUID, caso_id: UUID, *, limit: int = 500
) -> Sequence[AuditEvent]:
    """Todo lo ocurrido en el expediente: el caso, sus documentos, tareas y workflows."""
    stmt = (
        select(AuditEvent)
        .where(
            AuditEvent.tenant_id == tenant_id,
            or_(AuditEvent.caso_id == caso_id, AuditEvent.entidad_id == caso_id),
        )
        .order_by(AuditEvent.seq.desc())
        .limit(limit)
    )
    return list(reversed(db.execute(stmt).scalars().all()))


def document_trail(
    db: Session, tenant_id: UUID, documento_id: UUID, *, limit: int = 500
) -> Sequence[AuditEvent]:
    stmt = (
        select(AuditEvent)
        .where(AuditEvent.tenant_id == tenant_id, AuditEvent.documento_id == documento_id)
        .order_by(AuditEvent.seq.desc())
        .limit(limit)
    )
    return list(reversed(db.execute(stmt).scalars().all()))


REVIEW_ACTIONS = {
    "documento.visualizado",
    "documento.previsualizado",
    "documento.descargado",
    "documento.actualizado",
    "documento.revisado",
    "tarea.completada",
    "tarea.tomada",
}


def reviewers_summary(events: Sequence[AuditEvent]) -> list[dict[str, Any]]:
    """Quién ha tocado/revisado el elemento: primera y última vez y acciones."""
    by_actor: dict[str, dict[str, Any]] = {}
    for e in events:
        key = str(e.actor_id) if e.actor_id else "sistema"
        item = by_actor.setdefault(
            key,
            {
                "actor_id": e.actor_id,
                "actor_nombre": e.actor_nombre or "Sistema",
                "acciones": {},
                "primera_vez": e.created_at,
                "ultima_vez": e.created_at,
                "reviso": False,
            },
        )
        item["acciones"][e.accion] = item["acciones"].get(e.accion, 0) + 1
        item["ultima_vez"] = max(item["ultima_vez"], e.created_at)
        item["primera_vez"] = min(item["primera_vez"], e.created_at)
        if e.accion in REVIEW_ACTIONS:
            item["reviso"] = True
    return sorted(by_actor.values(), key=lambda x: x["ultima_vez"], reverse=True)


def verify_chain(db: Session, tenant_id: UUID) -> dict[str, Any]:
    prev = GENESIS
    checked = 0
    stmt = (
        select(AuditEvent)
        .where(AuditEvent.tenant_id == tenant_id)
        .order_by(AuditEvent.seq.asc())
        .execution_options(yield_per=500)
    )
    for event in db.execute(stmt).scalars():
        if event.hash_prev != prev or _digest(prev, event) != event.hash:
            return {"integra": False, "eventos_verificados": checked, "falla_en_seq": event.seq}
        prev = event.hash
        checked += 1
    return {"integra": True, "eventos_verificados": checked, "falla_en_seq": None}


__all__ = [
    "AuditEvent",
    "case_trail",
    "document_trail",
    "list_events",
    "recently_recorded",
    "record",
    "record_by",
    "reviewers_summary",
    "verify_chain",
]
