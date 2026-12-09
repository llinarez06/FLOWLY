"""Constructor de reportes personalizados sobre la metadata dinámica.

El usuario elige una *fuente* (casos, documentos o tareas), columnas, filtros,
orden y opcionalmente una agrupación con agregado. Todo se traduce a SQL con
SQLAlchemy Core:

- Solo se aceptan campos del catálogo (``field_catalog``); nunca SQL libre.
- Las claves de metadata se validan con ``^[a-z0-9_]{1,64}$`` y se pasan como
  parámetros enlazados (``datos ->> :key``), sin interpolar texto.
- Los valores JSONB se convierten de forma segura según el tipo declarado en
  la taxonomía: si un valor no es numérico/fecha válida queda NULL en lugar de
  romper la consulta.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import (
    Boolean,
    Date,
    Numeric,
    Select,
    String,
    and_,
    case,
    cast,
    func,
    literal,
    or_,
    select,
)
from sqlalchemy.orm import Session, aliased
from sqlalchemy.sql.elements import ColumnElement

from app.modules.cases.models import Case
from app.modules.documents.models import Document
from app.modules.rbac.models import Role
from app.modules.tasks.models import Task
from app.modules.taxonomy.models import CaseCategory, CaseDefinition
from app.modules.users.models import User

KEY_RE = re.compile(r"^[a-z0-9_]{1,64}$")
SOURCES = ("casos", "documentos", "tareas")
MAX_ROWS = 5000

OPERATORS: dict[str, tuple[str, ...]] = {
    "texto": ("eq", "neq", "contains", "starts_with", "in", "empty", "not_empty"),
    "numero": ("eq", "neq", "gt", "gte", "lt", "lte", "between", "empty", "not_empty"),
    "fecha": (
        "eq",
        "gt",
        "gte",
        "lt",
        "lte",
        "between",
        "last_days",
        "next_days",
        "empty",
        "not_empty",
    ),
    "booleano": ("is_true", "is_false"),
}

_NUMERIC_RE = r"^\s*-?[0-9]+(\.[0-9]+)?\s*$"
_DATE_RE = r"^[0-9]{4}-[0-9]{2}-[0-9]{2}"


@dataclass(frozen=True, slots=True)
class FieldSpec:
    id: str
    etiqueta: str
    tipo: str  # texto | numero | fecha | booleano
    grupo: str


def _meta_type(field_type: str) -> str | None:
    return {
        "text": "texto",
        "dictionary": "texto",
        "number": "numero",
        "date": "fecha",
        "datetime": "fecha",
        "checkbox": "booleano",
    }.get(field_type)


BASE_FIELDS: dict[str, list[FieldSpec]] = {
    "casos": [
        FieldSpec("codigo", "Código", "texto", "Expediente"),
        FieldSpec("nombre", "Nombre", "texto", "Expediente"),
        FieldSpec("definicion", "Definición", "texto", "Expediente"),
        FieldSpec("activa", "Activo", "booleano", "Expediente"),
        FieldSpec("documentos", "N.º de documentos", "numero", "Expediente"),
        FieldSpec("created_at", "Fecha de creación", "fecha", "Expediente"),
        FieldSpec("updated_at", "Última actualización", "fecha", "Expediente"),
    ],
    "documentos": [
        FieldSpec("nombre", "Documento", "texto", "Documento"),
        FieldSpec("file_name", "Archivo", "texto", "Documento"),
        FieldSpec("categoria", "Categoría", "texto", "Documento"),
        FieldSpec("estado_revision", "Estado de revisión", "texto", "Documento"),
        FieldSpec("fecha_vencimiento", "Fecha de vencimiento", "fecha", "Documento"),
        FieldSpec("dias_para_vencer", "Días para vencer", "numero", "Documento"),
        FieldSpec("ocr_tipo", "Tipo detectado (OCR)", "texto", "Documento"),
        FieldSpec("size_kb", "Tamaño (KB)", "numero", "Documento"),
        FieldSpec("mime_type", "Tipo de archivo", "texto", "Documento"),
        FieldSpec("cargado_por", "Cargado por", "texto", "Documento"),
        FieldSpec("created_at", "Fecha de carga", "fecha", "Documento"),
        FieldSpec("caso_codigo", "Código del expediente", "texto", "Expediente"),
        FieldSpec("caso_nombre", "Nombre del expediente", "texto", "Expediente"),
        FieldSpec("definicion", "Definición", "texto", "Expediente"),
    ],
    "tareas": [
        FieldSpec("titulo", "Tarea", "texto", "Tarea"),
        FieldSpec("tipo", "Tipo", "texto", "Tarea"),
        FieldSpec("estado", "Estado", "texto", "Tarea"),
        FieldSpec("prioridad", "Prioridad", "texto", "Tarea"),
        FieldSpec("responsable", "Responsable", "texto", "Tarea"),
        FieldSpec("rol", "Cola (rol)", "texto", "Tarea"),
        FieldSpec("resultado", "Resultado", "texto", "Tarea"),
        FieldSpec("vence_en", "Vence", "fecha", "Tarea"),
        FieldSpec("vencida", "Vencida", "booleano", "Tarea"),
        FieldSpec("horas_resolucion", "Horas de resolución", "numero", "Tarea"),
        FieldSpec("created_at", "Creada", "fecha", "Tarea"),
        FieldSpec("completada_at", "Completada", "fecha", "Tarea"),
        FieldSpec("caso_codigo", "Código del expediente", "texto", "Expediente"),
        FieldSpec("caso_nombre", "Nombre del expediente", "texto", "Expediente"),
    ],
}


def _definitions(db: Session, tenant_id: UUID, definicion_id: UUID | None) -> list[CaseDefinition]:
    stmt = select(CaseDefinition).where(CaseDefinition.tenant_id == tenant_id)
    if definicion_id:
        stmt = stmt.where(CaseDefinition.id == definicion_id)
    return list(db.execute(stmt).scalars().all())


def field_catalog(
    db: Session, tenant_id: UUID, fuente: str, definicion_id: UUID | None
) -> list[FieldSpec]:
    if fuente not in SOURCES:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="Fuente inválida")
    fields = list(BASE_FIELDS[fuente])
    seen: set[str] = set()
    defs = _definitions(db, tenant_id, definicion_id)
    single = len(defs) == 1
    if fuente in ("casos", "documentos", "tareas"):
        prefix = "caso.datos." if fuente != "casos" else "datos."
        for definition in defs:
            for f in definition.campos:
                tipo = _meta_type(str(f.get("type")))
                fid = f"{prefix}{f.get('key')}"
                if tipo and KEY_RE.match(str(f.get("key", ""))) and fid not in seen:
                    seen.add(fid)
                    label = f.get("label") or f.get("key")
                    grupo = "Metadata del expediente" + (
                        "" if single else f" · {definition.nombre}"
                    )
                    fields.append(FieldSpec(fid, str(label), tipo, grupo))
    if fuente == "documentos":
        for definition in defs:
            for category in definition.categorias:
                for f in category.campos:
                    tipo = _meta_type(str(f.get("type")))
                    fid = f"datos.{f.get('key')}"
                    if tipo and KEY_RE.match(str(f.get("key", ""))) and fid not in seen:
                        seen.add(fid)
                        fields.append(
                            FieldSpec(
                                fid,
                                str(f.get("label") or f.get("key")),
                                tipo,
                                f"Metadata del documento · {category.nombre}",
                            )
                        )
    return fields


def _json_value(column: Any, key: str, tipo: str) -> ColumnElement[Any]:
    raw: ColumnElement[Any] = column.op("->>")(literal(key, String))
    if tipo == "numero":
        return case((raw.op("~")(_NUMERIC_RE), cast(raw, Numeric)), else_=None)
    if tipo == "fecha":
        return case((raw.op("~")(_DATE_RE), cast(func.left(raw, 10), Date)), else_=None)
    if tipo == "booleano":
        return case((raw.in_(["true", "false"]), cast(raw, Boolean)), else_=None)
    return raw


class _Query:
    """Resuelve ids de campo a expresiones SQL para una fuente."""

    def __init__(self, fuente: str, catalog: list[FieldSpec], today: date) -> None:
        self.fuente = fuente
        self.catalog = {f.id: f for f in catalog}
        self.today = today
        self.case = aliased(Case)
        self.definition = aliased(CaseDefinition)
        if fuente == "casos":
            doc_count = (
                select(func.count(Document.id))
                .where(Document.caso_id == self.case.id)
                .correlate(self.case)
                .scalar_subquery()
            )
            self.base: Select[Any] = (
                select()
                .select_from(self.case)
                .join(self.definition, self.definition.id == self.case.definicion_id)
            )
            self.columns: dict[str, Any] = {
                "codigo": self.case.codigo,
                "nombre": self.case.nombre,
                "definicion": self.definition.nombre,
                "activa": self.case.activa,
                "documentos": doc_count,
                "created_at": self.case.created_at,
                "updated_at": self.case.updated_at,
            }
            self.case_datos = self.case.datos
            self.doc_datos = None
            self.tenant_col = self.case.tenant_id
        elif fuente == "documentos":
            uploader = aliased(User)
            category = aliased(CaseCategory)
            self.base = (
                select()
                .select_from(Document)
                .join(self.case, self.case.id == Document.caso_id)
                .join(self.definition, self.definition.id == self.case.definicion_id)
                .join(category, category.id == Document.categoria_id)
                .outerjoin(uploader, uploader.id == Document.created_by)
            )
            self.columns = {
                "nombre": Document.nombre,
                "file_name": Document.file_name,
                "categoria": category.nombre,
                "estado_revision": Document.estado_revision,
                "fecha_vencimiento": Document.fecha_vencimiento,
                "dias_para_vencer": Document.fecha_vencimiento - literal(today, Date),
                "ocr_tipo": Document.ocr_tipo,
                "size_kb": func.round(Document.size_bytes / 1024.0, 1),
                "mime_type": Document.mime_type,
                "cargado_por": uploader.full_name,
                "created_at": Document.created_at,
                "caso_codigo": self.case.codigo,
                "caso_nombre": self.case.nombre,
                "definicion": self.definition.nombre,
            }
            self.case_datos = self.case.datos
            self.doc_datos = Document.datos
            self.tenant_col = Document.tenant_id
        else:
            responsible = aliased(User)
            role = aliased(Role)
            now = func.now()
            self.base = (
                select()
                .select_from(Task)
                .outerjoin(self.case, self.case.id == Task.caso_id)
                .outerjoin(responsible, responsible.id == Task.asignado_usuario_id)
                .outerjoin(role, role.id == Task.asignado_rol_id)
            )
            self.columns = {
                "titulo": Task.titulo,
                "tipo": Task.tipo,
                "estado": Task.estado,
                "prioridad": Task.prioridad,
                "responsable": responsible.full_name,
                "rol": role.name,
                "resultado": Task.resultado,
                "vence_en": Task.vence_en,
                "vencida": and_(
                    Task.estado.in_(("pendiente", "en_progreso")),
                    Task.vence_en.is_not(None),
                    Task.vence_en < now,
                ),
                "horas_resolucion": func.round(
                    cast(
                        func.extract("epoch", Task.completada_at - Task.created_at) / 3600.0,
                        Numeric,
                    ),
                    1,
                ),
                "created_at": Task.created_at,
                "completada_at": Task.completada_at,
                "caso_codigo": self.case.codigo,
                "caso_nombre": self.case.nombre,
            }
            self.case_datos = self.case.datos
            self.doc_datos = None
            self.tenant_col = Task.tenant_id

    def spec(self, field_id: str) -> FieldSpec:
        spec = self.catalog.get(field_id)
        if spec is None:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST, detail=f"Campo no disponible: {field_id}"
            )
        return spec

    def expr(self, field_id: str) -> ColumnElement[Any]:
        spec = self.spec(field_id)
        if field_id in self.columns:
            column: ColumnElement[Any] = self.columns[field_id]
            return column
        for prefix, source in (("caso.datos.", self.case_datos), ("datos.", None)):
            if field_id.startswith(prefix):
                key = field_id[len(prefix) :]
                if not KEY_RE.match(key):
                    break
                target = source
                if prefix == "datos.":
                    target = self.doc_datos if self.fuente == "documentos" else self.case_datos
                if target is None:
                    break
                return _json_value(target, key, spec.tipo)
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=f"Campo no disponible: {field_id}")


def _coerce(value: Any, tipo: str) -> Any:
    if value is None or value == "":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="El filtro necesita un valor")
    try:
        if tipo == "numero":
            return Decimal(str(value))
        if tipo == "fecha":
            return date.fromisoformat(str(value)[:10])
    except (ValueError, ArithmeticError) as exc:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, detail=f"Valor inválido para {tipo}: {value}"
        ) from exc
    return str(value)


def _condition(q: _Query, filtro: dict[str, Any]) -> ColumnElement[bool]:
    field_id = str(filtro.get("campo", ""))
    op = str(filtro.get("operador", ""))
    spec = q.spec(field_id)
    expr = q.expr(field_id)
    if op not in OPERATORS[spec.tipo]:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            detail=f"Operador «{op}» no válido para «{spec.etiqueta}»",
        )
    value = filtro.get("valor")
    if spec.tipo == "fecha" and op not in ("last_days", "next_days", "empty", "not_empty"):
        expr = cast(expr, Date)
    if op == "empty":
        return or_(expr.is_(None), cast(expr, String) == "")
    if op == "not_empty":
        return and_(expr.is_not(None), cast(expr, String) != "")
    if op == "is_true":
        return expr.is_(True)
    if op == "is_false":
        return or_(expr.is_(False), expr.is_(None))
    if op in ("last_days", "next_days"):
        try:
            n = int(str(value))
        except (TypeError, ValueError) as exc:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST, detail="Indique un número de días"
            ) from exc
        if n < 0 or n > 3650:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                detail="El rango de días debe estar entre 0 y 3650",
            )
        d = cast(expr, Date)
        if op == "last_days":
            return and_(d >= q.today - timedelta(days=n), d <= q.today)
        return and_(d >= q.today, d <= q.today + timedelta(days=n))
    if op == "between":
        if not isinstance(value, list | tuple) or len(value) != 2:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="«Entre» necesita dos valores")
        return and_(expr >= _coerce(value[0], spec.tipo), expr <= _coerce(value[1], spec.tipo))
    if op == "in":
        values = value if isinstance(value, list) else str(value or "").split(",")
        cleaned = [str(v).strip() for v in values if str(v).strip()]
        if not cleaned:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="Indique al menos un valor")
        return expr.in_(cleaned)
    coerced = _coerce(value, spec.tipo)
    if op == "contains":
        return expr.ilike(f"%{_escape_like(str(coerced))}%", escape="\\")
    if op == "starts_with":
        return expr.ilike(f"{_escape_like(str(coerced))}%", escape="\\")
    comparisons: dict[str, ColumnElement[bool]] = {
        "eq": expr == coerced,
        "neq": expr != coerced,
        "gt": expr > coerced,
        "gte": expr >= coerced,
        "lt": expr < coerced,
        "lte": expr <= coerced,
    }
    return comparisons[op]


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _jsonable(value: Any) -> Any:
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, datetime | date):
        return value.isoformat()
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, timedelta):
        return value.days
    return value


AGGREGATES = ("conteo", "suma", "promedio", "minimo", "maximo")


def run_report(
    db: Session,
    tenant_id: UUID,
    *,
    fuente: str,
    definicion_caso_id: UUID | None,
    config: dict[str, Any],
    today: date | None = None,
    max_rows: int = MAX_ROWS,
) -> dict[str, Any]:
    catalog = field_catalog(db, tenant_id, fuente, definicion_caso_id)
    q = _Query(fuente, catalog, today or date.today())
    conditions: list[ColumnElement[bool]] = [q.tenant_col == tenant_id]
    if definicion_caso_id:
        conditions.append(q.case.definicion_id == definicion_caso_id)
    for filtro in config.get("filtros") or []:
        conditions.append(_condition(q, filtro))
    where = and_(*conditions)

    group_by = config.get("agrupar_por")
    if group_by:
        group_spec = q.spec(group_by)
        group_expr = q.expr(group_by)
        agg = config.get("agregacion") or {"tipo": "conteo"}
        agg_type = agg.get("tipo", "conteo")
        if agg_type not in AGGREGATES:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="Agregación inválida")
        if agg_type == "conteo":
            value_expr: ColumnElement[Any] = func.count()
            value_label = "Cantidad"
        else:
            agg_field = agg.get("campo")
            agg_spec = q.spec(str(agg_field))
            if agg_spec.tipo != "numero":
                raise HTTPException(
                    status.HTTP_400_BAD_REQUEST, detail="Solo se agregan campos numéricos"
                )
            fn: Any = {
                "suma": func.sum,
                "promedio": func.avg,
                "minimo": func.min,
                "maximo": func.max,
            }[agg_type]
            value_expr = func.round(cast(fn(q.expr(str(agg_field))), Numeric), 2)
            value_label = f"{agg_type.capitalize()} de {agg_spec.etiqueta}"
        stmt = (
            q.base.add_columns(group_expr.label("grupo"), value_expr.label("valor"))
            .where(where)
            .group_by(group_expr)
            .order_by(value_expr.desc())
            .limit(500)
        )
        rows = db.execute(stmt).all()
        return {
            "modo": "agrupado",
            "columnas": [
                {"id": "grupo", "etiqueta": group_spec.etiqueta, "tipo": group_spec.tipo},
                {"id": "valor", "etiqueta": value_label, "tipo": "numero"},
            ],
            "filas": [
                [_jsonable(r.grupo) if r.grupo is not None else "(vacío)", _jsonable(r.valor)]
                for r in rows
            ],
            "total": len(rows),
            "truncado": False,
        }

    column_ids: list[str] = list(config.get("columnas") or [])
    if not column_ids:
        column_ids = [f.id for f in BASE_FIELDS[fuente][:5]]
    specs = [q.spec(c) for c in column_ids]
    exprs = [q.expr(c).label(f"c{i}") for i, c in enumerate(column_ids)]
    stmt = q.base.add_columns(*exprs).where(where)
    orden = config.get("orden") or {}
    if orden.get("campo"):
        order_expr = q.expr(str(orden["campo"]))
        stmt = stmt.order_by(
            order_expr.desc().nulls_last()
            if orden.get("direccion") == "desc"
            else order_expr.asc().nulls_last()
        )
    total = db.execute(
        select(func.count()).select_from(q.base.add_columns(literal(1)).where(where).subquery())
    ).scalar_one()
    limit = min(int(config.get("limite") or max_rows), max_rows)
    rows = db.execute(stmt.limit(limit)).all()
    return {
        "modo": "detalle",
        "columnas": [{"id": s.id, "etiqueta": s.etiqueta, "tipo": s.tipo} for s in specs],
        "filas": [[_jsonable(v) for v in row] for row in rows],
        "total": total,
        "truncado": total > limit,
    }


__all__ = ["AGGREGATES", "OPERATORS", "SOURCES", "FieldSpec", "field_catalog", "run_report"]
