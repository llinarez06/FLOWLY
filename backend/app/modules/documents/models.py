"""Documentos cargados en las categorías de un caso."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import BigInteger, Date, DateTime, ForeignKey, Integer, String, Text, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.modules.cases.models import Case
from app.modules.taxonomy.models import CaseCategory


class Document(Base):
    __tablename__ = "documentos"

    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    tenant_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    caso_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("casos.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    categoria_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("categorias_caso.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    nombre: Mapped[str] = mapped_column(String(256), nullable=False)
    file_name: Mapped[str] = mapped_column(String(512), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(1024), nullable=False, unique=True)
    mime_type: Mapped[str] = mapped_column(String(255), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default="0")
    datos: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    storage_driver: Mapped[str] = mapped_column(String(16), nullable=False, default="localfs")
    # Revisión: pendiente | en_revision | aprobado | rechazado
    estado_revision: Mapped[str] = mapped_column(String(20), nullable=False, default="pendiente")
    revisado_por: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True), nullable=True)
    revisado_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Vencimiento: origen ocr | manual | metadata
    fecha_vencimiento: Mapped[date | None] = mapped_column(Date, nullable=True)
    vencimiento_origen: Mapped[str | None] = mapped_column(String(16), nullable=True)
    ocr_estado: Mapped[str | None] = mapped_column(String(20), nullable=True)
    ocr_tipo: Mapped[str | None] = mapped_column(String(32), nullable=True)
    ocr_datos: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb"), default=dict
    )
    ocr_texto: Mapped[str | None] = mapped_column(Text, nullable=True, deferred=True)
    ocr_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Versión vigente del archivo; las anteriores quedan en documento_versiones.
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    created_by: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    caso: Mapped[Case] = relationship(lazy="joined")
    categoria: Mapped[CaseCategory] = relationship(lazy="joined")

    @property
    def categoria_nombre(self) -> str:
        return self.categoria.nombre if self.categoria else ""

    @property
    def caso_codigo(self) -> str:
        return self.caso.codigo if self.caso else ""


class DocumentVersion(Base):
    """Archivo reemplazado de un documento. El objeto en storage se conserva."""

    __tablename__ = "documento_versiones"

    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    tenant_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    documento_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("documentos.id", ondelete="CASCADE"), nullable=False
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    file_name: Mapped[str] = mapped_column(String(512), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(1024), nullable=False)
    storage_driver: Mapped[str] = mapped_column(String(16), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(255), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default="0")
    sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    fecha_vencimiento: Mapped[date | None] = mapped_column(Date, nullable=True)
    cargado_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reemplazado_por: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reemplazado_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
