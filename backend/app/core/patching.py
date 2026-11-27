"""Sentinela para distinguir campos omitidos de valores ``None`` en PATCH.

Pydantic expone ``model_fields_set`` para saber si un campo vino en el JSON.
Los servicios usan ``UNSET`` como valor por defecto y solo actualizan cuando
el cliente envió explícitamente el campo (aunque sea con ``null``).
"""

from __future__ import annotations


class Unset:
    """Tipo del valor ``UNSET`` (no usar ``None`` para no confundir con vaciar)."""

    __slots__ = ()


UNSET = Unset()

__all__ = ["UNSET", "Unset"]
