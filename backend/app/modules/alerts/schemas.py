from __future__ import annotations

from datetime import date
from uuid import UUID

from pydantic import BaseModel


class ExpiringItem(BaseModel):
    documento_id: UUID
    documento_nombre: str
    file_name: str
    mime_type: str
    version: int
    categoria_nombre: str
    caso_id: UUID
    caso_codigo: str
    caso_nombre: str
    fecha_vencimiento: date
    vencimiento_origen: str | None
    dias_restantes: int
    nivel: str
    estado_revision: str
    ocr_tipo: str | None
    numero_documento: str | None
    tiene_tarea_abierta: bool


class ExpiringResponse(BaseModel):
    fecha_referencia: date
    dias: int
    resumen: dict[str, int]
    total: int
    documentos_sin_fecha: int
    items: list[ExpiringItem]
