"""Taxonomía (case definitions), casos y documentos."""

from __future__ import annotations

import json

from fastapi.testclient import TestClient

SCALAR_FIELDS = [
    {"key": "rif", "label": "RIF", "type": "text", "required": True, "order": 0},
    {"key": "monto", "label": "Monto", "type": "number", "order": 1},
    {"key": "fecha", "label": "Fecha", "type": "date", "order": 2},
    {"key": "fecha_hora", "label": "Fecha y hora", "type": "datetime", "order": 3},
    {
        "key": "tipo",
        "label": "Tipo",
        "type": "dictionary",
        "options": ["Contrato", "Poder"],
        "order": 4,
    },
    {"key": "activo", "label": "Activo", "type": "checkbox", "order": 5},
    {
        "key": "items",
        "label": "Items",
        "type": "table",
        "order": 6,
        "columns": [
            {"key": "concepto", "label": "Concepto", "type": "text", "required": True},
            {"key": "monto", "label": "Monto", "type": "number"},
        ],
    },
]


def _create_definition(client: TestClient, auth_headers: dict, nombre: str = "Proveedor") -> dict:
    r = client.post(
        "/api/v1/case-definitions",
        headers=auth_headers,
        json={
            "nombre": nombre,
            "descripcion": "Definición de prueba",
            "campos": SCALAR_FIELDS,
        },
    )
    assert r.status_code == 201, r.text
    return r.json()


def _create_category(
    client: TestClient, auth_headers: dict, definition_id: str, nombre: str = "Legal"
) -> dict:
    r = client.post(
        f"/api/v1/case-definitions/{definition_id}/categories",
        headers=auth_headers,
        json={
            "nombre": nombre,
            "campos": [
                {
                    "key": "tipo_documento",
                    "label": "Tipo de documento",
                    "type": "dictionary",
                    "required": True,
                    "options": ["Contrato", "Poder"],
                },
                {"key": "monto", "label": "Monto", "type": "number"},
            ],
        },
    )
    assert r.status_code == 201, r.text
    return r.json()


def _create_case(
    client: TestClient, auth_headers: dict, definition_id: str, codigo: str = "CASE-001"
) -> dict:
    r = client.post(
        "/api/v1/cases",
        headers=auth_headers,
        json={
            "definicion_id": definition_id,
            "codigo": codigo,
            "nombre": "Alimentos ABC",
            "datos": {
                "rif": "J-12345678-9",
                "monto": "1500.50",
                "fecha": "2024-03-15",
                "fecha_hora": "2024-03-15T10:30:00",
                "tipo": "Contrato",
                "activo": True,
                "items": [{"concepto": "Servicio", "monto": 250}],
            },
        },
    )
    assert r.status_code == 201, r.text
    return r.json()


def test_create_definition_with_all_field_types(client: TestClient, auth_headers: dict) -> None:
    definition = _create_definition(client, auth_headers)
    assert definition["nombre"] == "Proveedor"
    assert {f["type"] for f in definition["campos"]} == {
        "text",
        "number",
        "date",
        "datetime",
        "dictionary",
        "checkbox",
        "table",
    }
    assert definition["categorias"] == []


def test_duplicate_definition_name_is_409(client: TestClient, auth_headers: dict) -> None:
    _create_definition(client, auth_headers, "Cliente")
    r = client.post(
        "/api/v1/case-definitions",
        headers=auth_headers,
        json={"nombre": "Cliente", "campos": []},
    )
    assert r.status_code == 409


def test_invalid_field_definition_is_422(client: TestClient, auth_headers: dict) -> None:
    r = client.post(
        "/api/v1/case-definitions",
        headers=auth_headers,
        json={
            "nombre": "Inválida",
            "campos": [{"key": "x", "label": "X", "type": "dictionary"}],
        },
    )
    assert r.status_code == 422


