"""Módulo de notificaciones: eventos persistentes y lecturas por usuario con FORCE RLS.

Revision ID: 0014_notifications
Revises: 0013_force_rls
Create Date: 2026-12-09
"""

from __future__ import annotations

import os
import re

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0014_notifications"
down_revision = "0013_force_rls"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "notificaciones",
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
            "usuario_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("modulo", sa.String(32), nullable=False),
        sa.Column("categoria", sa.String(40), nullable=False),
        sa.Column("severidad", sa.String(16), nullable=False, server_default="info"),
        sa.Column("titulo", sa.String(200), nullable=False),
        sa.Column("mensaje", sa.Text(), nullable=False, server_default=""),
        sa.Column("ruta", sa.String(256), nullable=False, server_default="/"),
        sa.Column("entidad_tipo", sa.String(32), nullable=True),
        sa.Column("entidad_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("actor_nombre", sa.String(200), nullable=False, server_default=""),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index(
        "ix_notificaciones_tenant_created",
        "notificaciones",
        ["tenant_id", sa.text("created_at DESC")],
    )
    op.create_index(
        "ix_notificaciones_tenant_usuario",
        "notificaciones",
        ["tenant_id", "usuario_id"],
    )

    op.create_table(
        "notificacion_lecturas",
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
            "usuario_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("notif_key", sa.String(128), nullable=False),
        sa.Column(
            "leida_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint(
            "tenant_id", "usuario_id", "notif_key", name="uq_notif_lectura_user_key"
        ),
    )
    op.create_index(
        "ix_notif_lecturas_tenant_user",
        "notificacion_lecturas",
        ["tenant_id", "usuario_id"],
    )

    for table in ("notificaciones", "notificacion_lecturas"):
        op.execute(f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY')
        op.execute(f'ALTER TABLE "{table}" FORCE ROW LEVEL SECURITY')
        op.execute(
            f'CREATE POLICY tenant_isolation ON "{table}" '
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
                        ON TABLE notificaciones, notificacion_lecturas TO "{app_user}";
                END IF;
            END
            $$;
            """
        )


def downgrade() -> None:
    op.drop_table("notificacion_lecturas")
    op.drop_table("notificaciones")
