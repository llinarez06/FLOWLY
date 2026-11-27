"""Alertas de vencimiento, reportes personalizados, dashboard y auditoría."""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from tests.helpers import setup_case, upload


def test_expiring_alerts_levels(client: TestClient, auth_headers: dict) -> None:
    ctx = setup_case(client, auth_headers)
    case_id, cat = ctx["case"]["id"], ctx["categories"][0]["id"]
    today = date.today()
    venc = upload(
        client,
        auth_headers,
        case_id,
        cat,
        name="a.pdf",
        datos={"fecha_vencimiento": (today - timedelta(days=3)).isoformat()},
    )
    crit = upload(
        client,
        auth_headers,
        case_id,
        cat,
        name="b.pdf",
        extra={"fecha_vencimiento": (today + timedelta(days=5)).isoformat()},
    )
    upload(
        client,
        auth_headers,
        case_id,
        cat,
        name="c.pdf",
        extra={"fecha_vencimiento": (today + timedelta(days=200)).isoformat()},
    )
    assert venc["vencimiento_origen"] == "metadata"
    assert crit["vencimiento_origen"] == "manual"

    r = client.get(f"/api/v1/alerts/expiring?dias=30&caso_id={case_id}", headers=auth_headers)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["total"] == 2
    assert body["resumen"]["vencido"] == 1 and body["resumen"]["critico"] == 1
    assert [i["nivel"] for i in body["items"]] == ["vencido", "critico"]
    assert body["items"][1]["dias_restantes"] == 5


def test_custom_report_on_metadata(client: TestClient, auth_headers: dict) -> None:
    ctx = setup_case(client, auth_headers)
    def_id = ctx["definition"]["id"]
    client.post(
        "/api/v1/cases",
        headers=auth_headers,
        json={
            "definicion_id": def_id,
            "codigo": f"X-{def_id[:6]}",
            "nombre": "Logística Andina",
            "datos": {"rif": "J-1", "monto_credito": 500, "sector": "Logística"},
        },
    )

    fields = client.get(
        f"/api/v1/reports/fields?fuente=casos&definicion_caso_id={def_id}", headers=auth_headers
    ).json()
    ids = {f["id"]: f["tipo"] for f in fields["campos"]}
    assert ids["datos.monto_credito"] == "numero" and ids["datos.fecha_alta"] == "fecha"

    run = client.post(
        "/api/v1/reports/run",
        headers=auth_headers,
        json={
            "fuente": "casos",
            "definicion_caso_id": def_id,
            "config": {
                "columnas": ["codigo", "nombre", "datos.sector", "datos.monto_credito"],
                "filtros": [{"campo": "datos.monto_credito", "operador": "gte", "valor": 1000}],
                "orden": {"campo": "datos.monto_credito", "direccion": "desc"},
            },
        },
    )
    assert run.status_code == 200, run.text
    result = run.json()
    assert result["total"] == 1
    assert result["filas"][0][1] == "Alimentos ABC"
    assert result["filas"][0][3] == 15000

    grouped = client.post(
        "/api/v1/reports/run",
        headers=auth_headers,
        json={
            "fuente": "casos",
            "definicion_caso_id": def_id,
            "config": {
                "agrupar_por": "datos.sector",
                "agregacion": {"tipo": "suma", "campo": "datos.monto_credito"},
            },
        },
    ).json()
    assert dict(map(tuple, grouped["filas"])) == {"Alimentos": 15000, "Logística": 500}

    injection = client.post(
        "/api/v1/reports/run",
        headers=auth_headers,
        json={"fuente": "casos", "config": {"columnas": ["datos.x'); DROP TABLE casos;--"]}},
    )
    assert injection.status_code == 400

    saved = client.post(
        "/api/v1/reports/definitions",
        headers=auth_headers,
        json={
            "nombre": "Créditos altos",
            "fuente": "casos",
            "definicion_caso_id": def_id,
            "config": {
                "columnas": ["codigo"],
                "filtros": [{"campo": "datos.monto_credito", "operador": "gt", "valor": 0}],
            },
        },
    )
    assert saved.status_code == 201, saved.text

    csv = client.post(
        "/api/v1/reports/export?nombre=creditos",
        headers=auth_headers,
        json={
            "fuente": "casos",
            "definicion_caso_id": def_id,
            "config": {"columnas": ["codigo", "datos.monto_credito"]},
        },
    )
    assert csv.status_code == 200
    assert csv.text.splitlines()[0].lstrip("﻿") == "Código;Monto de crédito"


