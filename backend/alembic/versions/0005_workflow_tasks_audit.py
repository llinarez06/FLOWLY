"""almacenamiento S3, OCR, workflow BPM, tareas, reportes y auditoría

- documentos: hash SHA-256, driver de storage, estado de revisión,
  fecha de vencimiento (OCR o manual) y resultado OCR.
- auditoria_eventos: bitácora inmutable (append-only por trigger) con
  cadena de hashes para detectar manipulación.
- workflow_definiciones / workflow_instancias: procesos tipo BPM.
- tareas: bandeja de trabajo por usuario o por rol.
- reportes_definiciones: reportes personalizados sobre la metadata.

Revision ID: 0005_workflow_tasks_audit
Revises: 0004_dictionaries
Create Date: 2026-11-23
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0005_workflow_tasks_audit"
down_revision: str | Sequence[str] | None = "0004_dictionaries"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UUID = postgresql.UUID(as_uuid=True)
JSONB = postgresql.JSONB(astext_type=sa.Text())


def _pk() -> sa.Column:
    return sa.Column("id", UUID, primary_key=True, server_default=sa.text("gen_random_uuid()"))


def _tenant() -> sa.Column:
    return sa.Column(
        "tenant_id", UUID, sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )


def _ts(name: str) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())


def _rls(table: str) -> None:
    op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    op.execute(
        f"""
        CREATE POLICY {table}_tenant_isolation ON {table}
            USING (tenant_id = current_setting('app.current_tenant', true)::uuid)
            WITH CHECK (tenant_id = current_setting('app.current_tenant', true)::uuid)
        """
    )


def upgrade() -> None:
    # --- documentos: integridad, revisión, vencimiento y OCR ---------------
    op.add_column("documentos", sa.Column("sha256", sa.String(64), nullable=True))
    op.add_column(
        "documentos",
        sa.Column("storage_driver", sa.String(16), nullable=False, server_default="localfs"),
    )
    op.add_column(
        "documentos",
        sa.Column("estado_revision", sa.String(20), nullable=False, server_default="pendiente"),
    )
    op.add_column("documentos", sa.Column("revisado_por", UUID, nullable=True))
    op.add_column(
        "documentos", sa.Column("revisado_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column("documentos", sa.Column("fecha_vencimiento", sa.Date(), nullable=True))
    op.add_column("documentos", sa.Column("vencimiento_origen", sa.String(16), nullable=True))
    op.add_column("documentos", sa.Column("ocr_estado", sa.String(20), nullable=True))
    op.add_column("documentos", sa.Column("ocr_tipo", sa.String(32), nullable=True))
    op.add_column(
        "documentos",
        sa.Column("ocr_datos", JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
    )
    op.add_column("documentos", sa.Column("ocr_texto", sa.Text(), nullable=True))
    op.add_column("documentos", sa.Column("ocr_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index(
        "ix_documentos_tenant_vencimiento", "documentos", ["tenant_id", "fecha_vencimiento"]
    )
    op.create_index(
        "ix_documentos_tenant_estado_revision", "documentos", ["tenant_id", "estado_revision"]
    )
    op.create_index(
        "ix_documentos_datos_gin", "documentos", ["datos"], postgresql_using="gin"
    )
    op.create_index("ix_casos_datos_gin", "casos", ["datos"], postgresql_using="gin")

    # --- auditoría ------------------------------------------------------------
    op.create_table(
        "auditoria_eventos",
        _pk(),
        sa.Column("seq", sa.BigInteger, sa.Identity(always=True), nullable=False, unique=True),
        # Sin FK a tenants/casos/documentos: la bitácora debe sobrevivir a borrados.
        sa.Column("tenant_id", UUID, nullable=False),
        sa.Column("actor_id", UUID, nullable=True),
        sa.Column("actor_nombre", sa.String(256), nullable=False, server_default=""),
        sa.Column("accion", sa.String(64), nullable=False),
        sa.Column("entidad_tipo", sa.String(32), nullable=False),
        sa.Column("entidad_id", UUID, nullable=True),
        sa.Column("caso_id", UUID, nullable=True),
        sa.Column("documento_id", UUID, nullable=True),
        sa.Column("tarea_id", UUID, nullable=True),
        sa.Column("descripcion", sa.Text(), nullable=False, server_default=""),
        sa.Column("detalles", JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("ip", sa.String(64), nullable=True),
        sa.Column("user_agent", sa.String(512), nullable=True),
        sa.Column("request_id", sa.String(64), nullable=True),
        _ts("created_at"),
        sa.Column("hash_prev", sa.String(64), nullable=False),
        sa.Column("hash", sa.String(64), nullable=False),
    )
    op.create_index("ix_auditoria_tenant_seq", "auditoria_eventos", ["tenant_id", "seq"])
    op.create_index("ix_auditoria_tenant_caso", "auditoria_eventos", ["tenant_id", "caso_id"])
    op.create_index(
        "ix_auditoria_tenant_documento", "auditoria_eventos", ["tenant_id", "documento_id"]
    )
    op.create_index("ix_auditoria_tenant_actor", "auditoria_eventos", ["tenant_id", "actor_id"])
    op.execute(
        """
        CREATE OR REPLACE FUNCTION auditoria_inmutable() RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'auditoria_eventos es de solo inserción (append-only)';
        END;
        $$ LANGUAGE plpgsql;
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_auditoria_inmutable
            BEFORE UPDATE OR DELETE ON auditoria_eventos
            FOR EACH ROW EXECUTE FUNCTION auditoria_inmutable();
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_auditoria_no_truncate
            BEFORE TRUNCATE ON auditoria_eventos
            FOR EACH STATEMENT EXECUTE FUNCTION auditoria_inmutable();
        """
    )

    # --- workflow -------------------------------------------------------------
    op.create_table(
        "workflow_definiciones",
        _pk(),
        _tenant(),
        sa.Column("nombre", sa.String(128), nullable=False),
        sa.Column("descripcion", sa.Text(), nullable=True),
        sa.Column(
            "definicion_caso_id",
            UUID,
            sa.ForeignKey("definiciones_caso.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("pasos", JSONB, nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("paso_inicial", sa.String(64), nullable=False),
        sa.Column("activo", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("version", sa.Integer, nullable=False, server_default="1"),
        _ts("created_at"),
        _ts("updated_at"),
        sa.UniqueConstraint("tenant_id", "nombre", name="uq_workflow_def_tenant_nombre"),
    )
    op.create_index("ix_workflow_def_tenant", "workflow_definiciones", ["tenant_id"])

    op.create_table(
        "workflow_instancias",
        _pk(),
        _tenant(),
        sa.Column(
            "workflow_id",
            UUID,
            sa.ForeignKey("workflow_definiciones.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("caso_id", UUID, sa.ForeignKey("casos.id", ondelete="CASCADE"), nullable=False),
        sa.Column(
            "documento_id",
            UUID,
            sa.ForeignKey("documentos.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("estado", sa.String(20), nullable=False, server_default="en_curso"),
        sa.Column("paso_actual", sa.String(64), nullable=True),
        sa.Column("snapshot", JSONB, nullable=False),
        sa.Column(
            "iniciado_por", UUID, sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
        ),
        _ts("created_at"),
        _ts("updated_at"),
        sa.Column("finalizado_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_workflow_inst_tenant_caso", "workflow_instancias", ["tenant_id", "caso_id"])
    op.create_index("ix_workflow_inst_tenant_estado", "workflow_instancias", ["tenant_id", "estado"])

    # --- tareas ---------------------------------------------------------------
    op.create_table(
        "tareas",
        _pk(),
        _tenant(),
        sa.Column("tipo", sa.String(32), nullable=False),
        sa.Column("titulo", sa.String(256), nullable=False),
        sa.Column("descripcion", sa.Text(), nullable=True),
        sa.Column("caso_id", UUID, sa.ForeignKey("casos.id", ondelete="CASCADE"), nullable=True),
        sa.Column(
            "documento_id", UUID, sa.ForeignKey("documentos.id", ondelete="CASCADE"), nullable=True
        ),
        sa.Column(
            "instancia_id",
            UUID,
            sa.ForeignKey("workflow_instancias.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("paso_key", sa.String(64), nullable=True),
        sa.Column(
            "asignado_usuario_id",
            UUID,
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "asignado_rol_id", UUID, sa.ForeignKey("roles.id", ondelete="SET NULL"), nullable=True
        ),
        sa.Column("estado", sa.String(20), nullable=False, server_default="pendiente"),
        sa.Column("prioridad", sa.String(10), nullable=False, server_default="media"),
        sa.Column("vence_en", sa.DateTime(timezone=True), nullable=True),
        sa.Column("acciones", JSONB, nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("resultado", sa.String(64), nullable=True),
        sa.Column("comentario", sa.Text(), nullable=True),
        sa.Column("tomada_por", UUID, sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("tomada_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "completada_por", UUID, sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
        ),
        sa.Column("completada_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("creada_por", UUID, sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        _ts("created_at"),
        _ts("updated_at"),
    )
    op.create_index("ix_tareas_tenant_estado", "tareas", ["tenant_id", "estado"])
    op.create_index("ix_tareas_tenant_usuario", "tareas", ["tenant_id", "asignado_usuario_id"])
    op.create_index("ix_tareas_tenant_rol", "tareas", ["tenant_id", "asignado_rol_id"])
    op.create_index("ix_tareas_tenant_caso", "tareas", ["tenant_id", "caso_id"])
    op.create_index("ix_tareas_tenant_documento", "tareas", ["tenant_id", "documento_id"])

    # --- reportes -------------------------------------------------------------
    op.create_table(
        "reportes_definiciones",
        _pk(),
        _tenant(),
        sa.Column("nombre", sa.String(128), nullable=False),
        sa.Column("descripcion", sa.Text(), nullable=True),
        sa.Column("fuente", sa.String(16), nullable=False),
        sa.Column(
            "definicion_caso_id",
            UUID,
            sa.ForeignKey("definiciones_caso.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("config", JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("creado_por", UUID, sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        _ts("created_at"),
        _ts("updated_at"),
        sa.UniqueConstraint("tenant_id", "nombre", name="uq_reportes_tenant_nombre"),
    )
    op.create_index("ix_reportes_tenant", "reportes_definiciones", ["tenant_id"])

    for table in (
        "auditoria_eventos",
        "workflow_definiciones",
        "workflow_instancias",
        "tareas",
        "reportes_definiciones",
    ):
        _rls(table)


def downgrade() -> None:
    op.drop_table("reportes_definiciones")
    op.drop_table("tareas")
    op.drop_table("workflow_instancias")
    op.drop_table("workflow_definiciones")
    op.execute("DROP TABLE IF EXISTS auditoria_eventos")
    op.execute("DROP FUNCTION IF EXISTS auditoria_inmutable()")
    op.drop_index("ix_casos_datos_gin", table_name="casos")
    op.drop_index("ix_documentos_datos_gin", table_name="documentos")
    op.drop_index("ix_documentos_tenant_estado_revision", table_name="documentos")
    op.drop_index("ix_documentos_tenant_vencimiento", table_name="documentos")
    for column in (
        "ocr_at",
        "ocr_texto",
        "ocr_datos",
        "ocr_tipo",
        "ocr_estado",
        "vencimiento_origen",
        "fecha_vencimiento",
        "revisado_at",
        "revisado_por",
        "estado_revision",
        "storage_driver",
        "sha256",
    ):
        op.drop_column("documentos", column)
