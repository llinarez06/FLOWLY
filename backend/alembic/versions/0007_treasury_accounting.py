"""Pagos y tesorería: inventario, órdenes compra/venta, facturación fiscal dinámica y contabilidad.

Revision ID: 0007_treasury_accounting
Revises: 0006_document_versions
Create Date: 2026-12-02
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0007_treasury_accounting"
down_revision: str | Sequence[str] | None = "0006_document_versions"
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
    # 1. Plan de cuentas contables
    op.create_table(
        "tesoreria_cuentas",
        _pk(),
        _tenant(),
        sa.Column("codigo", sa.String(32), nullable=False),
        sa.Column("nombre", sa.String(160), nullable=False),
        sa.Column("tipo", sa.String(20), nullable=False),
        sa.Column("naturaleza", sa.String(16), nullable=False),
        sa.Column("es_banco_caja", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("moneda", sa.String(8), nullable=False, server_default="VES"),
        sa.Column("activa", sa.Boolean(), nullable=False, server_default=sa.true()),
        _ts("created_at"),
        _ts("updated_at"),
        sa.UniqueConstraint("tenant_id", "codigo", name="uq_tesoreria_cuentas_tenant_codigo"),
    )
    op.create_index("ix_tesoreria_cuentas_tenant", "tesoreria_cuentas", ["tenant_id"])

    # 2. Mapeo contable por proceso
    op.create_table(
        "tesoreria_mapeo_contable",
        _pk(),
        _tenant(),
        sa.Column("proceso", sa.String(40), nullable=False),
        sa.Column("descripcion", sa.String(256), nullable=False, server_default=""),
        sa.Column(
            "cuenta_debe_id",
            UUID,
            sa.ForeignKey("tesoreria_cuentas.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "cuenta_haber_id",
            UUID,
            sa.ForeignKey("tesoreria_cuentas.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "cuenta_impuesto_id",
            UUID,
            sa.ForeignKey("tesoreria_cuentas.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("activo", sa.Boolean(), nullable=False, server_default=sa.true()),
        _ts("created_at"),
        _ts("updated_at"),
        sa.UniqueConstraint("tenant_id", "proceso", name="uq_tesoreria_mapeo_tenant_proceso"),
    )
    op.create_index("ix_tesoreria_mapeo_tenant", "tesoreria_mapeo_contable", ["tenant_id"])

    # 3. Configuración dinámica de facturación fiscal (1 por tenant)
    op.create_table(
        "tesoreria_config_fiscal",
        _pk(),
        _tenant(),
        sa.Column("razon_social", sa.String(200), nullable=False, server_default="Mi Empresa C.A."),
        sa.Column("rif", sa.String(32), nullable=False, server_default="J-00000000-0"),
        sa.Column("direccion_fiscal", sa.Text(), nullable=False, server_default=""),
        sa.Column("telefono", sa.String(64), nullable=False, server_default=""),
        sa.Column("prefijo_factura", sa.String(16), nullable=False, server_default="FAC"),
        sa.Column("serie_control", sa.String(16), nullable=False, server_default="00"),
        sa.Column("siguiente_numero", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("siguiente_control", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("alicuota_iva", sa.Numeric(5, 2), nullable=False, server_default="16.00"),
        sa.Column("moneda_defecto", sa.String(8), nullable=False, server_default="VES"),
        sa.Column("pie_legal", sa.Text(), nullable=False, server_default=""),
        sa.Column("campos_dinamicos", JSONB, nullable=False, server_default=sa.text("'[]'::jsonb")),
        _ts("created_at"),
        _ts("updated_at"),
        sa.UniqueConstraint("tenant_id", name="uq_tesoreria_config_fiscal_tenant"),
    )

    # 4. Catálogo de inventario
    op.create_table(
        "inventario_productos",
        _pk(),
        _tenant(),
        sa.Column("sku", sa.String(64), nullable=False),
        sa.Column("nombre", sa.String(200), nullable=False),
        sa.Column("descripcion", sa.Text(), nullable=True),
        sa.Column("categoria", sa.String(80), nullable=False, server_default="General"),
        sa.Column("unidad", sa.String(24), nullable=False, server_default="unidad"),
        sa.Column("stock_actual", sa.Numeric(14, 3), nullable=False, server_default="0"),
        sa.Column("stock_minimo", sa.Numeric(14, 3), nullable=False, server_default="0"),
        sa.Column("costo_unitario", sa.Numeric(14, 2), nullable=False, server_default="0"),
        sa.Column("precio_venta", sa.Numeric(14, 2), nullable=False, server_default="0"),
        sa.Column("aplica_iva", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("activo", sa.Boolean(), nullable=False, server_default=sa.true()),
        _ts("created_at"),
        _ts("updated_at"),
        sa.UniqueConstraint("tenant_id", "sku", name="uq_inventario_productos_tenant_sku"),
    )
    op.create_index("ix_inventario_productos_tenant", "inventario_productos", ["tenant_id"])

    # 5. Movimientos de inventario (Kardex)
    op.create_table(
        "inventario_movimientos",
        _pk(),
        _tenant(),
        sa.Column(
            "producto_id",
            UUID,
            sa.ForeignKey("inventario_productos.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("tipo", sa.String(24), nullable=False),
        sa.Column("cantidad", sa.Numeric(14, 3), nullable=False),
        sa.Column("costo_unitario", sa.Numeric(14, 2), nullable=False, server_default="0"),
        sa.Column("valor_total", sa.Numeric(14, 2), nullable=False, server_default="0"),
        sa.Column("stock_resultante", sa.Numeric(14, 3), nullable=False),
        sa.Column("referencia_tipo", sa.String(32), nullable=True),
        sa.Column("referencia_id", UUID, nullable=True),
        sa.Column("referencia_codigo", sa.String(64), nullable=True),
        sa.Column("notas", sa.Text(), nullable=True),
        sa.Column(
            "creado_por", UUID, sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
        ),
        _ts("created_at"),
    )
    op.create_index(
        "ix_inventario_movimientos_tenant_prod",
        "inventario_movimientos",
        ["tenant_id", "producto_id"],
    )

    # 6. Órdenes (compra a proveedor | venta siendo proveedor)
    op.create_table(
        "tesoreria_ordenes",
        _pk(),
        _tenant(),
        sa.Column("modo", sa.String(16), nullable=False),
        sa.Column("codigo", sa.String(64), nullable=False),
        sa.Column("caso_id", UUID, sa.ForeignKey("casos.id", ondelete="SET NULL"), nullable=True),
        sa.Column("contraparte_nombre", sa.String(200), nullable=False),
        sa.Column("contraparte_rif", sa.String(32), nullable=False, server_default=""),
        sa.Column("fecha_emision", sa.Date(), nullable=False),
        sa.Column("fecha_vencimiento", sa.Date(), nullable=True),
        sa.Column("estado", sa.String(20), nullable=False, server_default="pendiente"),
        sa.Column("moneda", sa.String(8), nullable=False, server_default="VES"),
        sa.Column("subtotal", sa.Numeric(14, 2), nullable=False, server_default="0"),
        sa.Column("monto_exento", sa.Numeric(14, 2), nullable=False, server_default="0"),
        sa.Column("monto_iva", sa.Numeric(14, 2), nullable=False, server_default="0"),
        sa.Column("total", sa.Numeric(14, 2), nullable=False, server_default="0"),
        sa.Column("items", JSONB, nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("notas", sa.Text(), nullable=True),
        sa.Column(
            "creado_por", UUID, sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
        ),
        _ts("created_at"),
        _ts("updated_at"),
        sa.UniqueConstraint("tenant_id", "codigo", name="uq_tesoreria_ordenes_tenant_codigo"),
    )
    op.create_index("ix_tesoreria_ordenes_tenant_modo", "tesoreria_ordenes", ["tenant_id", "modo"])

    # 7. Facturación fiscal + CxP / CxC
    op.create_table(
        "tesoreria_facturas",
        _pk(),
        _tenant(),
        sa.Column("modo", sa.String(16), nullable=False),
        sa.Column(
            "orden_id",
            UUID,
            sa.ForeignKey("tesoreria_ordenes.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("caso_id", UUID, sa.ForeignKey("casos.id", ondelete="SET NULL"), nullable=True),
        sa.Column("numero_factura", sa.String(64), nullable=False),
        sa.Column("numero_control", sa.String(64), nullable=False, server_default=""),
        sa.Column("fecha_emision", sa.Date(), nullable=False),
        sa.Column("fecha_vencimiento", sa.Date(), nullable=True),
        sa.Column("emisor_nombre", sa.String(200), nullable=False),
        sa.Column("emisor_rif", sa.String(32), nullable=False, server_default=""),
        sa.Column("emisor_direccion", sa.Text(), nullable=False, server_default=""),
        sa.Column("receptor_nombre", sa.String(200), nullable=False),
        sa.Column("receptor_rif", sa.String(32), nullable=False, server_default=""),
        sa.Column("receptor_direccion", sa.Text(), nullable=False, server_default=""),
        sa.Column("moneda", sa.String(8), nullable=False, server_default="VES"),
        sa.Column("alicuota_iva", sa.Numeric(5, 2), nullable=False, server_default="16.00"),
        sa.Column("subtotal_gravado", sa.Numeric(14, 2), nullable=False, server_default="0"),
        sa.Column("subtotal_exento", sa.Numeric(14, 2), nullable=False, server_default="0"),
        sa.Column("monto_iva", sa.Numeric(14, 2), nullable=False, server_default="0"),
        sa.Column("total", sa.Numeric(14, 2), nullable=False, server_default="0"),
        sa.Column("saldo_pendiente", sa.Numeric(14, 2), nullable=False, server_default="0"),
        sa.Column("estado_pago", sa.String(20), nullable=False, server_default="pendiente"),
        sa.Column("items", JSONB, nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("campos_dinamicos", JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("pie_legal", sa.Text(), nullable=False, server_default=""),
        sa.Column(
            "creado_por", UUID, sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
        ),
        _ts("created_at"),
        _ts("updated_at"),
    )
    op.create_index(
        "ix_tesoreria_facturas_tenant_modo", "tesoreria_facturas", ["tenant_id", "modo"]
    )
    op.create_index(
        "ix_tesoreria_facturas_tenant_estado", "tesoreria_facturas", ["tenant_id", "estado_pago"]
    )

    # 8. Asientos contables (Libro diario)
    op.create_table(
        "tesoreria_asientos",
        _pk(),
        _tenant(),
        sa.Column("numero", sa.Integer(), nullable=False),
        sa.Column("fecha", sa.Date(), nullable=False),
        sa.Column("proceso", sa.String(40), nullable=False),
        sa.Column("descripcion", sa.String(256), nullable=False),
        sa.Column("referencia_tipo", sa.String(32), nullable=True),
        sa.Column("referencia_id", UUID, nullable=True),
        sa.Column("referencia_codigo", sa.String(64), nullable=True),
        sa.Column("total_debe", sa.Numeric(14, 2), nullable=False, server_default="0"),
        sa.Column("total_haber", sa.Numeric(14, 2), nullable=False, server_default="0"),
        sa.Column(
            "creado_por", UUID, sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
        ),
        _ts("created_at"),
        sa.UniqueConstraint("tenant_id", "numero", name="uq_tesoreria_asientos_tenant_numero"),
    )
    op.create_index(
        "ix_tesoreria_asientos_tenant_fecha", "tesoreria_asientos", ["tenant_id", "fecha"]
    )

    op.create_table(
        "tesoreria_asiento_lineas",
        _pk(),
        _tenant(),
        sa.Column(
            "asiento_id",
            UUID,
            sa.ForeignKey("tesoreria_asientos.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "cuenta_id",
            UUID,
            sa.ForeignKey("tesoreria_cuentas.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("descripcion", sa.String(256), nullable=False, server_default=""),
        sa.Column("debe", sa.Numeric(14, 2), nullable=False, server_default="0"),
        sa.Column("haber", sa.Numeric(14, 2), nullable=False, server_default="0"),
    )
    op.create_index(
        "ix_tesoreria_asiento_lineas_asiento", "tesoreria_asiento_lineas", ["asiento_id"]
    )
    op.create_index(
        "ix_tesoreria_asiento_lineas_tenant_cuenta",
        "tesoreria_asiento_lineas",
        ["tenant_id", "cuenta_id"],
    )

    # 9. Pagos a proveedores y cobros a clientes
    op.create_table(
        "tesoreria_pagos",
        _pk(),
        _tenant(),
        sa.Column("tipo", sa.String(24), nullable=False),
        sa.Column(
            "factura_id",
            UUID,
            sa.ForeignKey("tesoreria_facturas.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "cuenta_banco_id",
            UUID,
            sa.ForeignKey("tesoreria_cuentas.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("fecha_pago", sa.Date(), nullable=False),
        sa.Column("monto", sa.Numeric(14, 2), nullable=False),
        sa.Column("metodo", sa.String(32), nullable=False, server_default="transferencia"),
        sa.Column("referencia", sa.String(128), nullable=False, server_default=""),
        sa.Column("notas", sa.Text(), nullable=True),
        sa.Column(
            "asiento_id",
            UUID,
            sa.ForeignKey("tesoreria_asientos.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "creado_por", UUID, sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
        ),
        _ts("created_at"),
    )
    op.create_index("ix_tesoreria_pagos_tenant_tipo", "tesoreria_pagos", ["tenant_id", "tipo"])
    op.create_index("ix_tesoreria_pagos_factura", "tesoreria_pagos", ["factura_id"])

    for table in (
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
    ):
        _rls(table)


def downgrade() -> None:
    for table in (
        "tesoreria_pagos",
        "tesoreria_asiento_lineas",
        "tesoreria_asientos",
        "tesoreria_facturas",
        "tesoreria_ordenes",
        "inventario_movimientos",
        "inventario_productos",
        "tesoreria_config_fiscal",
        "tesoreria_mapeo_contable",
        "tesoreria_cuentas",
    ):
        op.drop_table(table)
