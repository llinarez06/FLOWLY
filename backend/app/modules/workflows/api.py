"""Workflows: diseño de procesos e instancias por expediente."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Body, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.deps import CurrentUser, get_db, require_permission
from app.modules.workflows import email_service, service
from app.modules.workflows.models import (
    WorkflowDefinition,
    WorkflowEmailLog,
    WorkflowEmailRule,
    WorkflowInstance,
)
from app.modules.workflows.schemas import (
    EmailLogRead,
    EmailPreviewRequest,
    EmailPreviewResponse,
    EmailRuleRead,
    EmailRuleUpdate,
    EmailTestRequest,
    InstanceDetail,
    InstanceRead,
    InstanceStart,
    SmtpConfigRead,
    SmtpConfigUpdate,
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


# --- Correo automático y plantillas para Pagos y tesorería -------------------
@router.get("/email/variables")
def get_email_variables(
    _current: CurrentUser = Depends(require_permission("workflows", "leer")),
) -> list[dict[str, str]]:
    return email_service.TEMPLATE_VARIABLES


@router.get("/email/config", response_model=SmtpConfigRead)
def get_email_config(
    current: CurrentUser = Depends(require_permission("workflows", "leer")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return email_service.get_smtp_config(db, current.tenant_id)


@router.put("/email/config", response_model=SmtpConfigRead)
def update_email_config(
    payload: SmtpConfigUpdate,
    current: CurrentUser = Depends(require_permission("workflows", "editar")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return email_service.save_smtp_config(
        db,
        current.tenant_id,
        current,
        activo=payload.activo,
        host=payload.host,
        port=payload.port,
        username=payload.username,
        password=payload.password,
        use_tls=payload.use_tls,
        use_ssl=payload.use_ssl,
        from_email=payload.from_email,
        from_name=payload.from_name,
        reply_to=payload.reply_to,
    )


@router.post("/email/test")
def test_email_config(
    payload: EmailTestRequest,
    current: CurrentUser = Depends(require_permission("workflows", "editar")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return email_service.send_test_email(
        db, current.tenant_id, current, to_email=payload.to_email, proceso=payload.proceso
    )


@router.get("/email/rules", response_model=list[EmailRuleRead])
def list_email_rules(
    current: CurrentUser = Depends(require_permission("workflows", "leer")),
    db: Session = Depends(get_db),
) -> list[WorkflowEmailRule]:
    return email_service.ensure_default_rules(db, current.tenant_id)


@router.put("/email/rules/{proceso}", response_model=EmailRuleRead)
def update_email_rule(
    proceso: str,
    payload: EmailRuleUpdate,
    current: CurrentUser = Depends(require_permission("workflows", "editar")),
    db: Session = Depends(get_db),
) -> WorkflowEmailRule:
    return email_service.update_email_rule(
        db,
        current.tenant_id,
        current,
        proceso,
        activo=payload.activo,
        nombre=payload.nombre,
        asunto=payload.asunto,
        cuerpo=payload.cuerpo,
        enviar_a_contraparte=payload.enviar_a_contraparte,
        copia_emails=payload.copia_emails,
        adjuntar_pdf=payload.adjuntar_pdf,
    )


@router.post("/email/rules/{proceso}/preview", response_model=EmailPreviewResponse)
def preview_email_rule(
    proceso: str,
    payload: EmailPreviewRequest,
    _current: CurrentUser = Depends(require_permission("workflows", "leer")),
) -> dict[str, str]:
    return email_service.preview_rule(payload.asunto, payload.cuerpo, proceso)


@router.get("/email/logs", response_model=list[EmailLogRead])
def list_email_logs(
    limit: int = Query(default=50, ge=1, le=200),
    current: CurrentUser = Depends(require_permission("workflows", "leer")),
    db: Session = Depends(get_db),
) -> list[WorkflowEmailLog]:
    return email_service.list_email_logs(db, current.tenant_id, limit=limit)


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
