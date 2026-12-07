from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.domain.permissions import CATALOG_BY_MODULE


class PermissionSet(BaseModel):
    """{"modulos": {"documentos": {"crear": true, "leer": true, ...}}}"""

    model_config = ConfigDict(extra="forbid")

    modulos: dict[str, dict[str, bool]] = Field(default_factory=dict)
    restricciones: dict[str, list[str]] = Field(default_factory=dict)
    scoped: dict[str, list[str]] = Field(default_factory=dict)

    @field_validator("modulos")
    @classmethod
    def _validate_against_catalog(cls, v: dict[str, dict[str, bool]]) -> dict[str, dict[str, bool]]:
        for module, actions in v.items():
            catalog = CATALOG_BY_MODULE.get(module)
            if catalog is None:
                raise ValueError(f"Módulo desconocido: {module}")
            unknown = set(actions.keys()) - set(catalog.actions)
            if unknown:
                raise ValueError(f"Acciones desconocidas en {module}: {sorted(unknown)}")
        return v


class RoleRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    name: str
    description: str | None
    permissions: PermissionSet
    is_system: bool
    user_count: int = 0
    created_at: datetime


class RoleCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=2, max_length=128)
    description: str | None = Field(default=None, max_length=500)
    permissions: PermissionSet = Field(default_factory=PermissionSet)


class RoleUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str | None = Field(default=None, min_length=2, max_length=128)
    description: str | None = Field(default=None, max_length=500)
    permissions: PermissionSet | None = None


class CatalogEntry(BaseModel):
    module: str
    label: str
    actions: list[str]
    section: str = "Operación"
    description: str = ""
