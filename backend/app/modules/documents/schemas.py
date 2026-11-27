from __future__ import annotations

from datetime import date, datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class DocumentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    caso_id: UUID
    categoria_id: UUID
    categoria_nombre: str
    caso_codigo: str
    nombre: str
    file_name: str
    mime_type: str
    size_bytes: int
    datos: dict[str, Any]
    sha256: str | None = None
    storage_driver: str = "localfs"
    estado_revision: str = "pendiente"
    revisado_por: UUID | None = None
    revisado_at: datetime | None = None
    fecha_vencimiento: date | None = None
    vencimiento_origen: str | None = None
    ocr_estado: str | None = None
    ocr_tipo: str | None = None
    ocr_datos: dict[str, Any] = Field(default_factory=dict)
    ocr_at: datetime | None = None
    version: int = 1
    created_by: UUID | None
    created_at: datetime
    updated_at: datetime


class ExpiryUpdate(BaseModel):
    fecha_vencimiento: date | None


class DocumentUpdate(BaseModel):
    nombre: str | None = Field(default=None, min_length=1, max_length=256)
    datos: dict[str, Any] | None = None
    fecha_vencimiento: date | None = None


class OcrRequest(BaseModel):
    aplicar_vencimiento: bool = True


class DocumentVersionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    version: int
    file_name: str
    mime_type: str
    size_bytes: int
    sha256: str | None
    fecha_vencimiento: date | None
    cargado_at: datetime | None
    reemplazado_por: UUID | None
    reemplazado_at: datetime
