"""Auth integration tests: login, refresh, logout, lockout, change password."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_login_ok_and_me(client: TestClient, tenant_and_admin: tuple, auth_headers: dict) -> None:
    tenant, admin = tenant_and_admin
    r = client.get("/api/v1/auth/me", headers=auth_headers)
    assert r.status_code == 200
    body = r.json()
    assert body["email"] == admin.email
    assert body["tenant_id"] == str(tenant.id)
    assert body["is_super_admin"] is True


def test_login_wrong_password_is_401(client: TestClient, tenant_and_admin: tuple) -> None:
    tenant, admin = tenant_and_admin
    r = client.post(
        "/api/v1/auth/login",
        json={"tenant_slug": tenant.slug, "email": admin.email, "password": "wrong"},
    )
    assert r.status_code == 401


def test_login_unknown_tenant_is_401_no_leak(client: TestClient) -> None:
    r = client.post(
        "/api/v1/auth/login",
        json={"tenant_slug": "does-not-exist", "email": "x@y.com", "password": "x"},
    )
    assert r.status_code == 401


def test_refresh_rotates_token(client: TestClient, tenant_and_admin: tuple) -> None:
    tenant, admin = tenant_and_admin
    r = client.post(
        "/api/v1/auth/login",
        json={"tenant_slug": tenant.slug, "email": admin.email, "password": "StrongPass!123"},
    )
    tokens = r.json()

    r2 = client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert r2.status_code == 200
    new_tokens = r2.json()
    assert new_tokens["access_token"] != tokens["access_token"]
    assert new_tokens["refresh_token"] != tokens["refresh_token"]

    # Old refresh must now be revoked
    r3 = client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert r3.status_code == 401


def test_logout_revokes_refresh(client: TestClient, tenant_and_admin: tuple) -> None:
    tenant, admin = tenant_and_admin
    r = client.post(
        "/api/v1/auth/login",
        json={"tenant_slug": tenant.slug, "email": admin.email, "password": "StrongPass!123"},
    )
    tokens = r.json()
    assert (
        client.post(
            "/api/v1/auth/logout", json={"refresh_token": tokens["refresh_token"]}
        ).status_code
        == 204
    )
    r2 = client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert r2.status_code == 401


def test_access_without_token_is_401(client: TestClient) -> None:
    r = client.get("/api/v1/auth/me")
    assert r.status_code == 401


def test_branch_user_change_password_wrong_and_ok(
    client: TestClient, tenant_and_admin: tuple, auth_headers: dict
) -> None:
    tenant, _admin = tenant_and_admin

    wh_res = client.post(
        "/api/v1/treasury/warehouses",
        headers=auth_headers,
        json={"codigo": "ALM-AUTH", "nombre": "Almacén Auth", "ubicacion": "Caracas"},
    )
    assert wh_res.status_code == 201, wh_res.text
    wh = wh_res.json()

    br_res = client.post(
        "/api/v1/treasury/branches",
        headers=auth_headers,
        json={
            "codigo": "SUC-AUTH",
            "nombre": "Tienda Auth",
            "tipo": "tienda",
            "ubicacion": "Chacao",
            "almacen_id": wh["id"],
        },
    )
    assert br_res.status_code == 201, br_res.text
    branch = br_res.json()

    user_res = client.post(
        "/api/v1/users",
        headers=auth_headers,
        json={
            "email": "cajero@sucursal.bitconsulting.com",
            "full_name": "Cajero Tienda",
            "password": "TempPass!2026",
            "role_ids": [],
            "sucursal_id": branch["id"],
        },
    )
    assert user_res.status_code == 201, user_res.text

    login_res = client.post(
        "/api/v1/auth/login",
        json={
            "tenant_slug": tenant.slug,
            "email": "cajero@sucursal.bitconsulting.com",
            "password": "TempPass!2026",
        },
    )
    assert login_res.status_code == 200, login_res.text
    tokens = login_res.json()
    assert tokens["must_change_password"] is True
    branch_headers = {"Authorization": f"Bearer {tokens['access_token']}"}

    # Contraseña actual incorrecta debe devolver 401 (no 500 por FOR UPDATE en outer join).
    wrong_res = client.post(
        "/api/v1/auth/change-password",
        headers=branch_headers,
        json={"current_password": "WrongOld!123", "new_password": "NewSecure!2026"},
    )
    assert wrong_res.status_code == 401, wrong_res.text
    assert "contraseña actual" in wrong_res.json()["detail"].lower()

    # Contraseña actual correcta cambia la clave y devuelve tokens nuevos.
    ok_res = client.post(
        "/api/v1/auth/change-password",
        headers=branch_headers,
        json={"current_password": "TempPass!2026", "new_password": "NewSecure!2026"},
    )
    assert ok_res.status_code == 200, ok_res.text
    new_tokens = ok_res.json()
    assert new_tokens["must_change_password"] is False

    me_res = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {new_tokens['access_token']}"},
    )
    assert me_res.status_code == 200, me_res.text
    assert me_res.json()["sucursal_id"] == branch["id"]

    # Rotar refresh token y reenviar el anterior debe devolver 401 (no 500 en detección de reúso).
    rot_res = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": new_tokens["refresh_token"]},
    )
    assert rot_res.status_code == 200, rot_res.text

    reuse_res = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": new_tokens["refresh_token"]},
    )
    assert reuse_res.status_code == 401, reuse_res.text
