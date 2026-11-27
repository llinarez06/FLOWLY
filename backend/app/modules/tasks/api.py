"""Bandeja de tareas: asignación de revisiones, toma, reasignación y cierre."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.deps import CurrentUser, get_db, require_permission
from app.modules.rbac.service import has_permission
from app.modules.tasks import service
from app.modules.tasks.models import Task
from app.modules.tasks.schemas import (
    Assignees,
    InboxSummary,
    ManualTaskCreate,
    ReviewTaskCreate,
    TaskComplete,
    TaskRead,
    TaskReassign,
)
from app.modules.workflows import service as workflows

router = APIRouter(prefix="/tasks", tags=["tasks"])


def _can_reassign(db: Session, current: CurrentUser) -> bool:
    return current.is_super_admin or has_permission(db, current.role_ids, "tareas", "reasignar")


@router.get("", response_model=list[TaskRead])
def list_tasks(
    alcance: str = Query(default="bandeja"),
    estado: str | None = None,
    caso_id: UUID | None = None,
    documento_id: UUID | None = None,
    current: CurrentUser = Depends(require_permission("tareas", "leer")),
    db: Session = Depends(get_db),
) -> list[Task]:
    return list(
        service.list_tasks(
            db,
            current,
            alcance=alcance,
            estado=estado,
            caso_id=caso_id,
            documento_id=documento_id,
            can_see_all=_can_reassign(db, current),
        )
    )


@router.get("/summary", response_model=InboxSummary)
def summary(
    current: CurrentUser = Depends(require_permission("tareas", "leer")),
    db: Session = Depends(get_db),
) -> dict[str, int]:
    return service.inbox_summary(db, current)


@router.get("/assignees", response_model=Assignees)
def assignees(
    current: CurrentUser = Depends(require_permission("tareas", "leer")),
    db: Session = Depends(get_db),
) -> dict[str, list[dict[str, Any]]]:
    return service.assignees(db, current.tenant_id)


@router.post("/review", response_model=TaskRead, status_code=status.HTTP_201_CREATED)
def assign_review(
    payload: ReviewTaskCreate,
    current: CurrentUser = Depends(require_permission("tareas", "crear")),
    db: Session = Depends(get_db),
) -> Task:
    return service.create_review_task(
        db,
        actor=current,
        documento_id=payload.documento_id,
        asignado_usuario_id=payload.asignado_usuario_id,
        asignado_rol_id=payload.asignado_rol_id,
        prioridad=payload.prioridad,
        vence_en=payload.vence_en,
        instrucciones=payload.instrucciones,
    )


@router.post("", response_model=TaskRead, status_code=status.HTTP_201_CREATED)
def create_task(
    payload: ManualTaskCreate,
    current: CurrentUser = Depends(require_permission("tareas", "crear")),
    db: Session = Depends(get_db),
) -> Task:
    return service.create_manual_task(
        db,
        actor=current,
        titulo=payload.titulo,
        descripcion=payload.descripcion,
        caso_id=payload.caso_id,
        asignado_usuario_id=payload.asignado_usuario_id,
        asignado_rol_id=payload.asignado_rol_id,
        prioridad=payload.prioridad,
        vence_en=payload.vence_en,
    )


@router.get("/{task_id}", response_model=TaskRead)
def get_task(
    task_id: UUID,
    current: CurrentUser = Depends(require_permission("tareas", "leer")),
    db: Session = Depends(get_db),
) -> Task:
    return service.get_task_or_404(db, current.tenant_id, task_id)


@router.post("/{task_id}/claim", response_model=TaskRead)
def claim(
    task_id: UUID,
    current: CurrentUser = Depends(require_permission("tareas", "editar")),
    db: Session = Depends(get_db),
) -> Task:
    return service.claim(db, service.get_task_or_404(db, current.tenant_id, task_id), current)


@router.post("/{task_id}/release", response_model=TaskRead)
def release(
    task_id: UUID,
    current: CurrentUser = Depends(require_permission("tareas", "editar")),
    db: Session = Depends(get_db),
) -> Task:
    return service.release(db, service.get_task_or_404(db, current.tenant_id, task_id), current)


@router.post("/{task_id}/complete", response_model=TaskRead)
def complete(
    task_id: UUID,
    payload: TaskComplete,
    current: CurrentUser = Depends(require_permission("tareas", "editar")),
    db: Session = Depends(get_db),
) -> Task:
    task = service.get_task_or_404(db, current.tenant_id, task_id)
    return workflows.complete_task(db, current, task, payload.accion, payload.comentario)


@router.post("/{task_id}/reassign", response_model=TaskRead)
def reassign(
    task_id: UUID,
    payload: TaskReassign,
    current: CurrentUser = Depends(require_permission("tareas", "reasignar")),
    db: Session = Depends(get_db),
) -> Task:
    task = service.get_task_or_404(db, current.tenant_id, task_id)
    return service.reassign(
        db,
        task,
        current,
        usuario_id=payload.asignado_usuario_id,
        rol_id=payload.asignado_rol_id,
        motivo=payload.motivo,
    )
