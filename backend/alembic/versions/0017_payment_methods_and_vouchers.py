"""Métodos de pago ampliados, datos de proveedor/banco y comprobante adjunto en pagos.

Revision ID: 0017_payment_vouchers
Revises: 0016_branches_and_user_branch
Create Date: 2026-12-11
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "0017_payment_vouchers"
down_revision = "0016_branches_and_user_branch"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "tesoreria_pagos",
        sa.Column("banco_nombre", sa.String(160), nullable=False, server_default=""),
    )
    op.add_column(
        "tesoreria_pagos",
        sa.Column("proveedor_nombre", sa.String(200), nullable=False, server_default=""),
    )
    op.add_column(
        "tesoreria_pagos",
        sa.Column("proveedor_rif", sa.String(32), nullable=False, server_default=""),
    )
    op.add_column(
        "tesoreria_pagos",
        sa.Column("proveedor_datos", sa.Text(), nullable=True),
    )
    op.add_column(
        "tesoreria_pagos",
        sa.Column("comprobante_file_name", sa.String(255), nullable=True),
    )
    op.add_column(
        "tesoreria_pagos",
        sa.Column("comprobante_mime_type", sa.String(120), nullable=True),
    )
    op.add_column(
        "tesoreria_pagos",
        sa.Column("comprobante_size_bytes", sa.BigInteger(), nullable=True),
    )
    op.add_column(
        "tesoreria_pagos",
        sa.Column("comprobante_storage_key", sa.String(512), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("tesoreria_pagos", "comprobante_storage_key")
    op.drop_column("tesoreria_pagos", "comprobante_size_bytes")
    op.drop_column("tesoreria_pagos", "comprobante_mime_type")
    op.drop_column("tesoreria_pagos", "comprobante_file_name")
    op.drop_column("tesoreria_pagos", "proveedor_datos")
    op.drop_column("tesoreria_pagos", "proveedor_rif")
    op.drop_column("tesoreria_pagos", "proveedor_nombre")
    op.drop_column("tesoreria_pagos", "banco_nombre")
