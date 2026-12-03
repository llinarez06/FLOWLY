"""Soporte multi-empresa completo en Pagos y tesorería y configuración de empresas.

Revision ID: 0011_treasury_multicompany
Revises: 0010_delivery_notes
Create Date: 2026-12-03
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0011_treasury_multicompany"
down_revision = "0010_delivery_notes"
branch_labels = None
depends_on = None

SCOPED_TABLES = (
    "tesoreria_cuentas",
    "tesoreria_mapeo_contable",
    "tesoreria_config_fiscal",
    "inventario_productos",
    "inventario_movimientos",
    "tesoreria_ordenes",
    "tesoreria_facturas",
    "tesoreria_asientos",
    "tesoreria_asiento_lineas",
    "tesoreria_pagos",
    "tesoreria_movimientos_bancarios",
    "tesoreria_notas_entrega",
)

OLD_TO_NEW_UNIQUES = (
    (
        "tesoreria_cuentas",
        "uq_tesoreria_cuentas_tenant_codigo",
        "uq_tesoreria_cuentas_emp_codigo",
        ["tenant_id", "empresa_id", "codigo"],
    ),
    (
        "tesoreria_mapeo_contable",
        "uq_tesoreria_mapeo_tenant_proceso",
        "uq_tesoreria_mapeo_emp_proceso",
        ["tenant_id", "empresa_id", "proceso"],
    ),
    (
        "tesoreria_config_fiscal",
        "uq_tesoreria_config_fiscal_tenant",
        "uq_tesoreria_config_fiscal_emp",
        ["tenant_id", "empresa_id"],
    ),
    (
        "inventario_productos",
        "uq_inventario_productos_tenant_sku",
        "uq_inventario_productos_emp_sku",
        ["tenant_id", "empresa_id", "sku"],
    ),
    (
        "tesoreria_ordenes",
        "uq_tesoreria_ordenes_tenant_codigo",
        "uq_tesoreria_ordenes_emp_codigo",
        ["tenant_id", "empresa_id", "codigo"],
    ),
    (
        "tesoreria_asientos",
        "uq_tesoreria_asientos_tenant_numero",
        "uq_tesoreria_asientos_emp_numero",
        ["tenant_id", "empresa_id", "numero"],
    ),
    (
        "tesoreria_notas_entrega",
        "uq_tesoreria_notas_entrega_tenant_numero",
        "uq_tesoreria_notas_emp_numero",
        ["tenant_id", "empresa_id", "numero_nota"],
    ),
)


def upgrade() -> None:
    # 1. Enriquecer ficha de empresas configurables
    op.add_column(
        "tesoreria_empresas",
        sa.Column("direccion_fiscal", sa.Text(), nullable=False, server_default=""),
    )
    op.add_column(
        "tesoreria_empresas",
        sa.Column("telefono", sa.String(64), nullable=False, server_default=""),
    )
    op.add_column(
        "tesoreria_empresas",
        sa.Column("correo", sa.String(160), nullable=False, server_default=""),
    )

    # 2. Agregar empresa_id a todas las tablas de Pagos y tesorería
    for tbl in SCOPED_TABLES:
        op.add_column(
            tbl,
            sa.Column(
                "empresa_id",
                postgresql.UUID(as_uuid=True),
                sa.ForeignKey("tesoreria_empresas.id", ondelete="CASCADE"),
                nullable=True,
            ),
        )
        op.create_index(f"ix_{tbl}_empresa", tbl, ["tenant_id", "empresa_id"])

    # 3. Asegurar empresa principal para cada tenant con datos existentes y asignar empresa_id
    op.execute(
        """
        INSERT INTO tesoreria_empresas (tenant_id, nombre, rif, direccion_fiscal, telefono, moneda)
        SELECT DISTINCT t.id,
               COALESCE(fc.razon_social, 'Empresa Principal'),
               COALESCE(fc.rif, 'J-00000000-0'),
               COALESCE(fc.direccion_fiscal, ''),
               COALESCE(fc.telefono, ''),
               COALESCE(fc.moneda_defecto, 'VES')
        FROM tenants t
        LEFT JOIN tesoreria_config_fiscal fc ON fc.tenant_id = t.id
        WHERE NOT EXISTS (
            SELECT 1 FROM tesoreria_empresas e WHERE e.tenant_id = t.id
        )
        """
    )

    # Copiar datos fiscales de la config existente a la empresa principal si estaban vacíos
    op.execute(
        """
        UPDATE tesoreria_empresas e
        SET direccion_fiscal = CASE
                WHEN e.direccion_fiscal = '' THEN COALESCE(fc.direccion_fiscal, '')
                ELSE e.direccion_fiscal
            END,
            telefono = CASE
                WHEN e.telefono = '' THEN COALESCE(fc.telefono, '')
                ELSE e.telefono
            END
        FROM tesoreria_config_fiscal fc
        WHERE fc.tenant_id = e.tenant_id
          AND e.id = (
              SELECT e2.id FROM tesoreria_empresas e2
              WHERE e2.tenant_id = e.tenant_id
              ORDER BY e2.created_at ASC
              LIMIT 1
          )
        """
    )

    for tbl in (*SCOPED_TABLES, "tesoreria_bancos"):
        op.execute(
            f"""
            UPDATE {tbl} t
            SET empresa_id = (
                SELECT e.id FROM tesoreria_empresas e
                WHERE e.tenant_id = t.tenant_id
                ORDER BY e.created_at ASC
                LIMIT 1
            )
            WHERE t.empresa_id IS NULL
            """  # noqa: S608
        )

    # 4. Endurecer NOT NULL y actualizar restricciones únicas por empresa
    for tbl in SCOPED_TABLES:
        op.alter_column(tbl, "empresa_id", nullable=False)

    for tbl, old_name, new_name, cols in OLD_TO_NEW_UNIQUES:
        op.drop_constraint(old_name, tbl, type_="unique")
        op.create_unique_constraint(new_name, tbl, cols)


def downgrade() -> None:
    for tbl, old_name, new_name, cols in reversed(OLD_TO_NEW_UNIQUES):
        op.drop_constraint(new_name, tbl, type_="unique")
        old_cols = [c for c in cols if c != "empresa_id"]
        op.create_unique_constraint(old_name, tbl, old_cols)

    for tbl in reversed(SCOPED_TABLES):
        op.drop_index(f"ix_{tbl}_empresa", table_name=tbl)
        op.drop_column(tbl, "empresa_id")

    op.drop_column("tesoreria_empresas", "correo")
    op.drop_column("tesoreria_empresas", "telefono")
    op.drop_column("tesoreria_empresas", "direccion_fiscal")
