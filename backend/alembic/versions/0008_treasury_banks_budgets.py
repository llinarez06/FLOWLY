"""Submódulos de empresas, bancos y presupuestos para pago a proveedores en Pagos y tesorería.

Revision ID: 0008_treasury_banks_budgets
Revises: 0007_treasury_accounting
Create Date: 2026-12-02
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0008_treasury_banks_budgets"
down_revision = "0007_treasury_accounting"
branch_labels = None
depends_on = None

NEW_TENANT_TABLES = (
    "tesoreria_empresas",
    "tesoreria_bancos",
    "tesoreria_movimientos_bancarios",
    "tesoreria_presupuestos",
)


def _enable_rls(table: str) -> None:
    op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY {table}_tenant_isolation ON {table} "
        "USING (tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid) "
        "WITH CHECK (tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid)"
    )


def upgrade() -> None:
    op.create_table(
        "tesoreria_empresas",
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
        sa.Column("nombre", sa.String(200), nullable=False),
        sa.Column("rif", sa.String(32), nullable=False, server_default=""),
        sa.Column("moneda", sa.String(8), nullable=False, server_default="VES"),
        sa.Column("activa", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.UniqueConstraint("tenant_id", "nombre", name="uq_tesoreria_empresas_tenant_nombre"),
    )
    op.create_index("ix_tesoreria_empresas_tenant", "tesoreria_empresas", ["tenant_id"])

    op.create_table(
        "tesoreria_bancos",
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
            sa.ForeignKey("tesoreria_empresas.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "cuenta_contable_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tesoreria_cuentas.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("banco_nombre", sa.String(160), nullable=False),
        sa.Column("numero_cuenta", sa.String(64), nullable=False, server_default=""),
        sa.Column("tipo_cuenta", sa.String(24), nullable=False, server_default="corriente"),
        sa.Column("titular", sa.String(200), nullable=False, server_default=""),
        sa.Column("moneda", sa.String(8), nullable=False, server_default="VES"),
        sa.Column("saldo_inicial", sa.Numeric(14, 2), nullable=False, server_default="0"),
        sa.Column("activa", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_tesoreria_bancos_tenant", "tesoreria_bancos", ["tenant_id"])

    op.create_table(
        "tesoreria_movimientos_bancarios",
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
            "banco_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tesoreria_bancos.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "banco_destino_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tesoreria_bancos.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column("tipo", sa.String(24), nullable=False),
        sa.Column("fecha", sa.Date(), nullable=False),
        sa.Column("monto", sa.Numeric(14, 2), nullable=False),
        sa.Column("referencia", sa.String(128), nullable=False, server_default=""),
        sa.Column("descripcion", sa.String(256), nullable=False, server_default=""),
        sa.Column(
            "cuenta_contrapartida_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tesoreria_cuentas.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "asiento_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tesoreria_asientos.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "creado_por",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index(
        "ix_tesoreria_mov_bancarios_tenant", "tesoreria_movimientos_bancarios", ["tenant_id"]
    )

    op.create_table(
        "tesoreria_presupuestos",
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
        sa.Column("nombre", sa.String(200), nullable=False),
        sa.Column("periodo", sa.String(40), nullable=False),
        sa.Column("categoria", sa.String(80), nullable=False, server_default="Proveedores"),
        sa.Column("moneda", sa.String(8), nullable=False, server_default="VES"),
        sa.Column("monto_asignado", sa.Numeric(14, 2), nullable=False, server_default="0"),
        sa.Column("monto_ejecutado", sa.Numeric(14, 2), nullable=False, server_default="0"),
        sa.Column("fecha_inicio", sa.Date(), nullable=False),
        sa.Column("fecha_fin", sa.Date(), nullable=True),
        sa.Column("estado", sa.String(20), nullable=False, server_default="activo"),
        sa.Column("notas", sa.Text(), nullable=True),
        sa.Column(
            "creado_por",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_tesoreria_presupuestos_tenant", "tesoreria_presupuestos", ["tenant_id"])

    op.add_column(
        "tesoreria_pagos",
        sa.Column(
            "presupuesto_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tesoreria_presupuestos.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )

    for tbl in NEW_TENANT_TABLES:
        _enable_rls(tbl)


def downgrade() -> None:
    op.drop_column("tesoreria_pagos", "presupuesto_id")
    for tbl in reversed(NEW_TENANT_TABLES):
        op.execute(f"DROP POLICY IF EXISTS {tbl}_tenant_isolation ON {tbl}")
        op.drop_table(tbl)
