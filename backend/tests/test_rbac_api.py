"""RBAC endpoints and permission enforcement."""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.database import set_current_tenant
from app.core.security import hash_password
from app.modules.rbac.repository import assign_role_to_user
from app.modules.rbac.service import create_empty_role
from app.modules.users.repository import create as create_user


def test_get_catalog_lists_all_modules(client: TestClient, auth_headers: dict) -> None:
    r = client.get("/api/v1/rbac/catalog", headers=auth_headers)
    assert r.status_code == 200
    body = r.json()
    modules = {m["module"] for m in body}
    for expected in ("documentos", "pos", "rrhh", "pagos", "sucursales"):
        assert expected in modules


def test_create_role_empty_and_grant_permissions(
    client: TestClient, auth_headers: dict, tenant_and_admin: tuple
) -> None:
    r = client.post(
        "/api/v1/rbac/roles",
        headers=auth_headers,
        json={"name": "consultor", "description": "solo lectura"},
    )
    assert r.status_code == 201
    role = r.json()
    assert role["permissions"]["modulos"] == {}

    # Now grant leer on documentos
    r2 = client.put(
        f"/api/v1/rbac/roles/{role['id']}/permissions",
        headers=auth_headers,
        json={
            "modulos": {"documentos": {"leer": True, "crear": False}},
            "restricciones": {},
            "scoped": {},
        },
    )
    assert r2.status_code == 200
    assert r2.json()["permissions"]["modulos"]["documentos"]["leer"] is True


def test_role_cannot_grant_unknown_action(client: TestClient, auth_headers: dict) -> None:
    r = client.post(
        "/api/v1/rbac/roles",
        headers=auth_headers,
        json={
            "name": "rol_invalido",
            "permissions": {"modulos": {"documentos": {"volar": True}}},
        },
    )
    assert r.status_code == 422


def test_non_super_admin_without_rbac_leer_is_forbidden(
    client: TestClient, db: Session, tenant_and_admin: tuple
) -> None:
    tenant, _ = tenant_and_admin
    set_current_tenant(db, tenant.id)
    empty_role = create_empty_role(db, tenant_id=tenant.id, name="sin_permisos")
    user = create_user(
        db,
        tenant_id=tenant.id,
        email="u@t.bitconsulting.com",
        password_hash=hash_password("StrongPass!123"),
        full_name="Sin permisos",
        must_change_password=False,
    )
    assign_role_to_user(db, user.id, empty_role.id)
    db.commit()

    tokens = client.post(
        "/api/v1/auth/login",
        json={"tenant_slug": tenant.slug, "email": user.email, "password": "StrongPass!123"},
    ).json()
    r = client.get(
        "/api/v1/rbac/roles", headers={"Authorization": f"Bearer {tokens['access_token']}"}
    )
    assert r.status_code == 403
    assert "rbac.leer" in r.json()["detail"]
