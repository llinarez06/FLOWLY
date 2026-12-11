"""Almacenes por empresa y condición fiscal / retención en inventario.

Revision ID: 0015_warehouses_and_tax
Revises: 0014_notifications
Create Date: 2026-12-11
"""

from __future__ import annotations

import os
import re

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0015_warehouses_and_tax"
down_revision = "0014_notifications"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "inventario_almacenes",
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
        sa.Column("ubicacion", sa.Text(), nullable=False, server_default=""),
        sa.Column("descripcion", sa.Text(), nullable=True),
        sa.Column("activo", sa.Boolean(), nullable=False, server_default=sa.text("true")),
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
            "tenant_id", "empresa_id", "codigo", name="uq_inventario_almacenes_emp_codigo"
        ),
    )
    op.create_index(
        "ix_inventario_almacenes_tenant_emp",
        "inventario_almacenes",
        ["tenant_id", "empresa_id"],
    )

    op.execute('ALTER TABLE "inventario_almacenes" ENABLE ROW LEVEL SECURITY')
    op.execute('ALTER TABLE "inventario_almacenes" FORCE ROW LEVEL SECURITY')
    op.execute(
        'CREATE POLICY tenant_isolation ON "inventario_almacenes" '
        "USING (tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid) "
        "WITH CHECK (tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid)"
    )

    op.add_column(
        "inventario_productos",
        sa.Column(
            "almacen_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("inventario_almacenes.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column(
        "inventario_productos",
        sa.Column("condicion_fiscal", sa.String(16), nullable=False, server_default="gravable"),
    )
    op.add_column(
        "inventario_productos",
        sa.Column(
            "porcentaje_retencion",
            sa.Numeric(5, 2),
            nullable=False,
            server_default="0.00",
        ),
    )
    op.create_index(
        "ix_inventario_productos_almacen",
        "inventario_productos",
        ["tenant_id", "almacen_id"],
    )
    op.execute(
        "UPDATE inventario_productos "
        "SET condicion_fiscal = CASE WHEN aplica_iva THEN 'gravable' ELSE 'exento' END"
    )

    app_user = (os.environ.get("APP_DB_USER") or "gdd_app").strip()
    if re.fullmatch(r"[a-z_][a-z0-9_]{0,62}", app_user):
        op.execute(
            f"""
            DO $$
            BEGIN
                IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{app_user}') THEN
                    GRANT SELECT, INSERT, UPDATE, DELETE
                        ON TABLE inventario_almacenes TO "{app_user}";
                END IF;
            END
            $$;
            """
        )


def downgrade() -> None:
    op.drop_index("ix_inventario_productos_almacen", table_name="inventario_productos")
    op.drop_column("inventario_productos", "porcentaje_retencion")
    op.drop_column("inventario_productos", "condicion_fiscal")
    op.drop_column("inventario_productos", "almacen_id")
    op.drop_table("inventario_almacenes")
