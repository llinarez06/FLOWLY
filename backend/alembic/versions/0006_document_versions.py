"""versiones de documento: reemplazo de archivo con historial

- documentos.version: número de la versión vigente (1 al cargar).
- documento_versiones: una fila por cada archivo reemplazado. Guarda la
  ubicación en storage, el hash y el vencimiento que tenía, para que el
  archivo anterior siga disponible y auditable.

Revision ID: 0006_document_versions
Revises: 0005_workflow_tasks_audit
Create Date: 2026-11-25
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0006_document_versions"
down_revision: str | Sequence[str] | None = "0005_workflow_tasks_audit"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UUID = postgresql.UUID(as_uuid=True)


def upgrade() -> None:
    op.add_column(
        "documentos",
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
    )
    op.create_table(
        "documento_versiones",
        sa.Column("id", UUID, primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column(
            "tenant_id", UUID, sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column(
            "documento_id",
            UUID,
            sa.ForeignKey("documentos.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("file_name", sa.String(512), nullable=False),
        sa.Column("storage_key", sa.String(1024), nullable=False),
        sa.Column("storage_driver", sa.String(16), nullable=False),
        sa.Column("mime_type", sa.String(255), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("sha256", sa.String(64), nullable=True),
        sa.Column("fecha_vencimiento", sa.Date(), nullable=True),
        sa.Column("cargado_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "reemplazado_por",
            UUID,
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "reemplazado_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint("documento_id", "version", name="uq_documento_version"),
    )
    op.create_index(
        "ix_documento_versiones_tenant_doc", "documento_versiones", ["tenant_id", "documento_id"]
    )
    op.execute("ALTER TABLE documento_versiones ENABLE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY documento_versiones_tenant_isolation ON documento_versiones
            USING (tenant_id = current_setting('app.current_tenant', true)::uuid)
            WITH CHECK (tenant_id = current_setting('app.current_tenant', true)::uuid)
        """
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS documento_versiones_tenant_isolation ON documento_versiones")
    op.drop_index("ix_documento_versiones_tenant_doc", table_name="documento_versiones")
    op.drop_table("documento_versiones")
    op.drop_column("documentos", "version")
