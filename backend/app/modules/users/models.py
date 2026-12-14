from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.modules.treasury.models import Branch


class User(Base):
    __tablename__ = "users"
    __table_args__ = (UniqueConstraint("tenant_id", "email", name="uq_users_tenant_email"),)

    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    tenant_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    email: Mapped[str] = mapped_column(String(320), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[str] = mapped_column(String(256), nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    must_change_password: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("true")
    )
    failed_login_attempts: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Se incrementa para invalidar TODOS los tokens emitidos (cambio/reset de
    # clave, desactivación o reuso detectado de un refresh token).
    token_version: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    password_changed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    sucursal_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("tesoreria_sucursales.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    roles = relationship(
        "Role",
        secondary="user_roles",
        lazy="selectin",
        viewonly=True,
    )
    sucursal = relationship(
        Branch,
        foreign_keys=[sucursal_id],
        lazy="joined",
        viewonly=True,
    )

    @property
    def sucursal_codigo(self) -> str | None:
        return self.sucursal.codigo if self.sucursal else None

    @property
    def sucursal_nombre(self) -> str | None:
        return self.sucursal.nombre if self.sucursal else None

    @property
    def sucursal_tipo(self) -> str | None:
        return self.sucursal.tipo if self.sucursal else None

    @property
    def sucursal_empresa_id(self) -> UUID | None:
        return self.sucursal.empresa_id if self.sucursal else None

    @property
    def sucursal_empresa_nombre(self) -> str | None:
        if self.sucursal and self.sucursal.empresa:
            return str(self.sucursal.empresa.nombre)
        return None

    @property
    def role_ids(self) -> list[UUID]:
        return [r.id for r in self.roles]

    @property
    def is_locked(self) -> bool:
        return self.locked_until is not None and self.locked_until > datetime.now(UTC)

    @property
    def is_super_admin(self) -> bool:
        return any(r.is_system and r.name == "super_admin" for r in self.roles)
