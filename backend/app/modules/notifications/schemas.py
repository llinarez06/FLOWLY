"""Esquemas Pydantic del centro de notificaciones."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class NotificationItem(BaseModel):
    key: str
    categoria: str
    modulo: str
    severidad: str  # critical | warning | info
    titulo: str
    mensaje: str
    ruta: str
    leida: bool
    actor_nombre: str = ""
    created_at: datetime


class NotificationsSummary(BaseModel):
    tareas_pendientes: int = 0
    documentos_vencidos: int = 0
    ordenes_compra: int = 0
    cxp_pagos: int = 0
    inventario_bajo: int = 0
    notas_entrega: int = 0
    documento_cargado: int = 0
    caso_creado: int = 0


class NotificationsResponse(BaseModel):
    unread_total: int
    total: int
    resumen: NotificationsSummary
    items: list[NotificationItem]


class MarkReadRequest(BaseModel):
    keys: list[str] = Field(default_factory=list, max_length=200)
    mark_all: bool = False


class MarkReadResponse(BaseModel):
    unread_total: int
    marked: int
