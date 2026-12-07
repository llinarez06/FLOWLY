"""Endurecimiento de seguridad: versión de tokens, RLS efectivo y rol de aplicación.

- ``users.token_version`` / ``users.password_changed_at``: permiten invalidar
  todas las sesiones de un usuario (cambio o reseteo de clave, desactivación,
  reuso detectado de un refresh token).
- Normaliza las políticas RLS antiguas a ``NULLIF(current_setting(...), '')``
  para que una conexión reciclada sin tenant devuelva cero filas en lugar de
  un error de conversión.
- Crea un rol de base de datos para la API sin SUPERUSER ni BYPASSRLS (antes la
  API se conectaba como superusuario y PostgreSQL ignoraba todas las políticas
  RLS). La tabla de auditoría queda append-only para ese rol.

Revision ID: 0012_security_hardening
Revises: 0011_treasury_multicompany
Create Date: 2026-12-04
"""

from __future__ import annotations

import os
import re

import sqlalchemy as sa

from alembic import op

revision = "0012_security_hardening"
down_revision = "0011_treasury_multicompany"
branch_labels = None
depends_on = None

_ROLE_RE = re.compile(r"^[a-z_][a-z0-9_]{2,62}$")
_PASSWORD_RE = re.compile(r"^[A-Za-z0-9_\-.~]{16,128}$")
_SETTING = "current_setting('app.current_tenant'::text, true)"
_SAFE_SETTING = "NULLIF(current_setting('app.current_tenant'::text, true), ''::text)"


def _normalize_policies() -> None:
    bind = op.get_bind()
    rows = bind.execute(
        sa.text(
            "SELECT tablename, policyname, qual, with_check FROM pg_policies "
            "WHERE schemaname = 'public'"
        )
    ).fetchall()
    for table, policy, qual, with_check in rows:
        changes: list[str] = []
        for clause, expr in (("USING", qual), ("WITH CHECK", with_check)):
            if expr and _SETTING in expr and "NULLIF(" not in expr:
                changes.append(f"{clause} ({expr.replace(_SETTING, _SAFE_SETTING)})")
        if changes:
            op.execute(f'ALTER POLICY "{policy}" ON "{table}" ' + " ".join(changes))


def _create_app_role() -> None:
    role = os.environ.get("APP_DB_USER", "").strip()
    password = os.environ.get("APP_DB_PASSWORD", "").strip()
    if not role or not password:
        print("[0012] APP_DB_USER/APP_DB_PASSWORD no definidos: se omite el rol de aplicación")
        return
    if not _ROLE_RE.match(role):
        raise RuntimeError("APP_DB_USER inválido (solo minúsculas, dígitos y _)")
    if not _PASSWORD_RE.match(password):
        raise RuntimeError("APP_DB_PASSWORD inválido: 16-128 caracteres de [A-Za-z0-9_-.~]")
    bind = op.get_bind()
    exists = bind.execute(
        sa.text("SELECT 1 FROM pg_roles WHERE rolname = :r"), {"r": role}
    ).scalar()
    if not exists:
        op.execute(f'CREATE ROLE "{role}" LOGIN')
    op.execute(
        f'ALTER ROLE "{role}" WITH LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB '
        f"NOCREATEROLE NOREPLICATION PASSWORD '{password}'"
    )
    database = bind.execute(sa.text("SELECT current_database()")).scalar()
    op.execute(f'GRANT CONNECT ON DATABASE "{database}" TO "{role}"')
    op.execute(f'GRANT USAGE ON SCHEMA public TO "{role}"')
    op.execute(f'GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO "{role}"')
    op.execute(f'GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO "{role}"')
    # La auditoría es append-only y las migraciones no son asunto de la API.
    op.execute(f'REVOKE UPDATE, DELETE ON auditoria_eventos FROM "{role}"')
    op.execute(f'REVOKE INSERT, UPDATE, DELETE ON alembic_version FROM "{role}"')
    # Tablas futuras creadas por el dueño del esquema heredan los permisos.
    op.execute(
        "ALTER DEFAULT PRIVILEGES IN SCHEMA public "
        f'GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO "{role}"'
    )
    op.execute(
        f'ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO "{role}"'
    )


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("token_version", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "users",
        sa.Column("password_changed_at", sa.DateTime(timezone=True), nullable=True),
    )
    _normalize_policies()
    _create_app_role()


def downgrade() -> None:
    op.drop_column("users", "password_changed_at")
    op.drop_column("users", "token_version")
