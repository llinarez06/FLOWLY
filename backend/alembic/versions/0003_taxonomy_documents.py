"""taxonomy + cases + documents

Convierte el modelo anterior (tipos_entidad / entidades / carpetas) al
modelo de taxonomía documental:

- tipos_entidad  -> definiciones_caso (campos JSONB tipados)
- entidades      -> casos (definicion_id)
- carpetas       -> categorias_caso (por definición, no por caso)
- documentos     -> nueva tabla de archivos + metadata

Revision ID: 0003_taxonomy_documents
Revises: 0002_entities
Create Date: 2026-11-09
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003_taxonomy_documents"
down_revision: str | Sequence[str] | None = "0002_entities"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # ------------------------------------------------------------------
    # 1. Definiciones de caso (antes tipos_entidad)
    # ------------------------------------------------------------------
    op.rename_table("tipos_entidad", "definiciones_caso")
    op.alter_column(
        "definiciones_caso", "schema_expediente", new_column_name="campos"
    )
    op.add_column(
        "definiciones_caso", sa.Column("descripcion", sa.Text(), nullable=True)
    )
    op.add_column(
        "definiciones_caso",
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.alter_column(
        "definiciones_caso",
        "campos",
        server_default=sa.text("'[]'::jsonb"),
    )

    # Migra {carpetas:[], campos:["rif"]} -> [{key,label,type,...}]
    op.execute(
        """
        UPDATE definiciones_caso
        SET campos = COALESCE((
            SELECT jsonb_agg(
                jsonb_build_object(
                    'key', regexp_replace(lower(campo), '[^a-z0-9]+', '_', 'g'),
                    'label', campo,
                    'type', 'text',
                    'required', false,
                    'options', '[]'::jsonb,
                    'columns', '[]'::jsonb,
                    'order', (ord - 1),
                    'help_text', NULL
                )
                ORDER BY ord
            )
            FROM jsonb_array_elements_text(campos->'campos')
                 WITH ORDINALITY AS t(campo, ord)
        ), '[]'::jsonb)
        WHERE jsonb_typeof(campos) = 'object'
          AND jsonb_typeof(campos->'campos') = 'array';
        """
    )
    op.execute(
        "UPDATE definiciones_caso SET campos = '[]'::jsonb "
        "WHERE jsonb_typeof(campos) <> 'array';"
    )

    # ------------------------------------------------------------------
    # 2. Casos (antes entidades)
    # ------------------------------------------------------------------
    op.rename_table("entidades", "casos")
    op.alter_column("casos", "tipo_entidad_id", new_column_name="definicion_id")
    op.add_column(
        "casos",
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )

    # ------------------------------------------------------------------
    # 3. Categorías (antes carpetas por caso)
    # ------------------------------------------------------------------
    op.create_table(
        "categorias_caso",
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
            "definicion_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("definiciones_caso.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("nombre", sa.String(length=128), nullable=False),
        sa.Column("descripcion", sa.Text(), nullable=True),
        sa.Column(
            "campos",
            postgresql.JSONB,
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("orden", sa.Integer, nullable=False, server_default="0"),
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
            "definicion_id", "nombre", name="uq_categorias_caso_definicion_nombre"
        ),
    )
    op.create_index(
        "ix_categorias_caso_tenant_id", "categorias_caso", ["tenant_id"]
    )
    op.create_index(
        "ix_categorias_caso_definicion_id", "categorias_caso", ["definicion_id"]
    )

    # Convierte las carpetas existentes en categorías de la definición.
    op.execute(
        """
        WITH distinct_folders AS (
            SELECT DISTINCT e.tenant_id, e.definicion_id, c.nombre
            FROM carpetas c
            JOIN casos e ON e.id = c.entidad_id
        )
        INSERT INTO categorias_caso
            (id, tenant_id, definicion_id, nombre, descripcion, campos, orden, created_at, updated_at)
        SELECT
            gen_random_uuid(), tenant_id, definicion_id, nombre, NULL,
            '[]'::jsonb, 0, now(), now()
        FROM distinct_folders;
        """
    )
    op.drop_table("carpetas")

    # ------------------------------------------------------------------
    # 4. Documentos
    # ------------------------------------------------------------------
    op.create_table(
        "documentos",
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
            "caso_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("casos.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "categoria_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("categorias_caso.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("nombre", sa.String(length=256), nullable=False),
        sa.Column("file_name", sa.String(length=512), nullable=False),
        sa.Column("storage_key", sa.String(length=1024), nullable=False, unique=True),
        sa.Column("mime_type", sa.String(length=255), nullable=False),
        sa.Column("size_bytes", sa.BigInteger, nullable=False, server_default="0"),
        sa.Column(
            "datos",
            postgresql.JSONB,
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "created_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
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
    )
    op.create_index("ix_documentos_tenant_id", "documentos", ["tenant_id"])
    op.create_index("ix_documentos_caso_id", "documentos", ["caso_id"])
    op.create_index("ix_documentos_categoria_id", "documentos", ["categoria_id"])

    # ------------------------------------------------------------------
    # 5. RLS para las tablas nuevas
    # ------------------------------------------------------------------
    for table in ("categorias_caso", "documentos"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(
            f"""
            CREATE POLICY {table}_tenant_isolation ON {table}
                USING (tenant_id = current_setting('app.current_tenant', true)::uuid)
                WITH CHECK (tenant_id = current_setting('app.current_tenant', true)::uuid)
            """
        )


def downgrade() -> None:
    op.drop_table("documentos")
    op.drop_table("categorias_caso")

    op.drop_column("casos", "updated_at")
    op.alter_column("casos", "definicion_id", new_column_name="tipo_entidad_id")
    op.rename_table("casos", "entidades")

    # Vuelve de lista de campos tipados a {carpetas, campos:[labels]}
    op.alter_column("definiciones_caso", "campos", new_column_name="schema_expediente")
    op.execute(
        """
        UPDATE definiciones_caso
        SET schema_expediente = jsonb_build_object(
            'carpetas', '[]'::jsonb,
            'campos', COALESCE(
                (SELECT jsonb_agg(f->>'label')
                 FROM jsonb_array_elements(schema_expediente) AS f),
                '[]'::jsonb
            )
        )
        WHERE jsonb_typeof(schema_expediente) = 'array';
        """
    )
    op.execute(
        "UPDATE definiciones_caso SET schema_expediente = '{}'::jsonb "
        "WHERE jsonb_typeof(schema_expediente) <> 'object';"
    )
    op.alter_column(
        "definiciones_caso",
        "schema_expediente",
        server_default=sa.text("'{}'::jsonb"),
    )
    op.drop_column("definiciones_caso", "updated_at")
    op.drop_column("definiciones_caso", "descripcion")
    op.rename_table("definiciones_caso", "tipos_entidad")

    op.create_table(
        "carpetas",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column(
            "entidad_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("entidades.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "parent_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("carpetas.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("nombre", sa.String(length=128), nullable=False),
        sa.Column("orden", sa.Integer, nullable=False, server_default="0"),
        sa.Column(
            "permisos",
            postgresql.JSONB,
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
    )
    op.execute("ALTER TABLE carpetas ENABLE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY carpetas_tenant_isolation ON carpetas
            USING (EXISTS (SELECT 1 FROM entidades e
                            WHERE e.id = carpetas.entidad_id
                              AND e.tenant_id = current_setting('app.current_tenant', true)::uuid))
        """
    )
