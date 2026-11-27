from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class FieldType(StrEnum):
    text = "text"
    number = "number"
    date = "date"
    datetime = "datetime"
    dictionary = "dictionary"
    table = "table"
    checkbox = "checkbox"


class TableColumnType(StrEnum):
    text = "text"
    number = "number"
    date = "date"
    datetime = "datetime"
    dictionary = "dictionary"
    checkbox = "checkbox"


KEY_PATTERN = r"^[a-z][a-z0-9_]*$"


class TableColumn(BaseModel):
    key: str = Field(min_length=1, max_length=64, pattern=KEY_PATTERN)
    label: str = Field(min_length=1, max_length=128)
    type: TableColumnType = TableColumnType.text
    required: bool = False
    options: list[str] = Field(default_factory=list)
    dictionary_id: UUID | None = None

    @model_validator(mode="after")
    def _check_options(self) -> TableColumn:
        if self.type == TableColumnType.dictionary and not self.options and not self.dictionary_id:
            raise ValueError("Una columna de tipo diccionario requiere opciones o un diccionario")
        if self.type != TableColumnType.dictionary and self.dictionary_id:
            raise ValueError("Solo las columnas de tipo diccionario aceptan un diccionario")
        return self


class FieldDefinition(BaseModel):
    key: str = Field(min_length=1, max_length=64, pattern=KEY_PATTERN)
    label: str = Field(min_length=1, max_length=128)
    type: FieldType = FieldType.text
    required: bool = False
    options: list[str] = Field(default_factory=list)
    columns: list[TableColumn] = Field(default_factory=list)
    dictionary_id: UUID | None = None
    order: int = Field(default=0, ge=0)
    help_text: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def _check_type_config(self) -> FieldDefinition:
        if self.type == FieldType.dictionary and not self.options and not self.dictionary_id:
            raise ValueError(f"El campo {self.label} requiere opciones o un diccionario")
        if self.type != FieldType.dictionary and self.dictionary_id:
            raise ValueError(
                f"Solo los campos de tipo diccionario aceptan un diccionario: {self.label}"
            )
        if self.type == FieldType.table and not self.columns:
            raise ValueError(f"El campo {self.label} requiere al menos una columna")
        if self.type != FieldType.table and self.columns:
            raise ValueError(f"Solo los campos tipo tabla aceptan columnas: {self.label}")
        return self


def _validate_field_list(fields: list[FieldDefinition]) -> list[FieldDefinition]:
    keys = [f.key for f in fields]
    if len(keys) != len(set(keys)):
        raise ValueError("Las claves de campo deben ser únicas")
    return fields


class CaseDefinitionBase(BaseModel):
    nombre: str = Field(min_length=2, max_length=128)
    descripcion: str | None = Field(default=None, max_length=1000)
    campos: list[FieldDefinition] = Field(default_factory=list)

    @model_validator(mode="after")
    def _check_fields(self) -> CaseDefinitionBase:
        _validate_field_list(self.campos)
        return self


class CaseDefinitionCreate(CaseDefinitionBase):
    pass


class CaseDefinitionUpdate(BaseModel):
    nombre: str | None = Field(default=None, min_length=2, max_length=128)
    descripcion: str | None = Field(default=None, max_length=1000)
    campos: list[FieldDefinition] | None = None
    activo: bool | None = None

    @model_validator(mode="after")
    def _check_fields(self) -> CaseDefinitionUpdate:
        if self.campos is not None:
            _validate_field_list(self.campos)
        return self


class CategoryBase(BaseModel):
    nombre: str = Field(min_length=2, max_length=128)
    descripcion: str | None = Field(default=None, max_length=1000)
    campos: list[FieldDefinition] = Field(default_factory=list)
    orden: int = Field(default=0, ge=0)
    guardar_factura_proveedor: bool = False

    @model_validator(mode="after")
    def _check_fields(self) -> CategoryBase:
        _validate_field_list(self.campos)
        return self


class CategoryCreate(CategoryBase):
    pass


class CategoryUpdate(BaseModel):
    nombre: str | None = Field(default=None, min_length=2, max_length=128)
    descripcion: str | None = Field(default=None, max_length=1000)
    campos: list[FieldDefinition] | None = None
    orden: int | None = Field(default=None, ge=0)
    guardar_factura_proveedor: bool | None = None

    @model_validator(mode="after")
    def _check_fields(self) -> CategoryUpdate:
        if self.campos is not None:
            _validate_field_list(self.campos)
        return self


class CategoryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    definicion_id: UUID
    nombre: str
    descripcion: str | None
    campos: list[FieldDefinition]
    orden: int
    guardar_factura_proveedor: bool = False
    created_at: datetime
    updated_at: datetime


class CaseDefinitionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    nombre: str
    descripcion: str | None
    campos: list[FieldDefinition]
    activo: bool
    created_at: datetime
    updated_at: datetime
    categorias: list[CategoryRead] = Field(default_factory=list)
