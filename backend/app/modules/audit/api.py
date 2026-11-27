"""Auditoría: consulta de eventos y trazabilidad por caso y documento."""

from __future__ import annotations

import csv
import io
from collections.abc import Iterator
from datetime import datetime
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.deps import CurrentUser, get_db, require_permission
from app.modules.audit import service
from app.modules.audit.models import AuditEvent
from app.modules.audit.schemas import AuditEventRead, ChainVerification, TrailRead

router = APIRouter(prefix="/audit", tags=["audit"])


@router.get("/events", response_model=list[AuditEventRead])
def list_events(
    caso_id: UUID | None = None,
    documento_id: UUID | None = None,
    actor_id: UUID | None = None,
    accion: str | None = None,
    entidad_tipo: str | None = None,
    desde: datetime | None = None,
    hasta: datetime | None = None,
    limit: int = Query(default=200, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    current: CurrentUser = Depends(require_permission("auditoria", "leer")),
    db: Session = Depends(get_db),
) -> list[AuditEvent]:
    return list(
        service.list_events(
            db,
            current.tenant_id,
            caso_id=caso_id,
            documento_id=documento_id,
            actor_id=actor_id,
            accion=accion,
            entidad_tipo=entidad_tipo,
            desde=desde,
            hasta=hasta,
            limit=limit,
            offset=offset,
        )
    )


@router.get("/cases/{case_id}/trail", response_model=TrailRead)
def case_trail(
    case_id: UUID,
    current: CurrentUser = Depends(require_permission("auditoria", "leer")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    events = service.case_trail(db, current.tenant_id, case_id)
    return {"eventos": events, "actores": service.reviewers_summary(events)}


@router.get("/documents/{document_id}/trail", response_model=TrailRead)
def document_trail(
    document_id: UUID,
    current: CurrentUser = Depends(require_permission("auditoria", "leer")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    events = service.document_trail(db, current.tenant_id, document_id)
    return {"eventos": events, "actores": service.reviewers_summary(events)}


@router.get("/verify", response_model=ChainVerification)
def verify(
    current: CurrentUser = Depends(require_permission("auditoria", "leer")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return service.verify_chain(db, current.tenant_id)


@router.get("/events.csv")
def export_events(
    caso_id: UUID | None = None,
    documento_id: UUID | None = None,
    desde: datetime | None = None,
    hasta: datetime | None = None,
    current: CurrentUser = Depends(require_permission("auditoria", "exportar")),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    events = service.list_events(
        db,
        current.tenant_id,
        caso_id=caso_id,
        documento_id=documento_id,
        desde=desde,
        hasta=hasta,
        limit=50_000,
    )

    def _rows() -> Iterator[str]:
        buf = io.StringIO()
        writer = csv.writer(buf)
        buf.write("﻿")
        writer.writerow(
            [
                "seq",
                "fecha",
                "actor",
                "accion",
                "entidad",
                "caso_id",
                "documento_id",
                "descripcion",
                "ip",
                "request_id",
                "hash",
            ]
        )
        for e in events:
            writer.writerow(
                [
                    e.seq,
                    e.created_at.isoformat(),
                    e.actor_nombre,
                    e.accion,
                    e.entidad_tipo,
                    e.caso_id or "",
                    e.documento_id or "",
                    e.descripcion,
                    e.ip or "",
                    e.request_id or "",
                    e.hash,
                ]
            )
            yield buf.getvalue()
            buf.seek(0)
            buf.truncate(0)
        yield buf.getvalue()

    service.record(
        db,
        tenant_id=current.tenant_id,
        actor_id=current.id,
        actor_nombre=current.full_name,
        accion="auditoria.exportada",
        entidad_tipo="auditoria",
        caso_id=caso_id,
        documento_id=documento_id,
        descripcion=f"Exportó {len(events)} eventos de auditoría",
    )
    db.commit()
    return StreamingResponse(
        _rows(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="auditoria.csv"'},
    )
