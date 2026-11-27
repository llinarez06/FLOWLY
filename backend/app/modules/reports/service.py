"""Reportes guardados: CRUD y ejecución con auditoría de exportaciones."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.deps import CurrentUser
from app.modules.audit import service as audit
from app.modules.reports.builder import run_report
from app.modules.reports.models import ReportDefinition
from app.modules.reports.schemas import ReportDefinitionWrite


def list_reports(db: Session, tenant_id: UUID) -> Sequence[ReportDefinition]:
    return (
        db.execute(
            select(ReportDefinition)
            .where(ReportDefinition.tenant_id == tenant_id)
            .order_by(ReportDefinition.nombre)
        )
        .scalars()
        .all()
    )


def get_or_404(db: Session, tenant_id: UUID, report_id: UUID) -> ReportDefinition:
    report = db.execute(
        select(ReportDefinition).where(
            ReportDefinition.id == report_id, ReportDefinition.tenant_id == tenant_id
        )
    ).scalar_one_or_none()
    if report is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Reporte no encontrado")
    return report


def _check_name(db: Session, tenant_id: UUID, nombre: str, exclude: UUID | None) -> None:
    stmt = select(ReportDefinition.id).where(
        ReportDefinition.tenant_id == tenant_id,
        func.lower(ReportDefinition.nombre) == nombre.lower(),
    )
    if exclude:
        stmt = stmt.where(ReportDefinition.id != exclude)
    if db.execute(stmt).first():
        raise HTTPException(status.HTTP_409_CONFLICT, detail="Ya existe un reporte con ese nombre")


def save(
    db: Session,
    actor: CurrentUser,
    payload: ReportDefinitionWrite,
    report: ReportDefinition | None = None,
) -> ReportDefinition:
    config = payload.config.model_dump(mode="json", exclude_none=True)
    # Valida que la configuración ejecute antes de guardarla.
    run_report(
        db,
        actor.tenant_id,
        fuente=payload.fuente,
        definicion_caso_id=payload.definicion_caso_id,
        config=config,
        max_rows=1,
    )
    _check_name(db, actor.tenant_id, payload.nombre, report.id if report else None)
    if report is None:
        report = ReportDefinition(tenant_id=actor.tenant_id, creado_por=actor.id)
        db.add(report)
    report.nombre = payload.nombre
    report.descripcion = payload.descripcion
    report.fuente = payload.fuente
    report.definicion_caso_id = payload.definicion_caso_id
    report.config = config
    db.flush()
    audit.record_by(
        db,
        actor,
        "reporte.guardado",
        "reporte",
        entidad_id=report.id,
        descripcion=f"Guardó el reporte «{report.nombre}»",
    )
    db.commit()
    return report


def delete(db: Session, actor: CurrentUser, report: ReportDefinition) -> None:
    audit.record_by(
        db,
        actor,
        "reporte.eliminado",
        "reporte",
        entidad_id=report.id,
        descripcion=f"Eliminó el reporte «{report.nombre}»",
    )
    db.delete(report)
    db.commit()


def execute(
    db: Session,
    actor: CurrentUser,
    *,
    fuente: str,
    definicion_caso_id: UUID | None,
    config: dict[str, Any],
    exportar: bool = False,
    nombre: str | None = None,
) -> dict[str, Any]:
    result = run_report(
        db, actor.tenant_id, fuente=fuente, definicion_caso_id=definicion_caso_id, config=config
    )
    if exportar:
        audit.record_by(
            db,
            actor,
            "reporte.exportado",
            "reporte",
            descripcion=f"Exportó «{nombre or fuente}» ({result['total']} filas)",
            detalles={"fuente": fuente, "config": config},
        )
        db.commit()
    return result
