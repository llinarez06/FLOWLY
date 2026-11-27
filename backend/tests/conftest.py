"""Test fixtures — apply Alembic migrations against the test DB, seed one tenant + admin."""

# ruff: noqa: E402
# El entorno de test debe configurarse antes de importar la app.

from __future__ import annotations

import os
import uuid
from collections.abc import Iterator

import pytest
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from alembic import command

os.environ.setdefault("SECRET_KEY", "test-secret-key-not-for-production-abcdefghij")
os.environ.setdefault("LOGIN_RATE_LIMIT", "1000/minute")
os.environ.setdefault("REFRESH_RATE_LIMIT", "1000/minute")
os.environ.setdefault("STORAGE_LOCAL_ROOT", "/tmp/gdd-test-storage")

# Guarda de seguridad: los tests hacen downgrade/upgrade y borran datos.
# Nunca deben ejecutarse contra la base de desarrollo/producción.
_DATABASE_URL = os.environ.get("DATABASE_URL", "")
if "test" not in _DATABASE_URL:
    raise RuntimeError(
        "pytest debe ejecutarse con DATABASE_URL apuntando a una base de test "
        "(por ejemplo gdd_test). Valor actual: " + (repr(_DATABASE_URL) or "<vacío>")
    )

from app.core.database import SessionLocal, set_current_tenant
from app.core.security import hash_password
from app.main import app
from app.modules.rbac.repository import assign_role_to_user
from app.modules.rbac.service import ensure_super_admin_role
from app.modules.tenants.repository import create as create_tenant
from app.modules.users.repository import create as create_user


@pytest.fixture(scope="session", autouse=True)
def _apply_migrations() -> Iterator[None]:
    cfg = Config("alembic.ini")
    cfg.set_main_option("script_location", "alembic")
    cfg.set_main_option("sqlalchemy.url", os.environ["DATABASE_URL"])
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    yield


@pytest.fixture()
def db() -> Iterator[Session]:
    session = SessionLocal()
    try:
        yield session
    finally:
        session.rollback()
        session.close()


@pytest.fixture()
def tenant_and_admin(db: Session) -> tuple:
    slug = f"t{uuid.uuid4().hex[:8]}"
    tenant = create_tenant(db, slug=slug, name=f"Test {slug}")
    set_current_tenant(db, tenant.id)
    role = ensure_super_admin_role(db, tenant.id)
    admin = create_user(
        db,
        tenant_id=tenant.id,
        email=f"admin@{slug}.bitconsulting.com",
        password_hash=hash_password("StrongPass!123"),
        full_name="Test Admin",
        must_change_password=False,
    )
    assign_role_to_user(db, admin.id, role.id)
    db.commit()
    return tenant, admin


@pytest.fixture()
def client() -> Iterator[TestClient]:
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def auth_headers(client: TestClient, tenant_and_admin: tuple) -> dict[str, str]:
    tenant, admin = tenant_and_admin
    resp = client.post(
        "/api/v1/auth/login",
        json={
            "tenant_slug": tenant.slug,
            "email": admin.email,
            "password": "StrongPass!123",
        },
    )
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


@pytest.fixture()
def make_user(db: Session, client: TestClient, tenant_and_admin: tuple):
    """Crea un usuario con un rol de permisos dados y devuelve (user, role, headers)."""
    from app.modules.rbac.repository import create_role

    tenant, _ = tenant_and_admin

    def _make(name: str, permisos: dict[str, list[str]], role_name: str | None = None) -> tuple:
        set_current_tenant(db, tenant.id)
        role = create_role(
            db,
            tenant_id=tenant.id,
            name=role_name or f"rol-{name}-{uuid.uuid4().hex[:4]}",
            description=None,
            permissions={
                "modulos": {m: dict.fromkeys(acts, True) for m, acts in permisos.items()},
                "restricciones": {},
                "scoped": {},
            },
            is_system=False,
        )
        email = f"{name}-{uuid.uuid4().hex[:4]}@{tenant.slug}.bitconsulting.com"
        user = create_user(
            db,
            tenant_id=tenant.id,
            email=email,
            password_hash=hash_password("StrongPass!123"),
            full_name=name.title(),
            must_change_password=False,
        )
        assign_role_to_user(db, user.id, role.id)
        db.commit()
        resp = client.post(
            "/api/v1/auth/login",
            json={"tenant_slug": tenant.slug, "email": email, "password": "StrongPass!123"},
        )
        assert resp.status_code == 200, resp.text
        return user, role, {"Authorization": f"Bearer {resp.json()['access_token']}"}

    return _make