def test_category_crud(client: TestClient, auth_headers: dict) -> None:
    definition = _create_definition(client, auth_headers)
    category = _create_category(client, auth_headers, definition["id"])
    assert category["nombre"] == "Legal"

    updated = client.patch(
        f"/api/v1/case-definitions/{definition['id']}/categories/{category['id']}",
        headers=auth_headers,
        json={"nombre": "Legal y societario", "orden": 2},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["nombre"] == "Legal y societario"

    detail = client.get(f"/api/v1/case-definitions/{definition['id']}", headers=auth_headers)
    assert detail.status_code == 200
    assert len(detail.json()["categorias"]) == 1

    assert (
        client.delete(
            f"/api/v1/case-definitions/{definition['id']}/categories/{category['id']}",
            headers=auth_headers,
        ).status_code
        == 204
    )


def test_update_can_clear_descriptions(client: TestClient, auth_headers: dict) -> None:
    definition = _create_definition(client, auth_headers)
    category = _create_category(client, auth_headers, definition["id"])

    cleared_definition = client.patch(
        f"/api/v1/case-definitions/{definition['id']}",
        headers=auth_headers,
        json={"descripcion": None},
    )
    assert cleared_definition.status_code == 200, cleared_definition.text
    assert cleared_definition.json()["descripcion"] is None

    with_description = client.patch(
        f"/api/v1/case-definitions/{definition['id']}/categories/{category['id']}",
        headers=auth_headers,
        json={"descripcion": "Documentos legales"},
    )
    assert with_description.status_code == 200, with_description.text
    assert with_description.json()["descripcion"] == "Documentos legales"

    cleared_category = client.patch(
        f"/api/v1/case-definitions/{definition['id']}/categories/{category['id']}",
        headers=auth_headers,
        json={"descripcion": None},
    )
    assert cleared_category.status_code == 200, cleared_category.text
    assert cleared_category.json()["descripcion"] is None


def test_create_case_validates_and_cleans_metadata(client: TestClient, auth_headers: dict) -> None:
    definition = _create_definition(client, auth_headers)
    case = _create_case(client, auth_headers, definition["id"])
    assert case["definicion_nombre"] == "Proveedor"
    assert case["datos"]["monto"] == 1500.5
    assert case["datos"]["items"] == [{"concepto": "Servicio", "monto": 250.0}]

    detail = client.get(f"/api/v1/cases/{case['id']}", headers=auth_headers)
    assert detail.status_code == 200
    body = detail.json()
    assert body["campos_definicion"][0]["key"] == "rif"
    assert body["categorias"] == []


def test_case_metadata_errors(client: TestClient, auth_headers: dict) -> None:
    definition = _create_definition(client, auth_headers)
    base = {
        "definicion_id": definition["id"],
        "codigo": "BAD-001",
        "nombre": "Caso inválido",
    }
    missing = client.post("/api/v1/cases", headers=auth_headers, json={**base, "datos": {}})
    assert missing.status_code == 400
    assert "RIF" in missing.json()["detail"]

    bad_type = client.post(
        "/api/v1/cases",
        headers=auth_headers,
        json={**base, "codigo": "BAD-002", "datos": {"rif": "X", "monto": "no-numero"}},
    )
    assert bad_type.status_code == 400
    assert "numérico" in bad_type.json()["detail"]

    unknown = client.post(
        "/api/v1/cases",
        headers=auth_headers,
        json={**base, "codigo": "BAD-003", "datos": {"rif": "X", "otro": 1}},
    )
    assert unknown.status_code == 400
    assert "desconocido" in unknown.json()["detail"].lower()


def test_duplicate_case_code_is_409(client: TestClient, auth_headers: dict) -> None:
    definition = _create_definition(client, auth_headers)
    payload = {
        "definicion_id": definition["id"],
        "codigo": "DUP-001",
        "nombre": "Caso duplicado",
        "datos": {"rif": "J-1"},
    }
    assert client.post("/api/v1/cases", headers=auth_headers, json=payload).status_code == 201
    assert client.post("/api/v1/cases", headers=auth_headers, json=payload).status_code == 409


def test_document_upload_list_download_delete(client: TestClient, auth_headers: dict) -> None:
    definition = _create_definition(client, auth_headers)
    category = _create_category(client, auth_headers, definition["id"])
    case = _create_case(client, auth_headers, definition["id"])

    upload = client.post(
        f"/api/v1/cases/{case['id']}/categories/{category['id']}/documents",
        headers=auth_headers,
        files={"file": ("contrato.pdf", b"%PDF-1.4 demo", "application/pdf")},
        data={
            "nombre": "Contrato firmado",
            "datos": json.dumps({"tipo_documento": "Contrato", "monto": 1200}),
        },
    )
    assert upload.status_code == 201, upload.text
    document = upload.json()
    assert document["categoria_nombre"] == "Legal"
    assert document["size_bytes"] > 0
    assert document["datos"]["monto"] == 1200

    listing = client.get(f"/api/v1/cases/{case['id']}/documents", headers=auth_headers)
    assert listing.status_code == 200
    assert len(listing.json()) == 1

    download = client.get(f"/api/v1/documents/{document['id']}/download", headers=auth_headers)
    assert download.status_code == 200
    assert download.content == b"%PDF-1.4 demo"

    deleted = client.delete(f"/api/v1/documents/{document['id']}", headers=auth_headers)
    assert deleted.status_code == 204
    assert client.get(f"/api/v1/cases/{case['id']}/documents", headers=auth_headers).json() == []


def test_document_metadata_and_extension_validation(client: TestClient, auth_headers: dict) -> None:
    definition = _create_definition(client, auth_headers)
    category = _create_category(client, auth_headers, definition["id"])
    case = _create_case(client, auth_headers, definition["id"])
    url = f"/api/v1/cases/{case['id']}/categories/{category['id']}/documents"

    bad_metadata = client.post(
        url,
        headers=auth_headers,
        files={"file": ("doc.pdf", b"data", "application/pdf")},
        data={"datos": json.dumps({"monto": 10})},
    )
    assert bad_metadata.status_code == 400
    assert "Tipo de documento" in bad_metadata.json()["detail"]

    blocked = client.post(
        url,
        headers=auth_headers,
        files={"file": ("virus.exe", b"MZ", "application/octet-stream")},
        data={"datos": json.dumps({"tipo_documento": "Contrato"})},
    )
    assert blocked.status_code == 400
    assert "Extensión no permitida" in blocked.json()["detail"]


def test_category_with_documents_cannot_be_deleted(client: TestClient, auth_headers: dict) -> None:
    definition = _create_definition(client, auth_headers)
    category = _create_category(client, auth_headers, definition["id"])
    case = _create_case(client, auth_headers, definition["id"])
    upload = client.post(
        f"/api/v1/cases/{case['id']}/categories/{category['id']}/documents",
        headers=auth_headers,
        files={"file": ("doc.pdf", b"%PDF-1.4 data", "application/pdf")},
        data={"datos": json.dumps({"tipo_documento": "Contrato"})},
    )
    assert upload.status_code == 201

    r = client.delete(
        f"/api/v1/case-definitions/{definition['id']}/categories/{category['id']}",
        headers=auth_headers,
    )
    assert r.status_code == 409
