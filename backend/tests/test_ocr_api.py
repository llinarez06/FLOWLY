"""OCR real con Tesseract sobre una imagen generada de un RIF."""

from __future__ import annotations

import io
import shutil

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont

from tests.helpers import setup_case, upload

pytestmark = pytest.mark.skipif(shutil.which("tesseract") is None, reason="tesseract no instalado")

LINES = [
    "REPUBLICA BOLIVARIANA DE VENEZUELA",
    "SENIAT",
    "REGISTRO UNICO DE INFORMACION FISCAL",
    "RIF: J-31234567-8",
    "ALIMENTOS ABC, C.A.",
    "FECHA DE INSCRIPCION: 15/01/2010",
    "FECHA DE VENCIMIENTO: 02/02/2029",
]


def _rif_png() -> bytes:
    font_path = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    font = ImageFont.truetype(font_path, 34)
    img = Image.new("RGB", (1500, 520), "white")
    draw = ImageDraw.Draw(img)
    for i, line in enumerate(LINES):
        draw.text((60, 40 + i * 64), line, fill="black", font=font)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_ocr_preview_reads_rif(client: TestClient, auth_headers: dict) -> None:
    r = client.post(
        "/api/v1/ocr/preview",
        headers=auth_headers,
        files={"file": ("rif.png", _rif_png(), "image/png")},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["tipo"] == "rif"
    assert body["numero"] == "J-31234567-8"
    assert body["fecha_vencimiento"] == "2029-02-02"
    assert body["confianza"] == "alta"
    assert body["metodo"] == "ocr"


def test_upload_with_ocr_sets_expiry_and_audits(client: TestClient, auth_headers: dict) -> None:
    ctx = setup_case(client, auth_headers)
    doc = upload(
        client,
        auth_headers,
        ctx["case"]["id"],
        ctx["categories"][1]["id"],
        name="rif.png",
        content=_rif_png(),
        extra={"ocr": "true"},
    )
    assert doc["ocr_estado"] == "completado"
    assert doc["ocr_tipo"] == "rif"
    assert doc["fecha_vencimiento"] == "2029-02-02"
    assert doc["vencimiento_origen"] == "ocr"

    trail = client.get(f"/api/v1/audit/documents/{doc['id']}/trail", headers=auth_headers).json()
    acciones = [e["accion"] for e in trail["eventos"]]
    assert acciones[:2] == ["documento.cargado", "documento.ocr"]

    # Una fecha manual prevalece sobre un nuevo OCR
    r = client.put(
        f"/api/v1/documents/{doc['id']}/expiry",
        headers=auth_headers,
        json={"fecha_vencimiento": "2030-01-01"},
    )
    assert r.json()["vencimiento_origen"] == "manual"
    r = client.post(f"/api/v1/documents/{doc['id']}/ocr", headers=auth_headers)
    assert r.status_code == 200
    assert r.json()["fecha_vencimiento"] == "2030-01-01"


def test_ocr_on_text_pdf_uses_digital_layer(client: TestClient, auth_headers: dict) -> None:
    import pypdfium2 as pdfium  # noqa: F401  (la imagen se convierte a PDF con Pillow)

    img = Image.open(io.BytesIO(_rif_png()))
    buf = io.BytesIO()
    img.save(buf, format="PDF")
    r = client.post(
        "/api/v1/ocr/preview",
        headers=auth_headers,
        files={"file": ("rif.pdf", buf.getvalue(), "application/pdf")},
    )
    assert r.status_code == 200, r.text
    assert r.json()["fecha_vencimiento"] == "2029-02-02"
