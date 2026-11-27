"""Users CRUD endpoints."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_list_users_includes_admin(
    client: TestClient, auth_headers: dict, tenant_and_admin: tuple
) -> None:
    _, admin = tenant_and_admin
    r = client.get("/api/v1/users", headers=auth_headers)
    assert r.status_code == 200
    emails = {u["email"] for u in r.json()}
    assert admin.email in emails


def test_create_user(client: TestClient, auth_headers: dict) -> None:
    r = client.post(
        "/api/v1/users",
        headers=auth_headers,
        json={
            "email": "consultor@demo.bitconsulting.com",
            "full_name": "Consultor Uno",
            "password": "StrongPass!123",
            "role_ids": [],
        },
    )
    assert r.status_code == 201
    body = r.json()
    assert body["email"] == "consultor@demo.bitconsulting.com"
    assert body["must_change_password"] is True
    assert body["active"] is True


def test_create_user_weak_password_is_400(client: TestClient, auth_headers: dict) -> None:
    r = client.post(
        "/api/v1/users",
        headers=auth_headers,
        json={
            "email": "weak@demo.bitconsulting.com",
            "full_name": "Weak",
            "password": "short1",
            "role_ids": [],
        },
    )
    assert r.status_code == 400


def test_create_user_duplicate_email_is_409(
    client: TestClient, auth_headers: dict, tenant_and_admin: tuple
) -> None:
    _, admin = tenant_and_admin
    r = client.post(
        "/api/v1/users",
        headers=auth_headers,
        json={
            "email": admin.email,
            "full_name": "Duplicado",
            "password": "StrongPass!123",
            "role_ids": [],
        },
    )
    assert r.status_code == 409


def test_update_user_and_deactivate(client: TestClient, auth_headers: dict) -> None:
    created = client.post(
        "/api/v1/users",
        headers=auth_headers,
        json={
            "email": "edit@demo.bitconsulting.com",
            "full_name": "Antes",
            "password": "StrongPass!123",
            "role_ids": [],
        },
    ).json()

    r = client.patch(
        f"/api/v1/users/{created['id']}",
        headers=auth_headers,
        json={"full_name": "Después"},
    )
    assert r.status_code == 200
    assert r.json()["full_name"] == "Después"

    r = client.delete(f"/api/v1/users/{created['id']}", headers=auth_headers)
    assert r.status_code == 204

    r = client.get(f"/api/v1/users/{created['id']}", headers=auth_headers)
    assert r.status_code == 200
    assert r.json()["active"] is False


def test_reset_password(client: TestClient, auth_headers: dict) -> None:
    created = client.post(
        "/api/v1/users",
        headers=auth_headers,
        json={
            "email": "reset@demo.bitconsulting.com",
            "full_name": "Reset",
            "password": "StrongPass!123",
            "role_ids": [],
        },
    ).json()

    r = client.post(
        f"/api/v1/users/{created['id']}/reset-password",
        headers=auth_headers,
        json={"new_password": "NewStrongPass!456"},
    )
    assert r.status_code == 200
    assert r.json()["must_change_password"] is True
