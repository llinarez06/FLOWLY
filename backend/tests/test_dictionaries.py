"""Diccionarios documentales: listas reutilizables para campos desplegables."""

from __future__ import annotations

from fastapi.testclient import TestClient


def _create_dictionary(
    client: TestClient,
    auth_headers: dict,
    *,
    nombre: str = "Tipo de documento",
    values: list[str] | None = None,
) -> dict:
    values = values or ["Contrato", "Poder", "Acta constitutiva"]
    response = client.post(
        "/api/v1/dictionaries",
        headers=auth_headers,
        json={
            "nombre": nombre,
            "descripcion": "Documentos soportados",
            "items": [
                {"valor": value, "orden": index, "activo": True}
                for index, value in enumerate(values)
            ],
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_dictionary_crud_and_item_replacement(client: TestClient, auth_headers: dict) -> None:
    dictionary = _create_dictionary(client, auth_headers)
    assert [item["valor"] for item in dictionary["items"]] == [
        "Contrato",
        "Poder",
        "Acta constitutiva",
    ]

    updated = client.patch(
        f"/api/v1/dictionaries/{dictionary['id']}",
        headers=auth_headers,
        json={
            "descripcion": None,
            "items": [
                {"valor": "Contrato", "orden": 0},
                {"valor": "Certificado", "orden": 1},
            ],
        },
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["descripcion"] is None
    assert [item["valor"] for item in updated.json()["items"]] == [
        "Contrato",
        "Certificado",
    ]

    duplicate = client.post(
        "/api/v1/dictionaries",
        headers=auth_headers,
        json={
            "nombre": "Duplicado",
            "items": [{"valor": "Uno"}, {"valor": "uno"}],
        },
    )
    assert duplicate.status_code == 422

    assert (
        client.delete(f"/api/v1/dictionaries/{dictionary['id']}", headers=auth_headers).status_code
        == 204
    )
    listing = client.get("/api/v1/dictionaries", headers=auth_headers)
    assert listing.status_code == 200
    assert listing.json()[0]["activo"] is False


def test_case_definition_and_metadata_use_dictionary(
    client: TestClient, auth_headers: dict
) -> None:
    dictionary = _create_dictionary(client, auth_headers)
    definition = client.post(
        "/api/v1/case-definitions",
        headers=auth_headers,
        json={
            "nombre": "Proveedor con diccionario",
            "campos": [
                {
                    "key": "tipo_documento",
                    "label": "Tipo de documento",
                    "type": "dictionary",
                    "required": True,
                    "dictionary_id": dictionary["id"],
                }
            ],
        },
    )
    assert definition.status_code == 201, definition.text
    assert definition.json()["campos"][0]["dictionary_id"] == dictionary["id"]
    assert definition.json()["campos"][0]["options"] == []

    missing = client.post(
        "/api/v1/case-definitions",
        headers=auth_headers,
        json={
            "nombre": "Proveedor con diccionario inexistente",
            "campos": [
                {
                    "key": "tipo_documento",
                    "label": "Tipo de documento",
                    "type": "dictionary",
                    "dictionary_id": "11111111-1111-1111-1111-111111111111",
                }
            ],
        },
    )
    assert missing.status_code == 400
    assert "Diccionario no encontrado" in missing.json()["detail"]

    valid = client.post(
        "/api/v1/cases",
        headers=auth_headers,
        json={
            "definicion_id": definition.json()["id"],
            "codigo": "DICT-001",
            "nombre": "Caso con diccionario",
            "datos": {"tipo_documento": "Poder"},
        },
    )
    assert valid.status_code == 201, valid.text

    invalid = client.post(
        "/api/v1/cases",
        headers=auth_headers,
        json={
            "definicion_id": definition.json()["id"],
            "codigo": "DICT-002",
            "nombre": "Caso inválido",
            "datos": {"tipo_documento": "No existe"},
        },
    )
    assert invalid.status_code == 400
    assert "opciones permitidas" in invalid.json()["detail"]
