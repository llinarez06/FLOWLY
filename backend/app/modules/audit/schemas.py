from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class AuditEventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    seq: int
    actor_id: UUID | None
    actor_nombre: str
    accion: str
    entidad_tipo: str
    entidad_id: UUID | None
    caso_id: UUID | None
    documento_id: UUID | None
    tarea_id: UUID | None
    descripcion: str
    detalles: dict[str, Any]
    ip: str | None
    user_agent: str | None
    request_id: str | None
    created_at: datetime
    hash: str


class ReviewerSummary(BaseModel):
    actor_id: UUID | None
    actor_nombre: str
    acciones: dict[str, int]
    primera_vez: datetime
    ultima_vez: datetime
    reviso: bool


class TrailRead(BaseModel):
    eventos: list[AuditEventRead]
    actores: list[ReviewerSummary]


class ChainVerification(BaseModel):
    integra: bool
    eventos_verificados: int
    falla_en_seq: int | None
