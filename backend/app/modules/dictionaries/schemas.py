from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class DictionaryItemInput(BaseModel):
    valor: str = Field(min_length=1, max_length=128)
    orden: int = Field(default=0, ge=0)
    activo: bool = True

    @field_validator("valor")
    @classmethod
    def _strip(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("El valor del elemento es obligatorio")
        return value


class DictionaryItemRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    valor: str
    orden: int
    activo: bool


def _validate_items(items: list[DictionaryItemInput]) -> list[DictionaryItemInput]:
    values = [item.valor.casefold() for item in items]
    if len(values) != len(set(values)):
        raise ValueError("No se permiten valores duplicados en el diccionario")
    return items


class DictionaryBase(BaseModel):
    nombre: str = Field(min_length=2, max_length=128)
    descripcion: str | None = Field(default=None, max_length=1000)
    activo: bool = True


class DictionaryCreate(DictionaryBase):
    items: list[DictionaryItemInput] = Field(default_factory=list)

    @model_validator(mode="after")
    def _check_items(self) -> DictionaryCreate:
        _validate_items(self.items)
        return self


class DictionaryUpdate(BaseModel):
    nombre: str | None = Field(default=None, min_length=2, max_length=128)
    descripcion: str | None = Field(default=None, max_length=1000)
    activo: bool | None = None
    items: list[DictionaryItemInput] | None = None

    @model_validator(mode="after")
    def _check_items(self) -> DictionaryUpdate:
        if self.items is not None:
            _validate_items(self.items)
        return self


class DictionaryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    nombre: str
    descripcion: str | None
    activo: bool
    items: list[DictionaryItemRead]
    created_at: datetime
    updated_at: datetime
