"""Evento de auditoría (append-only; la BD bloquea UPDATE/DELETE por trigger)."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import BigInteger, DateTime, Identity, String, Text, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class AuditEvent(Base):
    __tablename__ = "auditoria_eventos"

    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    seq: Mapped[int] = mapped_column(BigInteger, Identity(always=True), nullable=False)
    tenant_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    actor_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True), nullable=True)
    actor_nombre: Mapped[str] = mapped_column(String(256), nullable=False, default="")
    accion: Mapped[str] = mapped_column(String(64), nullable=False)
    entidad_tipo: Mapped[str] = mapped_column(String(32), nullable=False)
    entidad_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True), nullable=True)
    caso_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True), nullable=True)
    documento_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True), nullable=True)
    tarea_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True), nullable=True)
    descripcion: Mapped[str] = mapped_column(Text, nullable=False, default="")
    detalles: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    ip: Mapped[str | None] = mapped_column(String(64), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(String(512), nullable=True)
    request_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    hash_prev: Mapped[str] = mapped_column(String(64), nullable=False)
    hash: Mapped[str] = mapped_column(String(64), nullable=False)
