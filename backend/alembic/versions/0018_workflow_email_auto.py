"""Configuración SMTP, plantillas de correo automático en Workflows e historial de envíos.

Revision ID: 0018_workflow_email_auto
Revises: 0017_payment_vouchers
Create Date: 2026-12-13
"""

from __future__ import annotations

import os
import re

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0018_workflow_email_auto"
down_revision = "0017_payment_vouchers"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "workflow_smtp_config",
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
        sa.Column("activo", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("host", sa.String(255), nullable=False, server_default=""),
        sa.Column("port", sa.Integer(), nullable=False, server_default="587"),
        sa.Column("username", sa.String(255), nullable=False, server_default=""),
        sa.Column("password_enc", sa.Text(), nullable=False, server_default=""),
        sa.Column("use_tls", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("use_ssl", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("from_email", sa.String(255), nullable=False, server_default=""),
        sa.Column(
            "from_name", sa.String(160), nullable=False, server_default="Flowly · Tesorería"
        ),
        sa.Column("reply_to", sa.String(255), nullable=False, server_default=""),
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
        sa.UniqueConstraint("tenant_id", name="uq_workflow_smtp_config_tenant"),
    )

    op.create_table(
        "workflow_email_rules",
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
        sa.Column("proceso", sa.String(40), nullable=False),
        sa.Column("nombre", sa.String(160), nullable=False),
        sa.Column("activo", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("asunto", sa.String(255), nullable=False),
        sa.Column("cuerpo", sa.Text(), nullable=False),
        sa.Column(
            "enviar_a_contraparte", sa.Boolean(), nullable=False, server_default=sa.text("true")
        ),
        sa.Column("copia_emails", sa.String(500), nullable=False, server_default=""),
        sa.Column("adjuntar_pdf", sa.Boolean(), nullable=False, server_default=sa.text("true")),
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
        sa.UniqueConstraint("tenant_id", "proceso", name="uq_workflow_email_rules_tenant_proc"),
    )
    op.create_index("ix_workflow_email_rules_tenant", "workflow_email_rules", ["tenant_id"])

    op.create_table(
        "workflow_email_logs",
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
        sa.Column("proceso", sa.String(40), nullable=False),
        sa.Column("referencia_codigo", sa.String(120), nullable=False, server_default=""),
        sa.Column("destinatarios", sa.String(500), nullable=False, server_default=""),
        sa.Column("asunto", sa.String(255), nullable=False, server_default=""),
        sa.Column("estado", sa.String(24), nullable=False, server_default="enviado"),
        sa.Column("detalle_error", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index(
        "ix_workflow_email_logs_tenant_created",
        "workflow_email_logs",
        ["tenant_id", "created_at"],
    )

    for tbl in ("workflow_smtp_config", "workflow_email_rules", "workflow_email_logs"):
        op.execute(f'ALTER TABLE "{tbl}" ENABLE ROW LEVEL SECURITY')
        op.execute(f'ALTER TABLE "{tbl}" FORCE ROW LEVEL SECURITY')
        op.execute(
            f'CREATE POLICY tenant_isolation ON "{tbl}" '
            "USING (tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid) "
            "WITH CHECK (tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid)"
        )

    app_user = (os.environ.get("APP_DB_USER") or "gdd_app").strip()
    if re.fullmatch(r"[a-z_][a-z0-9_]{0,62}", app_user):
        op.execute(
            f"""
            DO $$
            BEGIN
                IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{app_user}') THEN
                    GRANT SELECT, INSERT, UPDATE, DELETE
                        ON TABLE workflow_smtp_config, workflow_email_rules, workflow_email_logs
                        TO "{app_user}";
                END IF;
            END $$;
            """
        )


def downgrade() -> None:
    for tbl in ("workflow_email_logs", "workflow_email_rules", "workflow_smtp_config"):
        op.execute(f'DROP POLICY IF EXISTS tenant_isolation ON "{tbl}"')
        op.drop_table(tbl)
