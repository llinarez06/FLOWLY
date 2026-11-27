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
