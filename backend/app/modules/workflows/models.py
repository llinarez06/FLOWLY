"""Definiciones e instancias de workflow."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.modules.cases.models import Case
from app.modules.documents.models import Document


class WorkflowDefinition(Base):
    __tablename__ = "workflow_definiciones"

    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    tenant_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    nombre: Mapped[str] = mapped_column(String(128), nullable=False)
    descripcion: Mapped[str | None] = mapped_column(Text, nullable=True)
    definicion_caso_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("definiciones_caso.id", ondelete="SET NULL"),
        nullable=True,
    )
    pasos: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False, default=list)
    paso_inicial: Mapped[str] = mapped_column(String(64), nullable=False)
    activo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class WorkflowInstance(Base):
    __tablename__ = "workflow_instancias"

    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    tenant_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    workflow_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("workflow_definiciones.id", ondelete="RESTRICT"),
        nullable=False,
    )
    caso_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("casos.id", ondelete="CASCADE"), nullable=False
    )
    documento_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("documentos.id", ondelete="SET NULL"), nullable=True
    )
    # en_curso | completado | cancelado
    estado: Mapped[str] = mapped_column(String(20), nullable=False, default="en_curso")
    paso_actual: Mapped[str | None] = mapped_column(String(64), nullable=True)
    snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    iniciado_por: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
    finalizado_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    workflow: Mapped[WorkflowDefinition] = relationship(lazy="joined")
    caso: Mapped[Case] = relationship(lazy="joined")
    documento: Mapped[Document | None] = relationship(lazy="joined")

    @property
    def workflow_nombre(self) -> str:
        return str(self.snapshot.get("nombre") or (self.workflow.nombre if self.workflow else ""))

    @property
    def caso_codigo(self) -> str:
        return self.caso.codigo if self.caso else ""

    @property
    def caso_nombre(self) -> str:
        return self.caso.nombre if self.caso else ""

    @property
    def documento_nombre(self) -> str | None:
        return self.documento.nombre if self.documento else None

    @property
    def paso_actual_nombre(self) -> str | None:
        for paso in self.snapshot.get("pasos", []):
            if paso.get("key") == self.paso_actual:
                return str(paso.get("nombre"))
        return None

    @property
    def paso_inicial(self) -> str:
        return str(self.snapshot.get("paso_inicial", ""))

    @property
    def pasos(self) -> list[dict[str, Any]]:
        return list(self.snapshot.get("pasos", []))


class WorkflowSmtpConfig(Base):
    """Configuración SMTP por organización para correos automáticos desde Workflows."""

    __tablename__ = "workflow_smtp_config"
    __table_args__ = (UniqueConstraint("tenant_id", name="uq_workflow_smtp_config_tenant"),)

    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    tenant_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    activo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    host: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    port: Mapped[int] = mapped_column(Integer, nullable=False, default=587)
    username: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    password_enc: Mapped[str] = mapped_column(Text, nullable=False, default="")
    use_tls: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    use_ssl: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    from_email: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    from_name: Mapped[str] = mapped_column(
        String(160), nullable=False, default="Flowly · Tesorería"
    )
    reply_to: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class WorkflowEmailRule(Base):
    """Regla y plantilla de correo automático asociada a un proceso de Pagos y tesorería."""

    __tablename__ = "workflow_email_rules"
    __table_args__ = (
        UniqueConstraint("tenant_id", "proceso", name="uq_workflow_email_rules_tenant_proc"),
    )

    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    tenant_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    proceso: Mapped[str] = mapped_column(String(40), nullable=False)
    nombre: Mapped[str] = mapped_column(String(160), nullable=False)
    activo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    asunto: Mapped[str] = mapped_column(String(255), nullable=False)
    cuerpo: Mapped[str] = mapped_column(Text, nullable=False)
    enviar_a_contraparte: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    copia_emails: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    adjuntar_pdf: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class WorkflowEmailLog(Base):
    """Historial de correos automáticos enviados u omitidos por proceso."""

    __tablename__ = "workflow_email_logs"

    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    tenant_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    proceso: Mapped[str] = mapped_column(String(40), nullable=False)
    referencia_codigo: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    destinatarios: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    asunto: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    estado: Mapped[str] = mapped_column(String(24), nullable=False, default="enviado")
    detalle_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
