"""Field definitions and metadata validation (pure domain, no infrastructure).

Supported field types
---------------------
text, number, date, datetime, dictionary (dropdown), table (rows with
configurable columns) and checkbox.

The same rules validate:
- case metadata (against the case definition fields);
- document metadata (against the category fields).
"""

from __future__ import annotations

import math
from datetime import date, datetime
from typing import Any

FIELD_TYPES: tuple[str, ...] = (
    "text",
    "number",
    "date",
    "datetime",
    "dictionary",
    "table",
    "checkbox",
)

TABLE_COLUMN_TYPES: tuple[str, ...] = (
    "text",
    "number",
    "date",
    "datetime",
    "dictionary",
    "checkbox",
)


def _missing(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str) and not value.strip():
        return True
    return isinstance(value, (list, dict)) and len(value) == 0


def _validate_scalar(field: dict[str, Any], value: Any, label: str) -> tuple[Any, str | None]:
    ftype = field["type"]
    if ftype == "text":
        if not isinstance(value, str):
            return None, f"{label} debe ser texto"
        return value, None
    if ftype == "number":
        if isinstance(value, bool):
            return None, f"{label} debe ser numérico"
        if isinstance(value, str):
            try:
                value = float(value.replace(",", ".")) if "." in value else int(value)
            except ValueError:
                return None, f"{label} debe ser numérico"
        if not isinstance(value, (int, float)) or not math.isfinite(value):
            return None, f"{label} debe ser numérico"
        return value, None
    if ftype == "date":
        if not isinstance(value, str):
            return None, f"{label} debe ser una fecha (AAAA-MM-DD)"
        try:
            return date.fromisoformat(value).isoformat(), None
        except ValueError:
            return None, f"{label} debe ser una fecha (AAAA-MM-DD)"
    if ftype == "datetime":
        if not isinstance(value, str):
            return None, f"{label} debe ser fecha y hora ISO 8601"
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00")).isoformat(), None
        except ValueError:
            return None, f"{label} debe ser fecha y hora ISO 8601"
    if ftype == "dictionary":
        options = field.get("options") or []
        if value not in options:
            return None, f"{label} debe ser una de las opciones permitidas"
        return value, None
    if ftype == "checkbox":
        if not isinstance(value, bool):
            return None, f"{label} debe ser verdadero o falso"
        return value, None
    return None, f"{label} tiene un tipo no soportado: {ftype}"


def _validate_table(field: dict[str, Any], value: Any, label: str) -> tuple[Any, list[str]]:
    errors: list[str] = []
    if not isinstance(value, list):
        return None, [f"{label} debe ser una tabla (lista de filas)"]
    columns = field.get("columns") or []
    allowed = {c["key"] for c in columns}
    cleaned_rows: list[dict[str, Any]] = []
    for index, row in enumerate(value):
        if not isinstance(row, dict):
            errors.append(f"{label}, fila {index + 1}: debe ser un objeto")
            continue
        unknown = set(row) - allowed
        if unknown:
            errors.append(f"{label}, fila {index + 1}: columnas desconocidas {sorted(unknown)}")
            continue
        cleaned: dict[str, Any] = {}
        for column in columns:
            key = column["key"]
            col_label = f"{label}, fila {index + 1}, {column.get('label', key)}"
            cell = row.get(key)
            if _missing(cell):
                if column.get("required"):
                    errors.append(f"{col_label} es obligatorio")
                continue
            cell_value, cell_error = _validate_scalar(column, cell, col_label)
            if cell_error:
                errors.append(cell_error)
            else:
                cleaned[key] = cell_value
        cleaned_rows.append(cleaned)
    return cleaned_rows, errors


def validate_metadata(
    fields: list[dict[str, Any]] | None, data: dict[str, Any] | None
) -> tuple[dict[str, Any], list[str]]:
    """Return ``(cleaned_metadata, errors)``. Empty errors means valid."""
    fields = fields or []
    data = data or {}
    errors: list[str] = []
    allowed = {f["key"] for f in fields}
    for unknown in set(data) - allowed:
        errors.append(f"Campo desconocido: {unknown}")

    cleaned: dict[str, Any] = {}
    for field in fields:
        key = field["key"]
        label = field.get("label", key)
        if key not in data or _missing(data[key]):
            if field.get("required"):
                errors.append(f"{label} es obligatorio")
            continue
        if field["type"] == "table":
            rows, row_errors = _validate_table(field, data[key], label)
            errors.extend(row_errors)
            if not row_errors:
                cleaned[key] = rows
        else:
            value, error = _validate_scalar(field, data[key], label)
            if error:
                errors.append(error)
            else:
                cleaned[key] = value
    return cleaned, errors


def validate_field_definitions(fields: list[dict[str, Any]] | None) -> list[str]:
    """Extra semantic checks not covered by the Pydantic schema."""
    errors: list[str] = []
    seen: set[str] = set()
    for field in fields or []:
        key = field.get("key", "")
        if key in seen:
            errors.append(f"Clave de campo duplicada: {key}")
        seen.add(key)
        ftype = field.get("type")
        if ftype not in FIELD_TYPES:
            errors.append(f"Tipo de campo no soportado: {ftype}")
        if ftype == "dictionary" and not field.get("options") and not field.get("dictionary_id"):
            errors.append(f"El campo {field.get('label', key)} requiere opciones o un diccionario")
        if ftype != "dictionary" and field.get("dictionary_id"):
            label = field.get("label", key)
            errors.append(f"Solo los campos de tipo diccionario aceptan un diccionario: {label}")
        if ftype == "table":
            columns = field.get("columns") or []
            if not columns:
                errors.append(f"El campo {field.get('label', key)} requiere columnas")
            column_keys: set[str] = set()
            for column in columns:
                ckey = column.get("key", "")
                if ckey in column_keys:
                    errors.append(f"Columna duplicada en {key}: {ckey}")
                column_keys.add(ckey)
                ctype = column.get("type")
                if ctype not in TABLE_COLUMN_TYPES:
                    errors.append(f"Tipo de columna no soportado en {key}: {ctype}")
                if (
                    ctype == "dictionary"
                    and not column.get("options")
                    and not column.get("dictionary_id")
                ):
                    errors.append(f"La columna {ckey} de {key} requiere opciones o un diccionario")
    return errors