def test_documents_report_with_case_metadata(client: TestClient, auth_headers: dict) -> None:
    ctx = setup_case(client, auth_headers)
    upload(
        client,
        auth_headers,
        ctx["case"]["id"],
        ctx["categories"][0]["id"],
        extra={"fecha_vencimiento": (date.today() + timedelta(days=10)).isoformat()},
    )
    r = client.post(
        "/api/v1/reports/run",
        headers=auth_headers,
        json={
            "fuente": "documentos",
            "definicion_caso_id": ctx["definition"]["id"],
            "config": {
                "columnas": ["nombre", "caso.datos.rif", "dias_para_vencer"],
                "filtros": [{"campo": "fecha_vencimiento", "operador": "next_days", "valor": 30}],
            },
        },
    )
    assert r.status_code == 200, r.text
    assert r.json()["filas"] == [["rif.pdf", "J-31234567-8", 10]]


def test_dashboard_has_strategic_and_operational(client: TestClient, auth_headers: dict) -> None:
    ctx = setup_case(client, auth_headers)
    upload(client, auth_headers, ctx["case"]["id"], ctx["categories"][0]["id"])
    r = client.get("/api/v1/reports/dashboard?dias=14", headers=auth_headers)
    assert r.status_code == 200, r.text
    body = r.json()
    est, op = body["estrategico"], body["operativo"]
    assert est["documentos_total"] >= 1
    assert any(c["expedientes"] >= 1 for c in est["completitud_por_definicion"])
    assert len(est["crecimiento_mensual"]) == 6
    assert len(op["actividad_diaria"]) == 14
    assert op["actividad_diaria"][-1]["cargas"] >= 1


def test_audit_chain_is_immutable_and_verifiable(
    client: TestClient, auth_headers: dict, db
) -> None:
    ctx = setup_case(client, auth_headers)
    doc = upload(client, auth_headers, ctx["case"]["id"], ctx["categories"][0]["id"])
    dl = client.get(f"/api/v1/documents/{doc['id']}/download", headers=auth_headers)
    assert dl.status_code == 200 and dl.content.startswith(b"%PDF")
    assert "attachment" in dl.headers["content-disposition"]
    integ = client.post(
        f"/api/v1/documents/{doc['id']}/verify-integrity", headers=auth_headers
    ).json()
    assert integ["integro"] is True

    client.get(f"/api/v1/cases/{ctx['case']['id']}", headers=auth_headers)
    client.get(f"/api/v1/cases/{ctx['case']['id']}", headers=auth_headers)  # no duplica
    trail = client.get(
        f"/api/v1/audit/cases/{ctx['case']['id']}/trail", headers=auth_headers
    ).json()
    acciones = [e["accion"] for e in trail["eventos"]]
    assert acciones.count("caso.consultado") == 1
    assert "documento.descargado" in acciones
    assert trail["eventos"][0]["ip"] is not None

    verify = client.get("/api/v1/audit/verify", headers=auth_headers).json()
    assert verify["integra"] is True and verify["eventos_verificados"] >= 5

    with pytest.raises(DBAPIError, match="append-only"):
        db.execute(text("UPDATE auditoria_eventos SET descripcion = 'x'"))
    db.rollback()
    with pytest.raises(DBAPIError, match="append-only"):
        db.execute(text("DELETE FROM auditoria_eventos"))
    db.rollback()


def test_blocked_upload_is_audited(client: TestClient, auth_headers: dict) -> None:
    ctx = setup_case(client, auth_headers)
    r = client.post(
        f"/api/v1/cases/{ctx['case']['id']}/categories/{ctx['categories'][0]['id']}/documents",
        headers=auth_headers,
        files={"file": ("factura.pdf", b"MZ\x90\x00", "application/pdf")},
        data={"datos": "{}"},
    )
    assert r.status_code == 400
    events = client.get(
        f"/api/v1/audit/events?caso_id={ctx['case']['id']}", headers=auth_headers
    ).json()
    assert events[0]["accion"] == "documento.rechazado_seguridad"
