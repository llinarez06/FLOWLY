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
