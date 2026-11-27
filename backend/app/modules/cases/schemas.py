from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.modules.taxonomy.schemas import CategoryRead, FieldDefinition


class CaseRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    definicion_id: UUID
    definicion_nombre: str
    codigo: str
    nombre: str
    datos: dict[str, Any]
    activa: bool
    created_at: datetime
    updated_at: datetime


class CaseCreate(BaseModel):
    definicion_id: UUID
    codigo: str = Field(min_length=1, max_length=64)
    nombre: str = Field(min_length=2, max_length=256)
    datos: dict[str, Any] = Field(default_factory=dict)


class CaseUpdate(BaseModel):
    nombre: str | None = Field(default=None, min_length=2, max_length=256)
    datos: dict[str, Any] | None = None
    activa: bool | None = None


class CaseDetail(CaseRead):
    campos_definicion: list[FieldDefinition] = Field(default_factory=list)
    categorias: list[CategoryRead] = Field(default_factory=list)
