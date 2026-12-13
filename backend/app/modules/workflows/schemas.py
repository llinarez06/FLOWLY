from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class StepAction(BaseModel):
    key: str = Field(min_length=1, max_length=64)
    etiqueta: str = Field(min_length=1, max_length=64)
    destino: str = Field(min_length=1, max_length=64)
    resultado: Literal["aprobado", "rechazado"] | None = None
    requiere_comentario: bool = False


class StepAssignment(BaseModel):
    tipo: Literal["rol", "usuario", "iniciador"]
    id: UUID | None = None


class WorkflowStep(BaseModel):
    key: str = Field(min_length=1, max_length=64)
    nombre: str = Field(min_length=1, max_length=128)
    tipo: Literal["revision", "aprobacion", "tarea"] = "tarea"
    asignacion: StepAssignment
    sla_horas: int | None = Field(default=None, ge=1, le=24 * 365)
    prioridad: Literal["baja", "media", "alta", "critica"] = "media"
    instrucciones: str | None = Field(default=None, max_length=2000)
    acciones: list[StepAction] = Field(min_length=1)


class WorkflowBase(BaseModel):
    nombre: str = Field(min_length=2, max_length=128)
    descripcion: str | None = None
    definicion_caso_id: UUID | None = None
    pasos: list[WorkflowStep] = Field(min_length=1)
    paso_inicial: str
    activo: bool = True


class WorkflowCreate(WorkflowBase):
    pass


class WorkflowUpdate(WorkflowBase):
    pass


class WorkflowRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    nombre: str
    descripcion: str | None
    definicion_caso_id: UUID | None
    pasos: list[dict[str, Any]]
    paso_inicial: str
    activo: bool
    version: int
    created_at: datetime
    updated_at: datetime


class InstanceStart(BaseModel):
    workflow_id: UUID
    caso_id: UUID
    documento_id: UUID | None = None


class InstanceTaskRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    paso_key: str | None
    titulo: str
    estado: str
    resultado: str | None
    comentario: str | None
    asignado_usuario_nombre: str | None
    asignado_rol_nombre: str | None
    completada_por_nombre: str | None
    vence_en: datetime | None
    completada_at: datetime | None
    created_at: datetime


class InstanceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    workflow_id: UUID
    workflow_nombre: str
    caso_id: UUID
    caso_codigo: str
    caso_nombre: str
    documento_id: UUID | None
    documento_nombre: str | None
    estado: str
    paso_actual: str | None
    paso_actual_nombre: str | None
    paso_inicial: str
    pasos: list[dict[str, Any]]
    created_at: datetime
    finalizado_at: datetime | None


class InstanceDetail(InstanceRead):
    tareas: list[InstanceTaskRead] = Field(default_factory=list)


# --- Correo automático en Workflows (Pagos y tesorería) ----------------------
class SmtpConfigUpdate(BaseModel):
    activo: bool = False
    host: str = Field(default="", max_length=255)
    port: int = Field(default=587, ge=1, le=65535)
    username: str = Field(default="", max_length=255)
    password: str | None = Field(default=None, max_length=512)
    use_tls: bool = True
    use_ssl: bool = False
    from_email: str = Field(default="", max_length=255)
    from_name: str = Field(default="Flowly · Tesorería", max_length=160)
    reply_to: str = Field(default="", max_length=255)


class SmtpConfigRead(BaseModel):
    activo: bool
    host: str
    port: int
    username: str
    has_password: bool
    use_tls: bool
    use_ssl: bool
    from_email: str
    from_name: str
    reply_to: str
    updated_at: datetime | None = None


class EmailRuleUpdate(BaseModel):
    activo: bool
    nombre: str = Field(min_length=2, max_length=160)
    asunto: str = Field(min_length=2, max_length=255)
    cuerpo: str = Field(min_length=2, max_length=10000)
    enviar_a_contraparte: bool = True
    copia_emails: str = Field(default="", max_length=500)
    adjuntar_pdf: bool = True


class EmailRuleRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    proceso: str
    nombre: str
    activo: bool
    asunto: str
    cuerpo: str
    enviar_a_contraparte: bool
    copia_emails: str
    adjuntar_pdf: bool
    updated_at: datetime


class EmailPreviewRequest(BaseModel):
    asunto: str = Field(min_length=1, max_length=255)
    cuerpo: str = Field(min_length=1, max_length=10000)


class EmailPreviewResponse(BaseModel):
    asunto: str
    cuerpo_texto: str
    cuerpo_html: str


class EmailTestRequest(BaseModel):
    to_email: str = Field(min_length=5, max_length=255)
    proceso: str = Field(default="orden_compra", max_length=40)


class EmailLogRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    proceso: str
    referencia_codigo: str
    destinatarios: str
    asunto: str
    estado: str
    detalle_error: str | None
    created_at: datetime
