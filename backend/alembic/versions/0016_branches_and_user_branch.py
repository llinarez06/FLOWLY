"""Sucursales y tiendas por empresa, y asignación de sucursal a usuarios.

Revision ID: 0016_branches_and_user_branch
Revises: 0015_warehouses_and_tax
Create Date: 2026-12-11
"""

from __future__ import annotations

import os
import re

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0016_branches_and_user_branch"
down_revision = "0015_warehouses_and_tax"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "tesoreria_sucursales",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column(
            "tenant_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tenants.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "empresa_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tesoreria_empresas.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("codigo", sa.String(32), nullable=False),
        sa.Column("nombre", sa.String(160), nullable=False),
        sa.Column("tipo", sa.String(24), nullable=False, server_default="sucursal"),
        sa.Column("ubicacion", sa.Text(), nullable=False, server_default=""),
        sa.Column("telefono", sa.String(64), nullable=False, server_default=""),
        sa.Column("responsable", sa.String(160), nullable=False, server_default=""),
        sa.Column("activa", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint(
            "tenant_id", "empresa_id", "codigo", name="uq_tesoreria_sucursales_emp_codigo"
        ),
    )
    op.create_index(
        "ix_tesoreria_sucursales_tenant_emp",
        "tesoreria_sucursales",
        ["tenant_id", "empresa_id"],
    )

    op.execute('ALTER TABLE "tesoreria_sucursales" ENABLE ROW LEVEL SECURITY')
    op.execute('ALTER TABLE "tesoreria_sucursales" FORCE ROW LEVEL SECURITY')
    op.execute(
        'CREATE POLICY tenant_isolation ON "tesoreria_sucursales" '
        "USING (tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid) "
        "WITH CHECK (tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid)"
    )

    op.add_column(
        "users",
        sa.Column(
            "sucursal_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tesoreria_sucursales.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.create_index("ix_users_sucursal_id", "users", ["tenant_id", "sucursal_id"])

    app_user = (os.environ.get("APP_DB_USER") or "gdd_app").strip()
    if re.fullmatch(r"[a-z_][a-z0-9_]{0,62}", app_user):
        op.execute(
            f"""
            DO $$
            BEGIN
                IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{app_user}') THEN
                    GRANT SELECT, INSERT, UPDATE, DELETE
                        ON TABLE tesoreria_sucursales TO "{app_user}";
                END IF;
            END $$;
            """
        )


def downgrade() -> None:
    op.drop_index("ix_users_sucursal_id", table_name="users")
    op.drop_column("users", "sucursal_id")
    op.execute('DROP POLICY IF EXISTS tenant_isolation ON "tesoreria_sucursales"')
    op.drop_index("ix_tesoreria_sucursales_tenant_emp", table_name="tesoreria_sucursales")
    op.drop_table("tesoreria_sucursales")
