"""Tarea asignable a un usuario o a la cola de un rol."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, String, Text, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.modules.cases.models import Case
from app.modules.documents.models import Document
from app.modules.rbac.models import Role
from app.modules.users.models import User

OPEN_STATES = ("pendiente", "en_progreso")


class Task(Base):
    __tablename__ = "tareas"

    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    tenant_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    # revision_documento | paso_workflow | manual
    tipo: Mapped[str] = mapped_column(String(32), nullable=False)
    titulo: Mapped[str] = mapped_column(String(256), nullable=False)
    descripcion: Mapped[str | None] = mapped_column(Text, nullable=True)
    caso_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("casos.id", ondelete="CASCADE"), nullable=True
    )
    documento_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("documentos.id", ondelete="CASCADE"), nullable=True
    )
    instancia_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("workflow_instancias.id", ondelete="CASCADE"),
        nullable=True,
    )
    paso_key: Mapped[str | None] = mapped_column(String(64), nullable=True)
    asignado_usuario_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    asignado_rol_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("roles.id", ondelete="SET NULL"), nullable=True
    )
    # pendiente | en_progreso | completada | cancelada
    estado: Mapped[str] = mapped_column(String(20), nullable=False, default="pendiente")
    prioridad: Mapped[str] = mapped_column(String(10), nullable=False, default="media")
    vence_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    acciones: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False, default=list)
    resultado: Mapped[str | None] = mapped_column(String(64), nullable=True)
    comentario: Mapped[str | None] = mapped_column(Text, nullable=True)
    tomada_por: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    tomada_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completada_por: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    completada_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    creada_por: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    caso: Mapped[Case | None] = relationship(lazy="selectin")
    documento: Mapped[Document | None] = relationship(lazy="selectin")
    asignado_usuario: Mapped[User | None] = relationship(
        lazy="selectin", foreign_keys=[asignado_usuario_id]
    )
    asignado_rol: Mapped[Role | None] = relationship(lazy="selectin")
    completada_por_usuario: Mapped[User | None] = relationship(
        lazy="selectin", foreign_keys=[completada_por]
    )

    @property
    def caso_codigo(self) -> str | None:
        return self.caso.codigo if self.caso else None

    @property
    def caso_nombre(self) -> str | None:
        return self.caso.nombre if self.caso else None

    @property
    def documento_nombre(self) -> str | None:
        return self.documento.nombre if self.documento else None

    @property
    def asignado_usuario_nombre(self) -> str | None:
        return self.asignado_usuario.full_name if self.asignado_usuario else None

    @property
    def asignado_rol_nombre(self) -> str | None:
        return self.asignado_rol.name if self.asignado_rol else None

    @property
    def completada_por_nombre(self) -> str | None:
        return self.completada_por_usuario.full_name if self.completada_por_usuario else None

    @property
    def vencida(self) -> bool:
        from datetime import UTC

        return (
            self.estado in OPEN_STATES
            and self.vence_en is not None
            and self.vence_en < datetime.now(UTC)
        )
