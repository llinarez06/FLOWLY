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
    last_login_at: datetime | None
    created_at: datetime


class UserCreate(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=256)
    password: str = Field(min_length=1)
    role_ids: list[UUID] = Field(default_factory=list)


class UserUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=256)
    active: bool | None = None
    role_ids: list[UUID] | None = None
    password: str | None = Field(default=None, min_length=1)


class PasswordReset(BaseModel):
    new_password: str = Field(min_length=1)
