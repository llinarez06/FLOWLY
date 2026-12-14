"""Asocia cada sucursal/tienda a un almacén de inventario para ventas POS.

Revision ID: 0021_branch_warehouse
Revises: 0020_perf_indexes
Create Date: 2026-12-14
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID as PGUUID

from alembic import op

revision = "0021_branch_warehouse"
down_revision = "0020_perf_indexes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "tesoreria_sucursales",
        sa.Column(
            "almacen_id",
            PGUUID(as_uuid=True),
            sa.ForeignKey("inventario_almacenes.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.create_index(
        "ix_tesoreria_sucursales_almacen_id",
        "tesoreria_sucursales",
        ["almacen_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_tesoreria_sucursales_almacen_id", table_name="tesoreria_sucursales")
    op.drop_column("tesoreria_sucursales", "almacen_id")
