"""Workflows: diseño de procesos e instancias por expediente."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Body, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.deps import CurrentUser, get_db, require_permission
from app.modules.workflows import service
from app.modules.workflows.models import WorkflowDefinition, WorkflowInstance
from app.modules.workflows.schemas import (
    InstanceDetail,
    InstanceRead,
    InstanceStart,
    WorkflowCreate,
    WorkflowRead,
    WorkflowUpdate,
)

router = APIRouter(prefix="/workflows", tags=["workflows"])


@router.get("", response_model=list[WorkflowRead])
def list_workflows(
    current: CurrentUser = Depends(require_permission("workflows", "leer")),
    db: Session = Depends(get_db),
) -> list[WorkflowDefinition]:
    return list(service.list_definitions(db, current.tenant_id))


@router.post("", response_model=WorkflowRead, status_code=status.HTTP_201_CREATED)
def create_workflow(
    payload: WorkflowCreate,
    current: CurrentUser = Depends(require_permission("workflows", "crear")),
    db: Session = Depends(get_db),
) -> WorkflowDefinition:
    return service.create_definition(db, current, payload)


@router.get("/instances", response_model=list[InstanceRead])
def list_instances(
    caso_id: UUID | None = None,
    estado: str | None = None,
    limit: int = Query(default=200, ge=1, le=500),
    current: CurrentUser = Depends(require_permission("workflows", "leer")),
    db: Session = Depends(get_db),
) -> list[WorkflowInstance]:
    return list(
        service.list_instances(db, current.tenant_id, caso_id=caso_id, estado=estado, limit=limit)
    )


@router.post("/instances", response_model=InstanceRead, status_code=status.HTTP_201_CREATED)
def start_instance(
    payload: InstanceStart,
    current: CurrentUser = Depends(require_permission("workflows", "iniciar")),
    db: Session = Depends(get_db),
) -> WorkflowInstance:
    return service.start(
        db,
        current,
        workflow_id=payload.workflow_id,
        caso_id=payload.caso_id,
        documento_id=payload.documento_id,
    )


@router.get("/instances/{instance_id}", response_model=InstanceDetail)
def get_instance(
    instance_id: UUID,
    current: CurrentUser = Depends(require_permission("workflows", "leer")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    instance = service.get_instance_or_404(db, current.tenant_id, instance_id)
    data = InstanceRead.model_validate(instance).model_dump()
    data["tareas"] = list(service.instance_tasks(db, current.tenant_id, instance.id))
    return data


@router.post("/instances/{instance_id}/cancel", status_code=status.HTTP_204_NO_CONTENT)
def cancel_instance(
    instance_id: UUID,
    motivo: str | None = Body(default=None, embed=True),
    current: CurrentUser = Depends(require_permission("workflows", "cancelar")),
    db: Session = Depends(get_db),
) -> None:
    instance = service.get_instance_or_404(db, current.tenant_id, instance_id)
    service.cancel(db, current, instance, motivo)


@router.get("/{workflow_id}", response_model=WorkflowRead)
def get_workflow(
    workflow_id: UUID,
    current: CurrentUser = Depends(require_permission("workflows", "leer")),
    db: Session = Depends(get_db),
) -> WorkflowDefinition:
    return service.get_definition_or_404(db, current.tenant_id, workflow_id)


@router.put("/{workflow_id}", response_model=WorkflowRead)
def update_workflow(
    workflow_id: UUID,
    payload: WorkflowUpdate,
    current: CurrentUser = Depends(require_permission("workflows", "editar")),
    db: Session = Depends(get_db),
) -> WorkflowDefinition:
    wf = service.get_definition_or_404(db, current.tenant_id, workflow_id)
    return service.update_definition(db, current, wf, payload)
