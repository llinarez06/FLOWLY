"""diccionarios documentales

Crea las listas reutilizables para los campos ``dictionary`` de las
definiciones de caso y sus categorías.

Revision ID: 0004_dictionaries
Revises: 0003_taxonomy_documents
Create Date: 2026-11-09
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004_dictionaries"
down_revision: str | Sequence[str] | None = "0003_taxonomy_documents"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "diccionarios",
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
        sa.Column("nombre", sa.String(length=128), nullable=False),
        sa.Column("descripcion", sa.Text(), nullable=True),
        sa.Column("activo", sa.Boolean, nullable=False, server_default=sa.true()),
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
        sa.UniqueConstraint("tenant_id", "nombre", name="uq_diccionarios_tenant_nombre"),
    )
    op.create_index("ix_diccionarios_tenant_id", "diccionarios", ["tenant_id"])

    op.create_table(
        "diccionario_items",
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
            "diccionario_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("diccionarios.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("valor", sa.String(length=128), nullable=False),
        sa.Column("orden", sa.Integer, nullable=False, server_default="0"),
        sa.Column("activo", sa.Boolean, nullable=False, server_default=sa.true()),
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
            "diccionario_id", "valor", name="uq_diccionario_items_valor"
        ),
    )
    op.create_index("ix_diccionario_items_tenant_id", "diccionario_items", ["tenant_id"])
    op.create_index(
        "ix_diccionario_items_diccionario_id", "diccionario_items", ["diccionario_id"]
    )

    for table in ("diccionarios", "diccionario_items"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(
            f"""
            CREATE POLICY {table}_tenant_isolation ON {table}
                USING (tenant_id = current_setting('app.current_tenant', true)::uuid)
                WITH CHECK (tenant_id = current_setting('app.current_tenant', true)::uuid)
            """
        )


def downgrade() -> None:
    op.drop_table("diccionario_items")
    op.drop_table("diccionarios")
