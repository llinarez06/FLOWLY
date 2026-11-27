"""Bandeja de tareas, revisión de documentos y workflow BPM de punta a punta."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.domain.workflow import validate_definition
from tests.helpers import setup_case, upload

OPERADOR = {"tareas": ["leer", "editar"], "documentos": ["leer"], "entidades": ["leer"]}


def _wf_payload(rol_id: str, user_id: str) -> dict:
    return {
        "nombre": "Validación de proveedor",
        "descripcion": "Revisión documental y aprobación",
        "paso_inicial": "revision",
        "pasos": [
            {
                "key": "revision",
                "nombre": "Revisión documental",
                "tipo": "revision",
                "asignacion": {"tipo": "rol", "id": rol_id},
                "sla_horas": 24,
                "prioridad": "alta",
                "acciones": [
                    {"key": "conforme", "etiqueta": "Conforme", "destino": "aprobacion"},
                    {
                        "key": "rechazar",
                        "etiqueta": "Rechazar",
                        "destino": "__fin__",
                        "resultado": "rechazado",
                        "requiere_comentario": True,
                    },
                ],
            },
            {
                "key": "aprobacion",
                "nombre": "Aprobación del gerente",
                "tipo": "aprobacion",
                "asignacion": {"tipo": "usuario", "id": user_id},
                "sla_horas": 48,
                "acciones": [
                    {
                        "key": "aprobar",
                        "etiqueta": "Aprobar",
                        "destino": "__fin__",
                        "resultado": "aprobado",
                    },
                    {
                        "key": "devolver",
                        "etiqueta": "Devolver",
                        "destino": "revision",
                        "requiere_comentario": True,
                    },
                ],
            },
        ],
    }


def test_workflow_definition_validation() -> None:
    pasos = [
        {
            "key": "a",
            "nombre": "A",
            "asignacion": {"tipo": "iniciador"},
            "acciones": [{"key": "ok", "destino": "b"}],
        },
        {
            "key": "b",
            "nombre": "B",
            "asignacion": {"tipo": "rol"},
            "acciones": [{"key": "ok", "destino": "a"}],
        },
        {
            "key": "c",
            "nombre": "C",
            "asignacion": {"tipo": "iniciador"},
            "acciones": [{"key": "ok", "destino": "zzz"}],
        },
    ]
    errors = validate_definition(pasos, "a")
    assert any("seleccione el rol" in e for e in errors)
    assert any("inexistente «zzz»" in e for e in errors)

    loop = [
        {
            "key": "a",
            "nombre": "A",
            "asignacion": {"tipo": "iniciador"},
            "acciones": [{"key": "ok", "destino": "a"}],
        },
        {
            "key": "b",
            "nombre": "B",
            "asignacion": {"tipo": "iniciador"},
            "acciones": [{"key": "ok", "destino": "__fin__"}],
        },
    ]
    errors = validate_definition(loop, "a")
    assert any("inalcanzables" in e for e in errors)
    assert any("fin del proceso" in e for e in errors)


def test_review_task_flow(client: TestClient, auth_headers: dict, make_user) -> None:
    ctx = setup_case(client, auth_headers)
    doc = upload(client, auth_headers, ctx["case"]["id"], ctx["categories"][0]["id"])
    analista, _, h_analista = make_user("analista", OPERADOR)

    r = client.post(
        "/api/v1/tasks/review",
        headers=auth_headers,
        json={
            "documento_id": doc["id"],
            "asignado_usuario_id": str(analista.id),
            "prioridad": "alta",
            "instrucciones": "Verificar vigencia",
        },
    )
    assert r.status_code == 201, r.text
    task = r.json()
    assert task["tipo"] == "revision_documento"
    assert task["asignado_usuario_nombre"] == "Analista"
    dup = client.post(
        "/api/v1/tasks/review",
        headers=auth_headers,
        json={"documento_id": doc["id"], "asignado_usuario_id": str(analista.id)},
    )
    assert dup.status_code == 409

    doc_now = client.get(f"/api/v1/documents/{doc['id']}", headers=auth_headers).json()
    assert doc_now["estado_revision"] == "en_revision"

    inbox = client.get("/api/v1/tasks", headers=h_analista).json()
    assert [t["id"] for t in inbox] == [task["id"]]
    summary = client.get("/api/v1/tasks/summary", headers=h_analista).json()
    assert summary["mias"] == 1

    no_comment = client.post(
        f"/api/v1/tasks/{task['id']}/complete", headers=h_analista, json={"accion": "rechazar"}
    )
    assert no_comment.status_code == 400
    done = client.post(
        f"/api/v1/tasks/{task['id']}/complete",
        headers=h_analista,
        json={"accion": "aprobar", "comentario": "Vigente"},
    )
    assert done.status_code == 200, done.text
    assert done.json()["estado"] == "completada"
    doc_now = client.get(f"/api/v1/documents/{doc['id']}", headers=auth_headers).json()
    assert doc_now["estado_revision"] == "aprobado"
    assert client.get("/api/v1/tasks", headers=h_analista).json() == []

    trail = client.get(f"/api/v1/audit/documents/{doc['id']}/trail", headers=auth_headers).json()
    actores = {a["actor_nombre"]: a for a in trail["actores"]}
    assert actores["Analista"]["reviso"] is True
    assert actores["Analista"]["acciones"]["tarea.completada"] == 1


def test_bpm_workflow_with_role_queue(client: TestClient, auth_headers: dict, make_user) -> None:
    ctx = setup_case(client, auth_headers)
    doc = upload(client, auth_headers, ctx["case"]["id"], ctx["categories"][0]["id"])
    _revisor, rol_revisor, h_revisor = make_user("revisor", OPERADOR)
    gerente, _, h_gerente = make_user("gerente", OPERADOR)
    _otro, _, h_otro = make_user("otro", OPERADOR)

    wf = client.post(
        "/api/v1/workflows",
        headers=auth_headers,
        json=_wf_payload(str(rol_revisor.id), str(gerente.id)),
    )
    assert wf.status_code == 201, wf.text
    wf_id = wf.json()["id"]

    inst = client.post(
        "/api/v1/workflows/instances",
        headers=auth_headers,
        json={"workflow_id": wf_id, "caso_id": ctx["case"]["id"], "documento_id": doc["id"]},
    )
    assert inst.status_code == 201, inst.text
    inst_id = inst.json()["id"]
    assert inst.json()["paso_actual"] == "revision"
    again = client.post(
        "/api/v1/workflows/instances",
        headers=auth_headers,
        json={"workflow_id": wf_id, "caso_id": ctx["case"]["id"], "documento_id": doc["id"]},
    )
    assert again.status_code == 409

    # Paso 1 en la cola del rol: el revisor lo ve, otro usuario no.
    cola = client.get("/api/v1/tasks?alcance=cola", headers=h_revisor).json()
    assert len(cola) == 1 and cola[0]["asignado_rol_nombre"] == rol_revisor.name
    task1 = cola[0]
    assert task1["vence_en"] is not None and task1["prioridad"] == "alta"
    forbidden = client.post(
        f"/api/v1/tasks/{task1['id']}/complete", headers=h_otro, json={"accion": "conforme"}
    )
    assert forbidden.status_code == 403

    claimed = client.post(f"/api/v1/tasks/{task1['id']}/claim", headers=h_revisor).json()
    assert claimed["estado"] == "en_progreso"
    r = client.post(
        f"/api/v1/tasks/{task1['id']}/complete", headers=h_revisor, json={"accion": "conforme"}
    )
    assert r.status_code == 200, r.text

    # Paso 2 en la bandeja personal del gerente: devuelve con comentario.
    mias = client.get("/api/v1/tasks?alcance=mias", headers=h_gerente).json()
    assert len(mias) == 1 and mias[0]["paso_key"] == "aprobacion"
    r = client.post(
        f"/api/v1/tasks/{mias[0]['id']}/complete",
        headers=h_gerente,
        json={"accion": "devolver", "comentario": "Falta firma"},
    )
    assert r.status_code == 200, r.text

    # Vuelve a la cola de revisión; esta vez se completa sin tomarla antes.
    cola = client.get("/api/v1/tasks?alcance=cola", headers=h_revisor).json()
    assert len(cola) == 1
    client.post(
        f"/api/v1/tasks/{cola[0]['id']}/complete", headers=h_revisor, json={"accion": "conforme"}
    )
    mias = client.get("/api/v1/tasks?alcance=mias", headers=h_gerente).json()
    r = client.post(
        f"/api/v1/tasks/{mias[0]['id']}/complete", headers=h_gerente, json={"accion": "aprobar"}
    )
    assert r.status_code == 200

    detail = client.get(f"/api/v1/workflows/instances/{inst_id}", headers=auth_headers).json()
    assert detail["estado"] == "completado"
    assert [t["paso_key"] for t in detail["tareas"]] == [
        "revision",
        "aprobacion",
        "revision",
        "aprobacion",
    ]
    doc_now = client.get(f"/api/v1/documents/{doc['id']}", headers=auth_headers).json()
    assert doc_now["estado_revision"] == "aprobado"
    assert doc_now["revisado_por"] == str(gerente.id)

    trail = client.get(
        f"/api/v1/audit/cases/{ctx['case']['id']}/trail", headers=auth_headers
    ).json()
    acciones = [e["accion"] for e in trail["eventos"]]
    for esperado in (
        "caso.creado",
        "documento.cargado",
        "workflow.iniciado",
        "tarea.tomada",
        "workflow.avanzado",
        "workflow.finalizado",
        "documento.revisado",
    ):
        assert esperado in acciones
    nombres = {a["actor_nombre"] for a in trail["actores"] if a["reviso"]}
    assert {"Revisor", "Gerente"} <= nombres


def test_reassign_requires_permission(client: TestClient, auth_headers: dict, make_user) -> None:
    ctx = setup_case(client, auth_headers)
    a, _, h_a = make_user("ana", {**OPERADOR, "tareas": ["leer", "editar", "crear"]})
    b, _, _ = make_user("beto", OPERADOR)
    t = client.post(
        "/api/v1/tasks",
        headers=h_a,
        json={
            "titulo": "Llamar al proveedor",
            "caso_id": ctx["case"]["id"],
            "asignado_usuario_id": str(a.id),
        },
    ).json()
    denied = client.post(
        f"/api/v1/tasks/{t['id']}/reassign", headers=h_a, json={"asignado_usuario_id": str(b.id)}
    )
    assert denied.status_code == 403
    ok = client.post(
        f"/api/v1/tasks/{t['id']}/reassign",
        headers=auth_headers,
        json={"asignado_usuario_id": str(b.id), "motivo": "Vacaciones"},
    )
    assert ok.status_code == 200
    assert ok.json()["asignado_usuario_nombre"] == "Beto"
    assert client.get("/api/v1/tasks?alcance=todas", headers=h_a).status_code == 403
