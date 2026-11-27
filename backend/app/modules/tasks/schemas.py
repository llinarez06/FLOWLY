from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

Priority = Literal["baja", "media", "alta", "critica"]


class TaskRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tipo: str
    titulo: str
    descripcion: str | None
    caso_id: UUID | None
    caso_codigo: str | None
    caso_nombre: str | None
    documento_id: UUID | None
    documento_nombre: str | None
    instancia_id: UUID | None
    paso_key: str | None
    asignado_usuario_id: UUID | None
    asignado_usuario_nombre: str | None
    asignado_rol_id: UUID | None
    asignado_rol_nombre: str | None
    estado: str
    prioridad: str
    vence_en: datetime | None
    vencida: bool
    acciones: list[dict[str, Any]]
    resultado: str | None
    comentario: str | None
    completada_por_nombre: str | None
    completada_at: datetime | None
    created_at: datetime


class ReviewTaskCreate(BaseModel):
    documento_id: UUID
    asignado_usuario_id: UUID | None = None
    asignado_rol_id: UUID | None = None
    prioridad: Priority = "media"
    vence_en: datetime | None = None
    instrucciones: str | None = Field(default=None, max_length=2000)


class ManualTaskCreate(BaseModel):
    titulo: str = Field(min_length=3, max_length=256)
    descripcion: str | None = Field(default=None, max_length=4000)
    caso_id: UUID | None = None
    asignado_usuario_id: UUID | None = None
    asignado_rol_id: UUID | None = None
    prioridad: Priority = "media"
    vence_en: datetime | None = None


class TaskComplete(BaseModel):
    accion: str = Field(min_length=1, max_length=64)
    comentario: str | None = Field(default=None, max_length=4000)


class TaskReassign(BaseModel):
    asignado_usuario_id: UUID | None = None
    asignado_rol_id: UUID | None = None
    motivo: str | None = Field(default=None, max_length=1000)


class InboxSummary(BaseModel):
    mias: int
    cola: int
    vencidas: int
    vencen_hoy: int


class Assignee(BaseModel):
    id: UUID
    nombre: str
    email: str | None = None


class Assignees(BaseModel):
    usuarios: list[Assignee]
    roles: list[Assignee]
