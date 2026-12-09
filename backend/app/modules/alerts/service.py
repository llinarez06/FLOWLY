"""Documentos vencidos o por vencer, agrupados por nivel de urgencia."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import and_, exists, func, select
from sqlalchemy.orm import Session, joinedload

from app.modules.documents.models import Document
from app.modules.tasks.models import OPEN_STATES, Task


def level_for(days_left: int) -> str:
    if days_left < 0:
        return "vencido"
    if days_left <= 7:
        return "critico"
    if days_left <= 15:
        return "proximo"
    if days_left <= 30:
        return "aviso"
    return "vigente"


def expiring(
    db: Session,
    tenant_id: UUID,
    *,
    dias: int = 30,
    incluir_vencidos: bool = True,
    caso_id: UUID | None = None,
    today: date | None = None,
    limit: int = 500,
    offset: int = 0,
) -> dict[str, Any]:
    ref = today or date.today()
    limit_date = ref + timedelta(days=dias)
    open_review = exists().where(
        and_(
            Task.documento_id == Document.id,
            Task.tenant_id == tenant_id,
            Task.estado.in_(OPEN_STATES),
        )
    )
    stmt = (
        select(Document, open_review.label("tiene_tarea"))
        .where(
            Document.tenant_id == tenant_id,
            Document.fecha_vencimiento.is_not(None),
            Document.fecha_vencimiento <= limit_date,
        )
        .options(joinedload(Document.caso), joinedload(Document.categoria))
        .order_by(Document.fecha_vencimiento.asc())
        .offset(offset)
        .limit(limit)
    )
    if not incluir_vencidos:
        stmt = stmt.where(Document.fecha_vencimiento >= ref)
    if caso_id:
        stmt = stmt.where(Document.caso_id == caso_id)

    items: list[dict[str, Any]] = []
    resumen = {"vencido": 0, "critico": 0, "proximo": 0, "aviso": 0, "vigente": 0}
    for document, tiene_tarea in db.execute(stmt).unique().all():
        assert document.fecha_vencimiento is not None
        left = (document.fecha_vencimiento - ref).days
        nivel = level_for(left)
        resumen[nivel] = resumen.get(nivel, 0) + 1
        items.append(
            {
                "documento_id": document.id,
                "documento_nombre": document.nombre,
                "file_name": document.file_name,
                "mime_type": document.mime_type,
                "version": document.version,
                "categoria_nombre": document.categoria_nombre,
                "caso_id": document.caso_id,
                "caso_codigo": document.caso_codigo,
                "caso_nombre": document.caso.nombre if document.caso else "",
                "fecha_vencimiento": document.fecha_vencimiento,
                "vencimiento_origen": document.vencimiento_origen,
                "dias_restantes": left,
                "nivel": nivel,
                "estado_revision": document.estado_revision,
                "ocr_tipo": document.ocr_tipo,
                "numero_documento": (document.ocr_datos or {}).get("numero"),
                "tiene_tarea_abierta": bool(tiene_tarea),
            }
        )
    sin_fecha = db.execute(
        select(func.count(Document.id)).where(
            Document.tenant_id == tenant_id, Document.fecha_vencimiento.is_(None)
        )
    ).scalar_one()
    return {
        "fecha_referencia": ref,
        "dias": dias,
        "resumen": resumen,
        "total": len(items),
        "documentos_sin_fecha": sin_fecha,
        "items": items,
    }
