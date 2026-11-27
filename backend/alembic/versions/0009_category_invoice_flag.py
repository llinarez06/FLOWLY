"""Flag guardar_factura_proveedor en categorías y vínculo documento_id en facturas fiscales.

Revision ID: 0009_category_invoice_flag
Revises: 0008_treasury_banks_budgets
Create Date: 2026-12-02
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0009_category_invoice_flag"
down_revision = "0008_treasury_banks_budgets"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "categorias_caso",
        sa.Column(
            "guardar_factura_proveedor",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )
    op.add_column(
        "tesoreria_facturas",
        sa.Column(
            "documento_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("documentos.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )


def downgrade() -> None:
    op.drop_column("tesoreria_facturas", "documento_id")
    op.drop_column("categorias_caso", "guardar_factura_proveedor")
