"""Protección contra CSV Formula Injection (CWE-1236 / SEC-07)."""

from __future__ import annotations

_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def sanitize_csv_cell(value: object) -> object:
    """Neutraliza celdas de texto que puedan ejecutarse como fórmulas en Excel/Calc."""
    if value is None:
        return ""
    if isinstance(value, str):
        stripped = value.lstrip(" ")
        if value.startswith(_FORMULA_PREFIXES) or stripped.startswith(_FORMULA_PREFIXES):
            return "'" + value
        return value
    return value
