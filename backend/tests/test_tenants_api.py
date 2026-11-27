"""Tenants provisioning endpoints (super_admin only)."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_list_tenants(client: TestClient, auth_headers: dict) -> None:
    r = client.get("/api/v1/tenants", headers=auth_headers)
    assert r.status_code == 200
    assert isinstance(r.json(), list)


def test_create_tenant_with_admin(client: TestClient, auth_headers: dict) -> None:
    r = client.post(
        "/api/v1/tenants",
        headers=auth_headers,
        json={
            "slug": "acme",
            "name": "Acme Corp",
            "admin_email": "admin@acme.bitconsulting.com",
            "admin_full_name": "Admin Acme",
            "admin_password": "StrongPass!123",
        },
    )
    assert r.status_code == 201
    assert r.json()["slug"] == "acme"


def test_create_duplicate_slug_is_409(client: TestClient, auth_headers: dict) -> None:
    payload = {"slug": "dup", "name": "Duplicate"}
    assert client.post("/api/v1/tenants", headers=auth_headers, json=payload).status_code == 201
    r = client.post("/api/v1/tenants", headers=auth_headers, json=payload)
    assert r.status_code == 409


def test_update_tenant(client: TestClient, auth_headers: dict) -> None:
    created = client.post(
        "/api/v1/tenants", headers=auth_headers, json={"slug": "editt", "name": "Antes"}
    ).json()
    r = client.patch(
        f"/api/v1/tenants/{created['id']}", headers=auth_headers, json={"name": "Después"}
    )
    assert r.status_code == 200
    assert r.json()["name"] == "Después"


def test_tenants_require_auth(client: TestClient) -> None:
    assert client.get("/api/v1/tenants").status_code == 401
