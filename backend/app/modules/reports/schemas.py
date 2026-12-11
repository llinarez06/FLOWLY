from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

Source = Literal[
    "casos",
    "documentos",
    "tareas",
    "tesoreria_ordenes",
    "tesoreria_facturas",
    "tesoreria_pagos",
    "tesoreria_inventario",
    "tesoreria_bancos",
    "tesoreria_entregas",
]


class ReportFilter(BaseModel):
    campo: str = Field(min_length=1, max_length=140)
    operador: str = Field(min_length=1, max_length=20)
    valor: Any = None


class ReportOrder(BaseModel):
    campo: str
    direccion: Literal["asc", "desc"] = "asc"


class ReportAggregation(BaseModel):
    tipo: Literal["conteo", "suma", "promedio", "minimo", "maximo"] = "conteo"
    campo: str | None = None


class ReportConfig(BaseModel):
    columnas: list[str] = Field(default_factory=list, max_length=40)
    filtros: list[ReportFilter] = Field(default_factory=list, max_length=30)
    orden: ReportOrder | None = None
    agrupar_por: str | None = None
    agregacion: ReportAggregation | None = None
    limite: int | None = Field(default=None, ge=1, le=5000)


class ReportRun(BaseModel):
    fuente: Source
    definicion_caso_id: UUID | None = None
    config: ReportConfig


class ReportDefinitionWrite(ReportRun):
    nombre: str = Field(min_length=2, max_length=128)
    descripcion: str | None = Field(default=None, max_length=2000)


class ReportDefinitionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    nombre: str
    descripcion: str | None
    fuente: str
    definicion_caso_id: UUID | None
    config: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class FieldRead(BaseModel):
    id: str
    etiqueta: str
    tipo: str
    grupo: str


class FieldCatalog(BaseModel):
    campos: list[FieldRead]
    operadores: dict[str, list[str]]


class ReportColumn(BaseModel):
    id: str
    etiqueta: str
    tipo: str


class ReportResult(BaseModel):
    modo: str
    columnas: list[ReportColumn]
    filas: list[list[Any]]
    total: int
    truncado: bool
