"""Submódulo de Notas de entrega en Pagos y tesorería.

Revision ID: 0010_delivery_notes
Revises: 0009_category_invoice_flag
Create Date: 2026-12-02
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0010_delivery_notes"
down_revision = "0009_category_invoice_flag"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "tesoreria_notas_entrega",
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
        sa.Column("modo", sa.String(16), nullable=False),
        sa.Column("numero_nota", sa.String(64), nullable=False),
        sa.Column(
            "orden_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tesoreria_ordenes.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "factura_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tesoreria_facturas.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "caso_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("casos.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("contraparte_nombre", sa.String(200), nullable=False),
        sa.Column("contraparte_rif", sa.String(32), nullable=False, server_default=""),
        sa.Column("direccion_entrega", sa.Text(), nullable=False, server_default=""),
        sa.Column("transportista", sa.String(160), nullable=False, server_default=""),
        sa.Column("recibido_por", sa.String(160), nullable=False, server_default=""),
        sa.Column("fecha_emision", sa.Date(), nullable=False),
        sa.Column("fecha_entrega", sa.Date(), nullable=True),
        sa.Column("estado", sa.String(20), nullable=False, server_default="pendiente"),
        sa.Column(
            "afecta_inventario",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column(
            "items",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("observaciones", sa.Text(), nullable=True),
        sa.Column(
            "documento_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("documentos.id", ondelete="SET NULL"),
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
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.UniqueConstraint(
            "tenant_id", "numero_nota", name="uq_tesoreria_notas_entrega_tenant_numero"
        ),
    )
    op.create_index("ix_tesoreria_notas_entrega_tenant", "tesoreria_notas_entrega", ["tenant_id"])

    op.execute("ALTER TABLE tesoreria_notas_entrega ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE tesoreria_notas_entrega FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY tesoreria_notas_entrega_tenant_isolation ON tesoreria_notas_entrega "
        "USING (tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid) "
        "WITH CHECK (tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid)"
    )


def downgrade() -> None:
    op.execute(
        "DROP POLICY IF EXISTS tesoreria_notas_entrega_tenant_isolation ON tesoreria_notas_entrega"
    )
    op.drop_table("tesoreria_notas_entrega")
