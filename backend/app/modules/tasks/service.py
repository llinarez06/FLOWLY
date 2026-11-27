"""Bandeja de tareas: creación, asignación, toma, reasignación y cierre.

Reglas:
- Una tarea se asigna a un usuario o a un rol. Las de rol forman una *cola*:
  cualquier usuario con ese rol puede tomarla (``claim``).
- Solo el responsable (o un super_admin) puede completarla. Si la tarea está
  en la cola del rol del usuario, completarla la toma automáticamente.
- Las tareas de revisión de documento cambian el estado del documento.
- Las tareas de un workflow se cierran a través de ``workflows.service``.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.orm import Session

from app.core.deps import CurrentUser
from app.modules.audit import service as audit
from app.modules.cases import service as cases
from app.modules.documents import service as documents
from app.modules.rbac import service as rbac
from app.modules.tasks.models import OPEN_STATES, Task
from app.modules.users import service as users

PRIORITIES = ("baja", "media", "alta", "critica")

REVIEW_ACTIONS: list[dict[str, Any]] = [
    {
        "key": "aprobar",
        "etiqueta": "Aprobar",
        "resultado": "aprobado",
        "requiere_comentario": False,
    },
    {
        "key": "rechazar",
        "etiqueta": "Rechazar",
        "resultado": "rechazado",
        "requiere_comentario": True,
    },
]
MANUAL_ACTIONS: list[dict[str, Any]] = [
    {"key": "completar", "etiqueta": "Completar", "resultado": None, "requiere_comentario": False}
]


def _not_found() -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, detail="Tarea no encontrada")


def get_task_or_404(db: Session, tenant_id: UUID, task_id: UUID) -> Task:
    task = (
        db.execute(select(Task).where(Task.id == task_id, Task.tenant_id == tenant_id))
        .unique()
        .scalar_one_or_none()
    )
    if task is None:
        raise _not_found()
    return task


def validate_assignee(
    db: Session, tenant_id: UUID, usuario_id: UUID | None, rol_id: UUID | None
) -> None:
    if usuario_id is None and rol_id is None:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, detail="Asigne la tarea a un usuario o a un rol"
        )
    if usuario_id is not None:
        user = users.get_user(db, tenant_id, usuario_id)
        if user is None or not user.active:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="Usuario asignado inválido")
    if rol_id is not None:
        role = rbac.get_role(db, rol_id)
        if role is None or role.tenant_id != tenant_id:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="Rol asignado inválido")


def create_task(
    db: Session,
    *,
    tenant_id: UUID,
    tipo: str,
    titulo: str,
    actor: CurrentUser | None,
    descripcion: str | None = None,
    caso_id: UUID | None = None,
    documento_id: UUID | None = None,
    instancia_id: UUID | None = None,
    paso_key: str | None = None,
    asignado_usuario_id: UUID | None = None,
    asignado_rol_id: UUID | None = None,
    prioridad: str = "media",
    vence_en: datetime | None = None,
    sla_horas: int | None = None,
    acciones: list[dict[str, Any]] | None = None,
) -> Task:
    """Crea la tarea y su evento de auditoría. No hace commit."""
    if prioridad not in PRIORITIES:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="Prioridad inválida")
    validate_assignee(db, tenant_id, asignado_usuario_id, asignado_rol_id)
    if vence_en is None and sla_horas:
        vence_en = datetime.now(UTC) + timedelta(hours=sla_horas)
    task = Task(
        tenant_id=tenant_id,
        tipo=tipo,
        titulo=titulo[:256],
        descripcion=descripcion,
        caso_id=caso_id,
        documento_id=documento_id,
        instancia_id=instancia_id,
        paso_key=paso_key,
        asignado_usuario_id=asignado_usuario_id,
        asignado_rol_id=asignado_rol_id,
        prioridad=prioridad,
        vence_en=vence_en,
        acciones=acciones or MANUAL_ACTIONS,
        estado="pendiente",
        creada_por=actor.id if actor else None,
    )
    db.add(task)
    db.flush()
    db.refresh(task)
    destino = (
        task.asignado_usuario.full_name
        if task.asignado_usuario
        else f"cola del rol {task.asignado_rol.name}"
        if task.asignado_rol
        else "—"
    )
    audit.record(
        db,
        tenant_id=tenant_id,
        actor_id=actor.id if actor else None,
        actor_nombre=actor.full_name if actor else "Sistema",
        accion="tarea.creada",
        entidad_tipo="tarea",
        entidad_id=task.id,
        caso_id=caso_id,
        documento_id=documento_id,
        tarea_id=task.id,
        descripcion=f"Tarea «{task.titulo}» asignada a {destino}",
        detalles={
            "tipo": tipo,
            "prioridad": prioridad,
            "vence_en": vence_en,
            "usuario_id": asignado_usuario_id,
            "rol_id": asignado_rol_id,
            "paso": paso_key,
        },
    )
    return task


def create_review_task(
    db: Session,
    *,
    actor: CurrentUser,
    documento_id: UUID,
    asignado_usuario_id: UUID | None,
    asignado_rol_id: UUID | None,
    prioridad: str,
    vence_en: datetime | None,
    instrucciones: str | None,
) -> Task:
    document = documents.get_document_or_404(db, actor.tenant_id, documento_id)
    open_review = db.execute(
        select(Task.id).where(
            Task.tenant_id == actor.tenant_id,
            Task.documento_id == documento_id,
            Task.tipo == "revision_documento",
            Task.estado.in_(OPEN_STATES),
        )
    ).first()
    if open_review is not None:
        raise HTTPException(
            status.HTTP_409_CONFLICT, detail="El documento ya tiene una revisión abierta"
        )
    task = create_task(
        db,
        tenant_id=actor.tenant_id,
        tipo="revision_documento",
        titulo=f"Revisar «{document.nombre}» · {document.caso_codigo}",
        descripcion=instrucciones,
        actor=actor,
        caso_id=document.caso_id,
        documento_id=document.id,
        asignado_usuario_id=asignado_usuario_id,
        asignado_rol_id=asignado_rol_id,
        prioridad=prioridad,
        vence_en=vence_en,
        acciones=REVIEW_ACTIONS,
    )
    documents.set_review_state(db, document, "en_revision", actor, tarea_id=task.id)
    db.commit()
    return get_task_or_404(db, actor.tenant_id, task.id)


def create_manual_task(
    db: Session,
    *,
    actor: CurrentUser,
    titulo: str,
    descripcion: str | None,
    caso_id: UUID | None,
    asignado_usuario_id: UUID | None,
    asignado_rol_id: UUID | None,
    prioridad: str,
    vence_en: datetime | None,
) -> Task:
    if caso_id is not None:
        cases.get_case_or_404(db, actor.tenant_id, caso_id)
    task = create_task(
        db,
        tenant_id=actor.tenant_id,
        tipo="manual",
        titulo=titulo,
        descripcion=descripcion,
        actor=actor,
        caso_id=caso_id,
        asignado_usuario_id=asignado_usuario_id,
        asignado_rol_id=asignado_rol_id,
        prioridad=prioridad,
        vence_en=vence_en,
    )
    db.commit()
    return get_task_or_404(db, actor.tenant_id, task.id)


def _inbox_filter(actor: CurrentUser) -> Any:
    mine = Task.asignado_usuario_id == actor.id
    if not actor.role_ids:
        return mine
    queue = and_(Task.asignado_usuario_id.is_(None), Task.asignado_rol_id.in_(actor.role_ids))
    return or_(mine, queue)


def list_tasks(
    db: Session,
    actor: CurrentUser,
    *,
    alcance: str = "bandeja",
    estado: str | None = None,
    caso_id: UUID | None = None,
    documento_id: UUID | None = None,
    can_see_all: bool = False,
    limit: int = 300,
) -> Sequence[Task]:
    stmt = select(Task).where(Task.tenant_id == actor.tenant_id)
    if alcance == "bandeja":
        stmt = stmt.where(_inbox_filter(actor), Task.estado.in_(OPEN_STATES))
    elif alcance == "mias":
        stmt = stmt.where(Task.asignado_usuario_id == actor.id, Task.estado.in_(OPEN_STATES))
    elif alcance == "cola":
        if not actor.role_ids:
            return []
        stmt = stmt.where(
            Task.asignado_usuario_id.is_(None),
            Task.asignado_rol_id.in_(actor.role_ids),
            Task.estado.in_(OPEN_STATES),
        )
    elif alcance == "creadas":
        stmt = stmt.where(Task.creada_por == actor.id)
    elif alcance == "historial":
        stmt = stmt.where(Task.completada_por == actor.id)
    elif alcance == "todas":
        if not can_see_all:
            raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Falta permiso: tareas.reasignar")
    else:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="Alcance inválido")
    if estado:
        stmt = stmt.where(Task.estado == estado)
    if caso_id:
        stmt = stmt.where(Task.caso_id == caso_id)
    if documento_id:
        stmt = stmt.where(Task.documento_id == documento_id)
    priority_order = case({p: i for i, p in enumerate(reversed(PRIORITIES))}, value=Task.prioridad)
    stmt = stmt.order_by(
        Task.estado.in_(OPEN_STATES).desc(),
        priority_order.asc(),
        Task.vence_en.asc().nulls_last(),
        Task.created_at.desc(),
    ).limit(limit)
    return db.execute(stmt).unique().scalars().all()


def inbox_summary(db: Session, actor: CurrentUser) -> dict[str, int]:
    now = datetime.now(UTC)
    base = select(func.count(Task.id)).where(
        Task.tenant_id == actor.tenant_id, Task.estado.in_(OPEN_STATES)
    )
    mias = db.execute(base.where(Task.asignado_usuario_id == actor.id)).scalar_one()
    cola = 0
    if actor.role_ids:
        cola = db.execute(
            base.where(Task.asignado_usuario_id.is_(None), Task.asignado_rol_id.in_(actor.role_ids))
        ).scalar_one()
    vencidas = db.execute(base.where(_inbox_filter(actor), Task.vence_en < now)).scalar_one()
    hoy = db.execute(
        base.where(
            _inbox_filter(actor), Task.vence_en >= now, Task.vence_en < now + timedelta(days=1)
        )
    ).scalar_one()
    return {"mias": mias, "cola": cola, "vencidas": vencidas, "vencen_hoy": hoy}


def _can_act(task: Task, actor: CurrentUser) -> bool:
    if actor.is_super_admin:
        return True
    if task.asignado_usuario_id == actor.id:
        return True
    return task.asignado_usuario_id is None and task.asignado_rol_id in actor.role_ids


def _ensure_open(task: Task) -> None:
    if task.estado not in OPEN_STATES:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="La tarea ya está cerrada")


def claim(db: Session, task: Task, actor: CurrentUser) -> Task:
    _ensure_open(task)
    if task.asignado_usuario_id == actor.id:
        return task
    if not _can_act(task, actor):
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="La tarea no está en su bandeja")
    task.asignado_usuario_id = actor.id
    task.estado = "en_progreso"
    task.tomada_por = actor.id
    task.tomada_at = datetime.now(UTC)
    audit.record_by(
        db,
        actor,
        "tarea.tomada",
        "tarea",
        entidad_id=task.id,
        caso_id=task.caso_id,
        documento_id=task.documento_id,
        tarea_id=task.id,
        descripcion=f"Tomó la tarea «{task.titulo}»",
    )
    db.commit()
    return get_task_or_404(db, actor.tenant_id, task.id)


def release(db: Session, task: Task, actor: CurrentUser) -> Task:
    _ensure_open(task)
    if task.asignado_rol_id is None:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, detail="Solo se liberan tareas que vienen de una cola"
        )
    if task.asignado_usuario_id != actor.id and not actor.is_super_admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="La tarea no está tomada por usted")
    task.asignado_usuario_id = None
    task.estado = "pendiente"
    audit.record_by(
        db,
        actor,
        "tarea.liberada",
        "tarea",
        entidad_id=task.id,
        caso_id=task.caso_id,
        documento_id=task.documento_id,
        tarea_id=task.id,
        descripcion=f"Devolvió a la cola la tarea «{task.titulo}»",
    )
    db.commit()
    return get_task_or_404(db, actor.tenant_id, task.id)


def reassign(
    db: Session,
    task: Task,
    actor: CurrentUser,
    *,
    usuario_id: UUID | None,
    rol_id: UUID | None,
    motivo: str | None,
) -> Task:
    _ensure_open(task)
    validate_assignee(db, actor.tenant_id, usuario_id, rol_id)
    antes = {"usuario": task.asignado_usuario_nombre, "rol": task.asignado_rol_nombre}
    task.asignado_usuario_id = usuario_id
    task.asignado_rol_id = rol_id
    task.estado = "pendiente"
    db.flush()
    db.refresh(task)
    audit.record_by(
        db,
        actor,
        "tarea.reasignada",
        "tarea",
        entidad_id=task.id,
        caso_id=task.caso_id,
        documento_id=task.documento_id,
        tarea_id=task.id,
        descripcion=f"Reasignó «{task.titulo}»",
        detalles={
            "antes": antes,
            "despues": {"usuario": task.asignado_usuario_nombre, "rol": task.asignado_rol_nombre},
            "motivo": motivo,
        },
    )
    db.commit()
    return get_task_or_404(db, actor.tenant_id, task.id)


def resolve_action(task: Task, action_key: str, comentario: str | None) -> dict[str, Any]:
    for accion in task.acciones:
        if accion.get("key") == action_key:
            if accion.get("requiere_comentario") and not (comentario or "").strip():
                raise HTTPException(
                    status.HTTP_400_BAD_REQUEST,
                    detail=f"La acción «{accion.get('etiqueta')}» requiere un comentario",
                )
            return accion
    raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=f"Acción inválida: {action_key}")


def close_task(
    db: Session, task: Task, actor: CurrentUser, action_key: str, comentario: str | None
) -> dict[str, Any]:
    """Cierra la tarea (sin commit). Devuelve la acción aplicada."""
    _ensure_open(task)
    if not _can_act(task, actor):
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="La tarea no está en su bandeja")
    accion = resolve_action(task, action_key, comentario)
    now = datetime.now(UTC)
    if task.asignado_usuario_id is None:
        task.asignado_usuario_id = actor.id
        task.tomada_por, task.tomada_at = actor.id, now
    task.estado = "completada"
    task.resultado = action_key
    task.comentario = comentario
    task.completada_por = actor.id
    task.completada_at = now
    audit.record_by(
        db,
        actor,
        "tarea.completada",
        "tarea",
        entidad_id=task.id,
        caso_id=task.caso_id,
        documento_id=task.documento_id,
        tarea_id=task.id,
        descripcion=f"{accion.get('etiqueta', action_key)}: «{task.titulo}»",
        detalles={
            "accion": action_key,
            "comentario": comentario,
            "a_tiempo": task.vence_en is None or now <= task.vence_en,
        },
    )
    if task.tipo == "revision_documento" and task.documento is not None and accion.get("resultado"):
        documents.set_review_state(
            db, task.documento, accion["resultado"], actor, comentario=comentario, tarea_id=task.id
        )
    return accion


def complete(
    db: Session, task: Task, actor: CurrentUser, action_key: str, comentario: str | None
) -> Task:
    close_task(db, task, actor, action_key, comentario)
    db.commit()
    return get_task_or_404(db, actor.tenant_id, task.id)


def cancel_open_tasks_for_instance(db: Session, instancia_id: UUID) -> None:
    for task in (
        db.execute(
            select(Task).where(Task.instancia_id == instancia_id, Task.estado.in_(OPEN_STATES))
        )
        .unique()
        .scalars()
    ):
        task.estado = "cancelada"


def assignees(db: Session, tenant_id: UUID) -> dict[str, list[dict[str, Any]]]:
    return {
        "usuarios": [
            {"id": u.id, "nombre": u.full_name, "email": u.email}
            for u in users.list_users(db, tenant_id)
            if u.active
        ],
        "roles": [{"id": r.id, "nombre": r.name} for r in rbac.list_roles(db, tenant_id)],
    }
