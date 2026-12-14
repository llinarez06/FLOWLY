"""Condición de pago (contado/crédito con cuotas e inicial), autorización de notas de entrega y cuota en cobros.

Revision ID: 0019_sales_order_credit_dn_auth
Revises: 0018_workflow_email_auto
Create Date: 2026-12-14
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0019_sales_order_credit_dn_auth"
down_revision = "0018_workflow_email_auto"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "tesoreria_ordenes",
        sa.Column("condicion_pago", sa.String(16), nullable=False, server_default="contado"),
    )
    op.add_column(
        "tesoreria_ordenes",
        sa.Column("cantidad_cuotas", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "tesoreria_ordenes",
        sa.Column(
            "porcentaje_pago_inicial",
            sa.Numeric(5, 2),
            nullable=False,
            server_default="0",
        ),
    )
    op.add_column(
        "tesoreria_ordenes",
        sa.Column(
            "monto_pago_inicial",
            sa.Numeric(14, 2),
            nullable=False,
            server_default="0",
        ),
    )

    op.add_column(
        "tesoreria_facturas",
        sa.Column("condicion_pago", sa.String(16), nullable=False, server_default="contado"),
    )
    op.add_column(
        "tesoreria_facturas",
        sa.Column("cantidad_cuotas", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "tesoreria_facturas",
        sa.Column(
            "porcentaje_pago_inicial",
            sa.Numeric(5, 2),
            nullable=False,
            server_default="0",
        ),
    )
    op.add_column(
        "tesoreria_facturas",
        sa.Column(
            "monto_pago_inicial",
            sa.Numeric(14, 2),
            nullable=False,
            server_default="0",
        ),
    )

    op.add_column(
        "tesoreria_notas_entrega",
        sa.Column(
            "requiere_autorizacion",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )
    op.add_column(
        "tesoreria_notas_entrega",
        sa.Column(
            "autorizada",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
    )
    op.add_column(
        "tesoreria_notas_entrega",
        sa.Column(
            "autorizado_por",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column(
        "tesoreria_notas_entrega",
        sa.Column("autorizado_por_nombre", sa.String(160), nullable=False, server_default=""),
    )
    op.add_column(
        "tesoreria_notas_entrega",
        sa.Column("autorizado_at", sa.DateTime(timezone=True), nullable=True),
    )

    op.add_column(
        "tesoreria_pagos",
        sa.Column("cuota_numero", sa.Integer(), nullable=True),
    )

    op.execute(
        sa.text(
            """
            UPDATE roles
            SET permissions = jsonb_set(
                permissions,
                '{modulos,pagos,autorizar_entrega}',
                'true'::jsonb,
                true
            )
            WHERE COALESCE(permissions->'modulos'->'pagos'->>'aprobar', 'false') = 'true'
            """
        )
    )


def downgrade() -> None:
    op.execute(
        sa.text(
            """
            UPDATE roles
            SET permissions = permissions #- '{modulos,pagos,autorizar_entrega}'
            WHERE permissions->'modulos'->'pagos' ? 'autorizar_entrega'
            """
        )
    )

    op.drop_column("tesoreria_pagos", "cuota_numero")

    op.drop_column("tesoreria_notas_entrega", "autorizado_at")
    op.drop_column("tesoreria_notas_entrega", "autorizado_por_nombre")
    op.drop_column("tesoreria_notas_entrega", "autorizado_por")
    op.drop_column("tesoreria_notas_entrega", "autorizada")
    op.drop_column("tesoreria_notas_entrega", "requiere_autorizacion")

    op.drop_column("tesoreria_facturas", "monto_pago_inicial")
    op.drop_column("tesoreria_facturas", "porcentaje_pago_inicial")
    op.drop_column("tesoreria_facturas", "cantidad_cuotas")
    op.drop_column("tesoreria_facturas", "condicion_pago")

    op.drop_column("tesoreria_ordenes", "monto_pago_inicial")
    op.drop_column("tesoreria_ordenes", "porcentaje_pago_inicial")
    op.drop_column("tesoreria_ordenes", "cantidad_cuotas")
    op.drop_column("tesoreria_ordenes", "condicion_pago")
