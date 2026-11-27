"""entities: tipos_entidad, entidades, carpetas + RLS

Revision ID: 0002_entities
Revises: 0001_initial
Create Date: 2026-09-16
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002_entities"
down_revision: str | Sequence[str] | None = "0001_initial"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "tipos_entidad",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()")),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("nombre", sa.String(length=128), nullable=False),
        sa.Column("schema_expediente", postgresql.JSONB, nullable=False,
                  server_default=sa.text("'{}'::jsonb")),
        sa.Column("activo", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("tenant_id", "nombre", name="uq_tipos_entidad_tenant_nombre"),
    )
    op.create_index(
        "ix_tipos_entidad_schema_gin", "tipos_entidad", ["schema_expediente"],
        postgresql_using="gin", postgresql_ops={"schema_expediente": "jsonb_path_ops"},
    )

    op.create_table(
        "entidades",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()")),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("tipo_entidad_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("tipos_entidad.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("codigo", sa.String(length=64), nullable=False),
        sa.Column("nombre", sa.String(length=256), nullable=False),
        sa.Column("datos", postgresql.JSONB, nullable=False,
                  server_default=sa.text("'{}'::jsonb")),
        sa.Column("activa", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("tenant_id", "codigo", name="uq_entidades_tenant_codigo"),
    )
    op.create_index(
        "ix_entidades_datos_gin", "entidades", ["datos"],
        postgresql_using="gin", postgresql_ops={"datos": "jsonb_path_ops"},
    )
    op.create_index("ix_entidades_tenant_activa", "entidades", ["tenant_id", "activa"])

    op.create_table(
        "carpetas",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()")),
        sa.Column("entidad_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("entidades.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("parent_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("carpetas.id", ondelete="CASCADE"), nullable=True),
        sa.Column("nombre", sa.String(length=128), nullable=False),
        sa.Column("orden", sa.Integer, nullable=False, server_default="0"),
        sa.Column("permisos", postgresql.JSONB, nullable=False,
                  server_default=sa.text("'{}'::jsonb")),
    )

    # Row Level Security
    for tbl in ("tipos_entidad", "entidades"):
        op.execute(f"ALTER TABLE {tbl} ENABLE ROW LEVEL SECURITY")
        op.execute(f"""
            CREATE POLICY {tbl}_tenant_isolation ON {tbl}
                USING (tenant_id = current_setting('app.current_tenant', true)::uuid)
                WITH CHECK (tenant_id = current_setting('app.current_tenant', true)::uuid)
        """)

    op.execute("ALTER TABLE carpetas ENABLE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY carpetas_tenant_isolation ON carpetas
            USING (EXISTS (SELECT 1 FROM entidades e
                            WHERE e.id = carpetas.entidad_id
                              AND e.tenant_id = current_setting('app.current_tenant', true)::uuid))
    """)


def downgrade() -> None:
    for tbl in ("carpetas", "entidades", "tipos_entidad"):
        op.execute(f"DROP POLICY IF EXISTS {tbl}_tenant_isolation ON {tbl}")
        op.execute(f"ALTER TABLE {tbl} DISABLE ROW LEVEL SECURITY")
    op.drop_table("carpetas")
    op.drop_index("ix_entidades_tenant_activa", table_name="entidades")
    op.drop_index("ix_entidades_datos_gin", table_name="entidades")
    op.drop_table("entidades")
    op.drop_index("ix_tipos_entidad_schema_gin", table_name="tipos_entidad")
    op.drop_table("tipos_entidad")
