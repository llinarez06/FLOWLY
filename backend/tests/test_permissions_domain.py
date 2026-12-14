"""Pure domain tests — no DB, no network."""

from __future__ import annotations

from app.core.security import validate_password_strength
from app.domain.permissions import CATALOG, CATALOG_BY_MODULE, catalog_as_dict, is_known


def test_catalog_has_expected_core_modules() -> None:
    modules = {m.module for m in CATALOG}
    for expected in (
        "usuarios",
        "rbac",
        "taxonomia",
        "entidades",
        "diccionarios",
        "documentos",
        "productos",
        "tareas",
        "alertas",
        "rrhh",
        "pagos",
    ):
        assert expected in modules, f"Falta modulo {expected}"


def test_is_known_matches_catalog() -> None:
    assert is_known("documentos", "crear") is True
    assert is_known("documentos", "inventar_accion") is False
    assert is_known("modulo_inexistente", "crear") is False


def test_catalog_dict_shape() -> None:
    data = catalog_as_dict()
    expected_keys = {"module", "label", "actions", "section", "description"}
    assert all(set(entry.keys()) == expected_keys for entry in data)


def test_password_strength_rules() -> None:
    assert validate_password_strength("StrongPass!2026") == []
    assert validate_password_strength("CaracasIKhsjwi2409.") == []
    assert validate_password_strength("CaracasSolVerde2026!") == []

    weak_short = validate_password_strength("short1")
    assert weak_short, "una password corta y simple debe fallar"

    for trivial in (
        "Caracas123!",
        "Caracas2026.",
        "Flowly2026!",
        "ChangeMe123!",
        "CaracasVenezuela2026!",
    ):
        errs = validate_password_strength(trivial)
        assert "es una contraseña común o fácil de adivinar" in errs, trivial


def test_catalog_by_module_index() -> None:
    for m in CATALOG:
        assert CATALOG_BY_MODULE[m.module] is m
