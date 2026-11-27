"""Parser de cédula y RIF (dominio puro)."""

from __future__ import annotations

from datetime import date

from app.domain.id_documents import parse_id_document

CEDULA = """
REPUBLICA BOLIVARIANA DE VENEZUELA
CEDULA DE IDENTIDAD
V 14.523.987
APELLIDOS PEREZ GONZALEZ
NOMBRES ANA MARIA
F. NACIMIENTO 12/04/1985   EDO. CIVIL S
F. EXPEDICION 03/2019   F. VENCIMIENTO 03/2029
VENEZOLANO
"""

RIF = """
SENIAT  REGISTRO ÚNICO DE INFORMACIÓN FISCAL
RIF: J-31234567-8
ALIMENTOS ABC, C.A.
FECHA DE INSCRIPCIÓN: 15/01/2010
FECHA DE ÚLTIMA ACTUALIZACIÓN: 02/02/2026
FECHA DE VENCIMIENTO: 02/02/2029
"""


def test_cedula_with_month_year_expiry() -> None:
    r = parse_id_document(CEDULA, today=date(2026, 11, 23))
    assert r.tipo == "cedula"
    assert r.numero == "V-14.523.987"
    assert r.fecha_vencimiento == date(2029, 3, 31)  # último día del mes
    assert r.fecha_expedicion == date(2019, 3, 31)
    assert r.confianza == "alta"
    assert r.advertencias == []


def test_rif_with_full_date() -> None:
    r = parse_id_document(RIF, today=date(2026, 11, 23))
    assert r.tipo == "rif"
    assert r.numero == "J-31234567-8"
    assert r.fecha_vencimiento == date(2029, 2, 2)
    assert r.confianza == "alta"


def test_ocr_noise_in_dates_is_corrected() -> None:
    noisy = RIF.replace("02/02/2029", "O2/O2/2O29")
    r = parse_id_document(noisy, today=date(2026, 11, 23))
    assert r.fecha_vencimiento == date(2029, 2, 2)


def test_fallback_takes_latest_date_with_medium_confidence() -> None:
    text = "CEDULA DE IDENTIDAD V-9.876.543 12/04/1980 05/2018 05/2028"
    r = parse_id_document(text, today=date(2026, 1, 1))
    assert r.tipo == "cedula"
    assert r.fecha_vencimiento == date(2028, 5, 31)
    assert r.confianza == "media"
    assert r.advertencias


def test_expired_document_is_flagged() -> None:
    r = parse_id_document(RIF.replace("02/02/2029", "02/02/2025"), today=date(2026, 11, 23))
    assert "El documento está vencido" in r.advertencias


def test_unknown_document_without_dates() -> None:
    r = parse_id_document("factura comercial sin datos")
    assert r.tipo == "desconocido"
    assert r.fecha_vencimiento is None
    assert r.confianza == "baja"


def test_written_month_dates() -> None:
    r = parse_id_document(
        "REGISTRO UNICO DE INFORMACION FISCAL RIF V-12345678-9 válido hasta 15 de marzo de 2027"
    )
    assert r.fecha_vencimiento == date(2027, 3, 15)


def test_real_venezuelan_cedula_dates_above_labels() -> None:
    raw = """
    V 25.869.858
    APELLIDOS LINAREZ CHAURAN
    NOMBRES LUIS JOSE
    24-06-98 SOLTERO
    F. NACIMIENTO EDO CIVIL
    18-10-19 10-2029
    APEDICIÓN Fo VENCE
    VENEZOLANO
    """
    r = parse_id_document(raw, today=date(2026, 12, 1))
    assert r.tipo == "cedula"
    assert r.numero == "V-25.869.858"
    assert r.fecha_expedicion == date(2019, 10, 18)
    assert r.fecha_vencimiento == date(2029, 10, 31)
    assert r.confianza == "alta"
    assert r.advertencias == []
