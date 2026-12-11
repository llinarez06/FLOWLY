"""Reportes personalizados y dashboard estratégico/operativo."""

from __future__ import annotations

import csv
import io
from collections.abc import Iterator
from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.csv_security import sanitize_csv_cell
from app.core.deps import CurrentUser, get_db, require_permission
from app.core.exporters import ExportSheet, build_tabular_pdf, build_xlsx, safe_filename
from app.modules.reports import service
from app.modules.reports.builder import OPERATORS, field_catalog
from app.modules.reports.dashboard import dashboard
from app.modules.reports.models import ReportDefinition
from app.modules.reports.schemas import (
    FieldCatalog,
    ReportDefinitionRead,
    ReportDefinitionWrite,
    ReportResult,
    ReportRun,
)

router = APIRouter(prefix="/reports", tags=["reports"])


@router.get("/dashboard")
def get_dashboard(
    dias: int = Query(default=30, ge=7, le=365),
    current: CurrentUser = Depends(require_permission("reportes", "leer")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return dashboard(db, current.tenant_id, dias=dias)


@router.get("/fields", response_model=FieldCatalog)
def get_fields(
    fuente: str,
    definicion_caso_id: UUID | None = None,
    current: CurrentUser = Depends(require_permission("reportes", "leer")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    campos = field_catalog(db, current.tenant_id, fuente, definicion_caso_id)
    return {
        "campos": [
            {"id": f.id, "etiqueta": f.etiqueta, "tipo": f.tipo, "grupo": f.grupo} for f in campos
        ],
        "operadores": {k: list(v) for k, v in OPERATORS.items()},
    }


@router.post("/run", response_model=ReportResult)
def run(
    payload: ReportRun,
    current: CurrentUser = Depends(require_permission("reportes", "leer")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return service.execute(
        db,
        current,
        fuente=payload.fuente,
        definicion_caso_id=payload.definicion_caso_id,
        config=payload.config.model_dump(mode="json", exclude_none=True),
    )


def _csv(result: dict[str, Any], filename: str) -> StreamingResponse:
    def _stream() -> Iterator[str]:
        buf = io.StringIO()
        writer = csv.writer(buf, delimiter=";")
        buf.write("\ufeff")  # BOM para que Excel abra UTF-8 correctamente
        writer.writerow([sanitize_csv_cell(c["etiqueta"]) for c in result["columnas"]])
        yield buf.getvalue()
        buf.seek(0)
        buf.truncate(0)
        for row in result["filas"]:
            writer.writerow([sanitize_csv_cell(v) for v in row])
            yield buf.getvalue()
            buf.seek(0)
            buf.truncate(0)

    safe = "".join(ch for ch in filename if ch.isalnum() or ch in "-_ ").strip() or "reporte"
    return StreamingResponse(
        _stream(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{safe}.csv"'},
    )


@router.post("/export")
def export(
    payload: ReportRun,
    nombre: str | None = None,
    formato: Literal["csv", "xlsx", "pdf"] = Query(default="csv"),
    current: CurrentUser = Depends(require_permission("reportes", "exportar")),
    db: Session = Depends(get_db),
) -> Response:
    result = service.execute(
        db,
        current,
        fuente=payload.fuente,
        definicion_caso_id=payload.definicion_caso_id,
        config=payload.config.model_dump(mode="json", exclude_none=True),
        exportar=True,
        nombre=nombre,
    )
    base_name = nombre or f"reporte_{payload.fuente}"
    if formato == "csv":
        return _csv(result, base_name)
    sheet = ExportSheet(
        name=base_name[:31] or "Reporte",
        subtitle=f"{result['total']} registro(s) · Fuente: {payload.fuente}",
        headers=[str(c["etiqueta"]) for c in result["columnas"]],
        rows=result["filas"],
    )
    if formato == "xlsx":
        data = build_xlsx([sheet], title=f"Flowly · {base_name}")
        fname = safe_filename(base_name, "xlsx")
        return Response(
            content=data,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="{fname}"'},
        )
    data = build_tabular_pdf(
        f"Reporte · {base_name}",
        f"Fuente: {payload.fuente} · {result['total']} registro(s)",
        [sheet],
        landscape=True,
    )
    fname_pdf = safe_filename(base_name, "pdf")
    return Response(
        content=data,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{fname_pdf}"'},
    )


@router.get("/definitions", response_model=list[ReportDefinitionRead])
def list_definitions(
    current: CurrentUser = Depends(require_permission("reportes", "leer")),
    db: Session = Depends(get_db),
) -> list[ReportDefinition]:
    return list(service.list_reports(db, current.tenant_id))


@router.post(
    "/definitions", response_model=ReportDefinitionRead, status_code=status.HTTP_201_CREATED
)
def create_definition(
    payload: ReportDefinitionWrite,
    current: CurrentUser = Depends(require_permission("reportes", "crear_definicion")),
    db: Session = Depends(get_db),
) -> ReportDefinition:
    return service.save(db, current, payload)


@router.put("/definitions/{report_id}", response_model=ReportDefinitionRead)
def update_definition(
    report_id: UUID,
    payload: ReportDefinitionWrite,
    current: CurrentUser = Depends(require_permission("reportes", "crear_definicion")),
    db: Session = Depends(get_db),
) -> ReportDefinition:
    report = service.get_or_404(db, current.tenant_id, report_id)
    return service.save(db, current, payload, report)


@router.delete("/definitions/{report_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_definition(
    report_id: UUID,
    current: CurrentUser = Depends(require_permission("reportes", "crear_definicion")),
    db: Session = Depends(get_db),
) -> None:
    service.delete(db, current, service.get_or_404(db, current.tenant_id, report_id))
