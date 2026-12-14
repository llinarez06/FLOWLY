"""Índices FK y compuestos de rendimiento para tesorería, auditoría y tareas.

Revision ID: 0020_perf_indexes
Revises: 0019_sales_order_credit_dn_auth
Create Date: 2026-12-14
"""

from __future__ import annotations

from alembic import op

revision = "0020_perf_indexes"
down_revision = "0019_sales_order_credit_dn_auth"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index("ix_tesoreria_facturas_orden_id", "tesoreria_facturas", ["orden_id"])
    op.create_index("ix_tesoreria_notas_entrega_orden_id", "tesoreria_notas_entrega", ["orden_id"])
    op.create_index(
        "ix_tesoreria_notas_entrega_factura_id", "tesoreria_notas_entrega", ["factura_id"]
    )
    op.create_index(
        "ix_tesoreria_ordenes_emp_created",
        "tesoreria_ordenes",
        ["tenant_id", "empresa_id", "created_at"],
    )
    op.create_index(
        "ix_tesoreria_facturas_emp_modo_estado",
        "tesoreria_facturas",
        ["tenant_id", "empresa_id", "modo", "estado_pago"],
    )
    op.create_index(
        "ix_tesoreria_notas_emp_created",
        "tesoreria_notas_entrega",
        ["tenant_id", "empresa_id", "created_at"],
    )
    op.create_index(
        "ix_inventario_movimientos_emp_created",
        "inventario_movimientos",
        ["tenant_id", "empresa_id", "created_at"],
    )
    op.create_index(
        "ix_auditoria_eventos_tenant_entidad",
        "auditoria_eventos",
        ["tenant_id", "entidad_id", "created_at"],
    )
    op.create_index(
        "ix_tareas_tenant_estado_vence",
        "tareas",
        ["tenant_id", "estado", "vence_en"],
    )


def downgrade() -> None:
    op.drop_index("ix_tareas_tenant_estado_vence", table_name="tareas")
    op.drop_index("ix_auditoria_eventos_tenant_entidad", table_name="auditoria_eventos")
    op.drop_index("ix_inventario_movimientos_emp_created", table_name="inventario_movimientos")
    op.drop_index("ix_tesoreria_notas_emp_created", table_name="tesoreria_notas_entrega")
    op.drop_index("ix_tesoreria_facturas_emp_modo_estado", table_name="tesoreria_facturas")
    op.drop_index("ix_tesoreria_ordenes_emp_created", table_name="tesoreria_ordenes")
    op.drop_index("ix_tesoreria_notas_entrega_factura_id", table_name="tesoreria_notas_entrega")
    op.drop_index("ix_tesoreria_notas_entrega_orden_id", table_name="tesoreria_notas_entrega")
    op.drop_index("ix_tesoreria_facturas_orden_id", table_name="tesoreria_facturas")
