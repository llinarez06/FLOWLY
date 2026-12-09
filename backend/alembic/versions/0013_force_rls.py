"""Aplica FORCE ROW LEVEL SECURITY a todas las tablas con RLS habilitado (SEC-11).

Garantiza que las políticas RLS multi-tenant se apliquen incluso cuando la
conexión utiliza el rol dueño de las tablas (p. ej. bases gestionadas PaaS),
además del rol de aplicación sin privilegios ``gdd_app``.

Revision ID: 0013_force_rls
Revises: 0012_security_hardening
Create Date: 2026-12-09
"""

from __future__ import annotations

from alembic import op

revision = "0013_force_rls"
down_revision = "0012_security_hardening"
branch_labels = None
depends_on = None

RLS_TABLES = (
    "auditoria_eventos",
    "casos",
    "categorias_caso",
    "definiciones_caso",
    "diccionario_items",
    "diccionarios",
    "documento_versiones",
    "documentos",
    "inventario_movimientos",
    "inventario_productos",
    "reportes_definiciones",
    "roles",
    "tareas",
    "tesoreria_asiento_lineas",
    "tesoreria_asientos",
    "tesoreria_bancos",
    "tesoreria_config_fiscal",
    "tesoreria_cuentas",
    "tesoreria_empresas",
    "tesoreria_facturas",
    "tesoreria_mapeo_contable",
    "tesoreria_movimientos_bancarios",
    "tesoreria_notas_entrega",
    "tesoreria_ordenes",
    "tesoreria_pagos",
    "tesoreria_presupuestos",
    "user_roles",
    "users",
    "workflow_definiciones",
    "workflow_instancias",
)


def upgrade() -> None:
    for table in RLS_TABLES:
        op.execute(f'ALTER TABLE "{table}" FORCE ROW LEVEL SECURITY')


def downgrade() -> None:
    for table in RLS_TABLES:
        op.execute(f'ALTER TABLE "{table}" NO FORCE ROW LEVEL SECURITY')
