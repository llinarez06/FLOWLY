from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class TenantRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    slug: str
    name: str
    active: bool
    created_at: datetime


class TenantCreate(BaseModel):
    slug: str = Field(min_length=2, max_length=64, pattern=r"^[a-z][a-z0-9_-]*$")
    name: str = Field(min_length=2, max_length=256)
    admin_email: EmailStr | None = None
    admin_full_name: str | None = Field(default=None, min_length=2, max_length=256)
    admin_password: str | None = Field(default=None, min_length=1)


class TenantUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=256)
    active: bool | None = None
