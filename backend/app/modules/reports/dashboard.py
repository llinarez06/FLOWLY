"""Indicadores del dashboard estratégico y operativo (datos reales del tenant)."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import Date, and_, case, cast, distinct, func, or_, select
from sqlalchemy.orm import Session

from app.modules.audit.models import AuditEvent
from app.modules.cases.models import Case
from app.modules.documents.models import Document
from app.modules.rbac.models import Role
from app.modules.tasks.models import OPEN_STATES, Task
from app.modules.taxonomy.models import CaseCategory, CaseDefinition
from app.modules.users.models import User
from app.modules.workflows.models import WorkflowInstance


def _pct(part: int | float, total: int | float) -> float:
    return round(100.0 * part / total, 1) if total else 0.0


def strategic(db: Session, tenant_id: UUID, today: date) -> dict[str, Any]:
    cases_total, cases_active = db.execute(
        select(func.count(Case.id), func.count(Case.id).filter(Case.activa.is_(True))).where(
            Case.tenant_id == tenant_id
        )
    ).one()
    no_vencido = or_(
        Document.fecha_vencimiento.is_(None),
        Document.fecha_vencimiento > today + timedelta(days=30),
    )
    docs = db.execute(
        select(
            func.count(Document.id),
            func.count(Document.id).filter(Document.estado_revision == "aprobado"),
            func.count(Document.id).filter(Document.estado_revision == "rechazado"),
            func.count(Document.id).filter(Document.estado_revision == "en_revision"),
            func.count(Document.id).filter(Document.fecha_vencimiento < today),
            func.count(Document.id).filter(
                and_(
                    Document.fecha_vencimiento >= today,
                    Document.fecha_vencimiento <= today + timedelta(days=30),
                )
            ),
            func.count(Document.id).filter(
                and_(no_vencido, Document.estado_revision == "aprobado")
            ),
            func.count(Document.id).filter(
                and_(no_vencido, Document.estado_revision != "aprobado")
            ),
            func.coalesce(func.sum(Document.size_bytes), 0),
        ).where(Document.tenant_id == tenant_id)
    ).one()
    (
        total_docs,
        aprobados,
        rechazados,
        en_revision,
        vencidos,
        por_vencer,
        vigentes,
        en_tramite,
        bytes_total,
    ) = docs

    # Completitud: categorías de la definición con al menos un documento en el caso.
    cats_per_def = (
        select(CaseCategory.definicion_id, func.count(CaseCategory.id).label("n"))
        .where(CaseCategory.tenant_id == tenant_id)
        .group_by(CaseCategory.definicion_id)
        .subquery()
    )
    covered = (
        select(Document.caso_id, func.count(distinct(Document.categoria_id)).label("n"))
        .where(Document.tenant_id == tenant_id)
        .group_by(Document.caso_id)
        .subquery()
    )
    rows = db.execute(
        select(
            CaseDefinition.nombre,
            func.count(Case.id),
            func.count(Case.id).filter(
                func.coalesce(covered.c.n, 0) >= func.coalesce(cats_per_def.c.n, 0)
            ),
            func.avg(
                case(
                    (func.coalesce(cats_per_def.c.n, 0) == 0, 100.0),
                    else_=100.0 * func.coalesce(covered.c.n, 0) / cats_per_def.c.n,
                )
            ),
        )
        .select_from(Case)
        .join(CaseDefinition, CaseDefinition.id == Case.definicion_id)
        .outerjoin(cats_per_def, cats_per_def.c.definicion_id == Case.definicion_id)
        .outerjoin(covered, covered.c.caso_id == Case.id)
        .where(Case.tenant_id == tenant_id, Case.activa.is_(True))
        .group_by(CaseDefinition.nombre)
        .order_by(CaseDefinition.nombre)
    ).all()
    completitud = [
        {
            "definicion": nombre,
            "expedientes": n,
            "completos": completos,
            "pct_completos": _pct(completos, n),
            "completitud_media": round(float(media or 0), 1),
        }
        for nombre, n, completos, media in rows
    ]
    completos_total = sum(r["completos"] for r in completitud)

    six_months = (today.replace(day=1) - timedelta(days=150)).replace(day=1)
    month = func.date_trunc("month", Document.created_at)
    growth_rows = db.execute(
        select(cast(month, Date), func.count(Document.id))
        .where(Document.tenant_id == tenant_id, Document.created_at >= six_months)
        .group_by(month)
        .order_by(month)
    ).all()
    growth_map = dict(growth_rows)
    crecimiento = []
    cursor = six_months
    for _ in range(6):
        crecimiento.append({"mes": cursor.isoformat(), "documentos": growth_map.get(cursor, 0)})
        cursor = (cursor + timedelta(days=32)).replace(day=1)

    return {
        "expedientes_total": cases_total,
        "expedientes_activos": cases_active,
        "expedientes_completos": completos_total,
        "pct_expedientes_completos": _pct(completos_total, cases_active),
        "documentos_total": total_docs,
        "documentos_aprobados": aprobados,
        "pct_documentos_aprobados": _pct(aprobados, total_docs),
        "documentos_rechazados": rechazados,
        "documentos_en_revision": en_revision,
        "documentos_pendientes": total_docs - aprobados - rechazados - en_revision,
        "documentos_vencidos": vencidos,
        "documentos_por_vencer_30d": por_vencer,
        "estado_documental": {
            "Vigente": vigentes,
            "Por vencer": por_vencer,
            "Vencido": vencidos,
            "En trámite": en_tramite,
        },
        "almacenamiento_mb": round(int(bytes_total) / (1024 * 1024), 2),
        "completitud_por_definicion": completitud,
        "crecimiento_mensual": crecimiento,
    }


def operational(db: Session, tenant_id: UUID, today: date, dias: int) -> dict[str, Any]:
    now = datetime.now(UTC)
    since = now - timedelta(days=dias)
    open_tasks = and_(Task.tenant_id == tenant_id, Task.estado.in_(OPEN_STATES))
    abiertas, vencidas, sin_asignar = db.execute(
        select(
            func.count(Task.id),
            func.count(Task.id).filter(Task.vence_en < now),
            func.count(Task.id).filter(Task.asignado_usuario_id.is_(None)),
        ).where(open_tasks)
    ).one()
    completadas, a_tiempo, horas_media = db.execute(
        select(
            func.count(Task.id),
            func.count(Task.id).filter(
                (Task.vence_en.is_(None)) | (Task.completada_at <= Task.vence_en)
            ),
            func.avg(func.extract("epoch", Task.completada_at - Task.created_at) / 3600.0),
        ).where(
            Task.tenant_id == tenant_id,
            Task.estado == "completada",
            Task.completada_at >= since,
        )
    ).one()

    carga_rows = db.execute(
        select(
            func.coalesce(User.full_name, "Cola: " + func.coalesce(Role.name, "—")),
            func.count(Task.id),
            func.count(Task.id).filter(Task.vence_en < now),
        )
        .select_from(Task)
        .outerjoin(User, User.id == Task.asignado_usuario_id)
        .outerjoin(Role, Role.id == Task.asignado_rol_id)
        .where(open_tasks)
        .group_by(User.full_name, Role.name)
        .order_by(func.count(Task.id).desc())
        .limit(12)
    ).all()

    prev_since = since - timedelta(days=dias)
    day = cast(func.date_trunc("day", Document.created_at), Date)
    uploads = dict(
        db.execute(
            select(day, func.count(Document.id))
            .where(Document.tenant_id == tenant_id, Document.created_at >= since)
            .group_by(day)
        ).all()
    )
    vday = cast(
        func.date_trunc("day", func.coalesce(Document.revisado_at, Document.updated_at)), Date
    )
    validated_by_day = dict(
        db.execute(
            select(vday, func.count(Document.id))
            .where(
                Document.tenant_id == tenant_id,
                Document.estado_revision == "aprobado",
                func.coalesce(Document.revisado_at, Document.updated_at) >= since,
            )
            .group_by(vday)
        ).all()
    )
    prev_uploads, prev_validated = db.execute(
        select(
            func.count(Document.id),
            func.count(Document.id).filter(Document.estado_revision == "aprobado"),
        ).where(
            Document.tenant_id == tenant_id,
            Document.created_at >= prev_since,
            Document.created_at < since,
        )
    ).one()
    tday = cast(func.date_trunc("day", Task.completada_at), Date)
    done = dict(
        db.execute(
            select(tday, func.count(Task.id))
            .where(
                Task.tenant_id == tenant_id,
                Task.estado == "completada",
                Task.completada_at >= since,
            )
            .group_by(tday)
        ).all()
    )
    serie = []
    for i in range(dias - 1, -1, -1):
        d = today - timedelta(days=i)
        serie.append(
            {
                "fecha": d.isoformat(),
                "cargas": uploads.get(d, 0),
                "validados": validated_by_day.get(d, 0),
                "tareas_completadas": done.get(d, 0),
            }
        )

    recent_events = (
        db.execute(
            select(AuditEvent)
            .where(AuditEvent.tenant_id == tenant_id)
            .order_by(AuditEvent.created_at.desc(), AuditEvent.seq.desc())
            .limit(8)
        )
        .scalars()
        .all()
    )
    actividad_reciente = [
        {
            "id": str(ev.id),
            "accion": ev.accion,
            "entidad_tipo": ev.entidad_tipo,
            "actor_nombre": ev.actor_nombre or "Sistema",
            "descripcion": ev.descripcion or ev.accion,
            "created_at": ev.created_at.isoformat(),
        }
        for ev in recent_events
    ]

    cuellos: list[dict[str, Any]] = []
    for instance in (
        db.execute(
            select(WorkflowInstance).where(
                WorkflowInstance.tenant_id == tenant_id, WorkflowInstance.estado == "en_curso"
            )
        )
        .unique()
        .scalars()
    ):
        cuellos.append(
            {"workflow": instance.workflow_nombre, "paso": instance.paso_actual_nombre or "—"}
        )
    agrupado: dict[tuple[str, str], int] = {}
    for c in cuellos:
        agrupado[(c["workflow"], c["paso"])] = agrupado.get((c["workflow"], c["paso"]), 0) + 1
    procesos = [
        {"workflow": w, "paso": p, "en_curso": n}
        for (w, p), n in sorted(agrupado.items(), key=lambda kv: -kv[1])
    ]
    instancias = dict(
        db.execute(
            select(WorkflowInstance.estado, func.count(WorkflowInstance.id))
            .where(WorkflowInstance.tenant_id == tenant_id)
            .group_by(WorkflowInstance.estado)
        ).all()
    )

    return {
        "dias": dias,
        "tareas_abiertas": abiertas,
        "tareas_vencidas": vencidas,
        "tareas_sin_asignar": sin_asignar,
        "tareas_completadas": completadas,
        "pct_cumplimiento_sla": _pct(a_tiempo, completadas),
        "horas_promedio_resolucion": round(float(horas_media or 0), 1),
        "carga_por_responsable": [
            {"responsable": r, "abiertas": a, "vencidas": v} for r, a, v in carga_rows
        ],
        "actividad_diaria": serie,
        "cargas_periodo_actual": sum(uploads.values()),
        "cargas_periodo_anterior": prev_uploads,
        "validados_periodo_actual": sum(validated_by_day.values()),
        "validados_periodo_anterior": prev_validated,
        "actividad_reciente": actividad_reciente,
        "procesos_por_paso": procesos,
        "procesos": {
            "en_curso": instancias.get("en_curso", 0),
            "completados": instancias.get("completado", 0),
            "cancelados": instancias.get("cancelado", 0),
        },
    }


def dashboard(db: Session, tenant_id: UUID, *, dias: int = 30) -> dict[str, Any]:
    today = datetime.now(UTC).date()
    return {
        "generado_en": datetime.now(UTC),
        "estrategico": strategic(db, tenant_id, today),
        "operativo": operational(db, tenant_id, today, dias),
    }
