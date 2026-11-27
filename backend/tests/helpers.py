"""Utilidades compartidas por los tests de API."""

from __future__ import annotations

import io
import json
import uuid

from fastapi.testclient import TestClient

PDF = b"%PDF-1.4\n% demo\n"


def setup_case(client: TestClient, headers: dict[str, str]) -> dict:
    """Definición con metadata + 2 categorías, un expediente y un documento."""
    suffix = uuid.uuid4().hex[:6]
    definition = client.post(
        "/api/v1/case-definitions",
        headers=headers,
        json={
            "nombre": f"Proveedor {suffix}",
            "campos": [
                {"key": "rif", "label": "RIF", "type": "text", "required": True},
                {"key": "monto_credito", "label": "Monto de crédito", "type": "number"},
                {"key": "fecha_alta", "label": "Fecha de alta", "type": "date"},
                {
                    "key": "sector",
                    "label": "Sector",
                    "type": "dictionary",
                    "options": ["Alimentos", "Logística"],
                },
            ],
        },
    )
    assert definition.status_code == 201, definition.text
    d = definition.json()
    cats = []
    for nombre in ("Identidad", "Fiscal"):
        r = client.post(
            f"/api/v1/case-definitions/{d['id']}/categories",
            headers=headers,
            json={
                "nombre": nombre,
                "campos": [{"key": "fecha_vencimiento", "label": "Vencimiento", "type": "date"}],
            },
        )
        assert r.status_code == 201, r.text
        cats.append(r.json())
    case = client.post(
        "/api/v1/cases",
        headers=headers,
        json={
            "definicion_id": d["id"],
            "codigo": f"PROV-{suffix}",
            "nombre": "Alimentos ABC",
            "datos": {
                "rif": "J-31234567-8",
                "monto_credito": 15000,
                "fecha_alta": "2024-01-10",
                "sector": "Alimentos",
            },
        },
    )
    assert case.status_code == 201, case.text
    return {"definition": d, "categories": cats, "case": case.json()}


def upload(
    client: TestClient,
    headers: dict[str, str],
    case_id: str,
    category_id: str,
    *,
    name: str = "rif.pdf",
    content: bytes = PDF,
    datos: dict | None = None,
    extra: dict | None = None,
) -> dict:
    r = client.post(
        f"/api/v1/cases/{case_id}/categories/{category_id}/documents",
        headers=headers,
        files={"file": (name, io.BytesIO(content), "application/octet-stream")},
        data={"datos": json.dumps(datos or {}), **(extra or {})},
    )
    assert r.status_code == 201, r.text
    return r.json()
