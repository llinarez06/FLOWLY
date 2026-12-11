from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    email: EmailStr
    full_name: str
    active: bool
    must_change_password: bool
    role_ids: list[UUID]
    sucursal_id: UUID | None = None
    sucursal_codigo: str | None = None
    sucursal_nombre: str | None = None
    sucursal_tipo: str | None = None
    sucursal_empresa_id: UUID | None = None
    sucursal_empresa_nombre: str | None = None
    is_super_admin: bool = False
    is_locked: bool = False
    failed_login_attempts: int = 0
    locked_until: datetime | None = None
    last_login_at: datetime | None
    password_changed_at: datetime | None = None
    created_at: datetime


class UserCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=256)
    password: str = Field(min_length=10, max_length=256)
    role_ids: list[UUID] = Field(default_factory=list)
    sucursal_id: UUID | None = None


class UserUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    full_name: str | None = Field(default=None, min_length=2, max_length=256)
    active: bool | None = None
    role_ids: list[UUID] | None = None
    sucursal_id: UUID | None = None
    password: str | None = Field(default=None, min_length=10, max_length=256)


class PasswordReset(BaseModel):
    model_config = ConfigDict(extra="forbid")
    new_password: str = Field(min_length=10, max_length=256)
