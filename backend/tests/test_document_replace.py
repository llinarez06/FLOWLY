"""Actualización de un documento desde el panel: vista previa, reemplazo y versiones."""

from __future__ import annotations

import io
from datetime import date, timedelta

from fastapi.testclient import TestClient
from PIL import Image

from tests.helpers import PDF, setup_case, upload


def _png() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (40, 24), (13, 148, 136)).save(buffer, format="PNG")
    return buffer.getvalue()


def _replace(
    client: TestClient,
    headers: dict[str, str],
    document_id: str,
    fecha: date,
    *,
    name: str = "rif-2027.png",
    content: bytes | None = None,
):
    return client.post(
        f"/api/v1/documents/{document_id}/replace",
        headers=headers,
        files={"file": (name, io.BytesIO(content or _png()), "application/octet-stream")},
        data={"fecha_vencimiento": fecha.isoformat()},
    )


def test_replace_keeps_history_and_resets_review(client: TestClient, auth_headers: dict) -> None:
    ctx = setup_case(client, auth_headers)
    case_id, cat = ctx["case"]["id"], ctx["categories"][0]["id"]
    today = date.today()
    original = upload(
        client,
        auth_headers,
        case_id,
        cat,
        name="rif-vencido.pdf",
        extra={"fecha_vencimiento": (today - timedelta(days=10)).isoformat()},
    )
    assert original["version"] == 1

    nueva_fecha = today + timedelta(days=365)
    r = _replace(client, auth_headers, original["id"], nueva_fecha)
    assert r.status_code == 200, r.text
    updated = r.json()
    assert updated["version"] == 2
    assert updated["file_name"] == "rif-2027.png"
    assert updated["mime_type"] == "image/png"
    assert updated["fecha_vencimiento"] == nueva_fecha.isoformat()
    assert updated["vencimiento_origen"] == "manual"
    assert updated["estado_revision"] == "pendiente"
    assert updated["sha256"] != original["sha256"]

    # La vista previa entrega el archivo nuevo en línea.
    preview = client.get(f"/api/v1/documents/{original['id']}/preview", headers=auth_headers)
    assert preview.status_code == 200, preview.text
    assert preview.headers["content-type"] == "image/png"
    assert preview.headers["content-disposition"].startswith("inline;")
    assert preview.content[:8] == b"\x89PNG\r\n\x1a\n"

    # El archivo anterior queda como versión 1, descargable.
    versions = client.get(f"/api/v1/documents/{original['id']}/versions", headers=auth_headers)
    assert versions.status_code == 200
    [v1] = versions.json()
    assert v1["version"] == 1
    assert v1["file_name"] == "rif-vencido.pdf"
    assert v1["sha256"] == original["sha256"]
    assert v1["fecha_vencimiento"] == (today - timedelta(days=10)).isoformat()
    old = client.get(
        f"/api/v1/documents/{original['id']}/versions/1/download", headers=auth_headers
    )
    assert old.status_code == 200
    assert old.content == PDF

    # Queda trazado en auditoría con el antes y el después.
    trail = client.get(f"/api/v1/audit/documents/{original['id']}/trail", headers=auth_headers)
    assert trail.status_code == 200
    acciones = [e["accion"] for e in trail.json()["eventos"]]
    assert "documento.actualizado" in acciones
    assert "documento.previsualizado" in acciones

    # La alerta ya lo muestra vigente.
    alerts = client.get(
        f"/api/v1/alerts/expiring?dias=3650&caso_id={case_id}", headers=auth_headers
    ).json()
    [item] = alerts["items"]
    assert item["nivel"] == "vigente"
    assert item["version"] == 2
    assert item["mime_type"] == "image/png"


def test_replace_requires_future_expiry(client: TestClient, auth_headers: dict) -> None:
    ctx = setup_case(client, auth_headers)
    doc = upload(client, auth_headers, ctx["case"]["id"], ctx["categories"][0]["id"])
    for fecha in (date.today(), date.today() - timedelta(days=1)):
        r = _replace(client, auth_headers, doc["id"], fecha)
        assert r.status_code == 400
        assert "posterior a hoy" in r.json()["detail"]
    r = client.post(
        f"/api/v1/documents/{doc['id']}/replace",
        headers=auth_headers,
        files={"file": ("x.png", io.BytesIO(_png()), "image/png")},
    )
    assert r.status_code == 422
    assert client.get(f"/api/v1/documents/{doc['id']}", headers=auth_headers).json()["version"] == 1


def test_replace_rejects_disguised_file(client: TestClient, auth_headers: dict) -> None:
    ctx = setup_case(client, auth_headers)
    doc = upload(client, auth_headers, ctx["case"]["id"], ctx["categories"][0]["id"])
    r = _replace(
        client,
        auth_headers,
        doc["id"],
        date.today() + timedelta(days=30),
        name="rif.png",
        content=b"MZ\x90\x00 ejecutable disfrazado",
    )
    assert r.status_code == 400
    assert client.get(f"/api/v1/documents/{doc['id']}/versions", headers=auth_headers).json() == []


def test_preview_unsupported_format(client: TestClient, auth_headers: dict) -> None:
    ctx = setup_case(client, auth_headers)
    doc = upload(
        client,
        auth_headers,
        ctx["case"]["id"],
        ctx["categories"][0]["id"],
        name="nota.txt",
        content=b"texto plano",
    )
    r = client.get(f"/api/v1/documents/{doc['id']}/preview", headers=auth_headers)
    assert r.status_code == 415


def test_replace_needs_versionar_permission(
    client: TestClient, auth_headers: dict, make_user
) -> None:
    ctx = setup_case(client, auth_headers)
    doc = upload(client, auth_headers, ctx["case"]["id"], ctx["categories"][0]["id"])
    _, _, lector = make_user("lector", {"documentos": ["leer", "descargar"]})
    assert client.get(f"/api/v1/documents/{doc['id']}/preview", headers=lector).status_code == 200
    r = _replace(client, lector, doc["id"], date.today() + timedelta(days=30))
    assert r.status_code == 403
    _, _, sin_descarga = make_user("consulta", {"documentos": ["leer"]})
    r = client.get(f"/api/v1/documents/{doc['id']}/preview", headers=sin_descarga)
    assert r.status_code == 403


def test_delete_removes_all_versions(client: TestClient, auth_headers: dict) -> None:
    ctx = setup_case(client, auth_headers)
    doc = upload(client, auth_headers, ctx["case"]["id"], ctx["categories"][0]["id"])
    assert _replace(client, auth_headers, doc["id"], date.today() + timedelta(days=9)).status_code
    r = client.delete(f"/api/v1/documents/{doc['id']}", headers=auth_headers)
    assert r.status_code == 204
    assert client.get(f"/api/v1/documents/{doc['id']}", headers=auth_headers).status_code == 404
