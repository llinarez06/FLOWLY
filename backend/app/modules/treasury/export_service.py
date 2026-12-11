"""Exportación a Excel (.xlsx) y PDF para el módulo de Pagos y tesorería."""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.exporters import ExportSheet, build_tabular_pdf, build_xlsx, safe_filename
from app.modules.audit import service as audit
from app.modules.audit.service import Actor
from app.modules.treasury import service

ExportFormat = Literal["xlsx", "pdf"]
ExportSection = Literal[
    "resumen",
    "ordenes",
    "cuentas",
    "presupuestos",
    "bancos",
    "inventario",
    "fiscal",
    "entregas",
    "contabilidad",
]

SECTION_LABELS: dict[str, str] = {
    "resumen": "Resumen integral de tesorería",
    "ordenes": "Órdenes de compra y venta",
    "cuentas": "Cuentas por pagar y cobrar (CxP / CxC)",
    "presupuestos": "Presupuestos de proveedores",
    "bancos": "Bancos y movimientos bancarios",
    "inventario": "Catálogo e inventario",
    "fiscal": "Facturación fiscal",
    "entregas": "Notas de entrega",
    "contabilidad": "Plan de cuentas y libro diario",
}


def _d(val: Any) -> Decimal:
    if isinstance(val, Decimal):
        return val
    try:
        return Decimal(str(val or 0))
    except Exception:
        return Decimal("0")


def _sheet_summary(db: Session, tenant_id: UUID, empresa_id: UUID) -> ExportSheet:
    s = service.get_summary(db, tenant_id, empresa_id=empresa_id)
    moneda = str(s.get("moneda", "VES"))
    return ExportSheet(
        name="Resumen KPI",
        subtitle=f"Moneda base: {moneda}",
        headers=["Indicador", "Valor"],
        rows=[
            ["Saldo disponible en bancos y caja", _d(s.get("saldo_bancos_caja"))],
            ["Cuentas por pagar (CxP pendientes)", _d(s.get("cxp_pendiente"))],
            ["Facturas CxP abiertas", int(s.get("cxp_facturas_abiertas", 0))],
            ["Cuentas por cobrar (CxC pendientes)", _d(s.get("cxc_pendiente"))],
            ["Facturas CxC abiertas", int(s.get("cxc_facturas_abiertas", 0))],
            ["Valor total del inventario", _d(s.get("inventario_valor"))],
            ["Productos registrados", int(s.get("inventario_productos", 0))],
            ["Productos con stock bajo", int(s.get("inventario_stock_bajo", 0))],
            ["Órdenes de compra pendientes", int(s.get("ordenes_compra_pendientes", 0))],
            ["Órdenes de venta pendientes", int(s.get("ordenes_venta_pendientes", 0))],
            ["Asientos contables", int(s.get("asientos_total", 0))],
        ],
    )


def _sheet_orders(
    db: Session, tenant_id: UUID, empresa_id: UUID, modo: str | None = None
) -> ExportSheet:
    orders = service.list_orders(db, tenant_id, modo=modo, empresa_id=empresa_id, limit=1000)
    rows = [
        [
            o.codigo,
            "Compra" if o.modo == "compra" else "Venta",
            o.contraparte_nombre,
            o.contraparte_rif,
            o.fecha_emision,
            o.fecha_vencimiento or "",
            o.estado,
            o.moneda,
            o.subtotal,
            o.monto_exento,
            o.monto_iva,
            o.total,
        ]
        for o in orders
    ]
    return ExportSheet(
        name="Órdenes",
        subtitle=f"{len(rows)} orden(es)",
        headers=[
            "Código",
            "Modo",
            "Contraparte",
            "RIF / ID",
            "Emisión",
            "Vencimiento",
            "Estado",
            "Moneda",
            "Subtotal",
            "Exento",
            "IVA",
            "Total",
        ],
        rows=rows,
    )


def _sheet_invoices(
    db: Session, tenant_id: UUID, empresa_id: UUID, modo: str | None = None, name: str = "Facturas"
) -> ExportSheet:
    invoices = service.list_invoices(db, tenant_id, modo=modo, empresa_id=empresa_id, limit=1000)
    rows = [
        [
            f.numero_factura,
            f.numero_control,
            "CxP (Compra)" if f.modo == "compra" else "CxC (Venta)",
            f.emisor_nombre if f.modo == "compra" else f.receptor_nombre,
            f.emisor_rif if f.modo == "compra" else f.receptor_rif,
            f.fecha_emision,
            f.fecha_vencimiento or "",
            f.estado_pago,
            f.moneda,
            f.subtotal_gravado,
            f.subtotal_exento,
            f.monto_iva,
            f.total,
            f.saldo_pendiente,
        ]
        for f in invoices
    ]
    return ExportSheet(
        name=name,
        subtitle=f"{len(rows)} factura(s)",
        headers=[
            "N.º Factura",
            "N.º Control",
            "Tipo",
            "Contraparte",
            "RIF",
            "Emisión",
            "Vencimiento",
            "Estado pago",
            "Moneda",
            "Gravado",
            "Exento",
            "IVA",
            "Total",
            "Saldo pendiente",
        ],
        rows=rows,
    )


def _sheet_payments(db: Session, tenant_id: UUID, empresa_id: UUID) -> ExportSheet:
    payments = service.list_payments(db, tenant_id, empresa_id=empresa_id, limit=1000)
    rows = [
        [
            p["fecha_pago"],
            "Pago proveedor" if p["tipo"] == "pago_proveedor" else "Cobro cliente",
            p["numero_factura"],
            p["contraparte_nombre"],
            p.get("proveedor_rif") or "",
            p.get("banco_nombre") or p["cuenta_banco_nombre"],
            p["metodo"],
            p["referencia"],
            "Sí" if p.get("tiene_comprobante") else "No",
            _d(p["monto"]),
        ]
        for p in payments
    ]
    return ExportSheet(
        name="Pagos y cobros",
        subtitle=f"{len(rows)} movimiento(s)",
        headers=[
            "Fecha",
            "Tipo",
            "Factura",
            "Proveedor / Cliente",
            "RIF / ID",
            "Banco / Plataforma",
            "Método",
            "Referencia",
            "Comprobante",
            "Monto",
        ],
        rows=rows,
    )


def _sheet_banks(db: Session, tenant_id: UUID, empresa_id: UUID) -> list[ExportSheet]:
    accounts = service.list_bank_accounts(db, tenant_id, empresa_id=empresa_id)
    movs = service.list_bank_movements(db, tenant_id, empresa_id=empresa_id, limit=1000)
    s_acc = ExportSheet(
        name="Cuentas bancarias",
        subtitle=f"{len(accounts)} cuenta(s)",
        headers=[
            "Banco",
            "N.º Cuenta",
            "Tipo",
            "Titular",
            "Moneda",
            "Saldo inicial",
            "Saldo actual",
            "Activa",
        ],
        rows=[
            [
                a["banco_nombre"],
                a["numero_cuenta"],
                a["tipo_cuenta"],
                a["titular"],
                a["moneda"],
                _d(a["saldo_inicial"]),
                _d(a["saldo_actual"]),
                bool(a["activa"]),
            ]
            for a in accounts
        ],
    )
    s_mov = ExportSheet(
        name="Movimientos bancarios",
        subtitle=f"{len(movs)} registro(s)",
        headers=["Fecha", "Banco", "Tipo", "Destino", "Referencia", "Descripción", "Monto"],
        rows=[
            [
                m["fecha"],
                m["banco_nombre"],
                m["tipo"],
                m.get("banco_destino_nombre") or "",
                m["referencia"],
                m["descripcion"],
                _d(m["monto"]),
            ]
            for m in movs
        ],
    )
    return [s_acc, s_mov]


def _sheet_budgets(db: Session, tenant_id: UUID, empresa_id: UUID) -> ExportSheet:
    budgets = service.list_budgets(db, tenant_id, empresa_id=empresa_id)
    rows = [
        [
            b["nombre"],
            b["periodo"],
            b["categoria"],
            b["moneda"],
            _d(b["monto_asignado"]),
            _d(b["monto_ejecutado"]),
            _d(b["monto_disponible"]),
            f"{b['porcentaje_ejecutado']}%",
            b["estado"],
            b["fecha_inicio"],
            b.get("fecha_fin") or "",
        ]
        for b in budgets
    ]
    return ExportSheet(
        name="Presupuestos",
        subtitle=f"{len(rows)} presupuesto(s)",
        headers=[
            "Nombre",
            "Período",
            "Categoría",
            "Moneda",
            "Asignado",
            "Ejecutado",
            "Disponible",
            "% Ejec.",
            "Estado",
            "Inicio",
            "Fin",
        ],
        rows=rows,
    )


def _sheet_inventory(db: Session, tenant_id: UUID, empresa_id: UUID) -> ExportSheet:
    products = service.list_products(db, tenant_id, empresa_id=empresa_id, limit=1000)
    rows = [
        [
            p.sku,
            p.nombre,
            p.almacen_nombre or "Sin almacén",
            p.almacen_ubicacion or "",
            p.categoria,
            p.unidad,
            p.stock_actual,
            p.stock_minimo,
            p.costo_unitario,
            p.precio_venta,
            "Exento" if p.condicion_fiscal == "exento" else "Gravable",
            p.porcentaje_retencion,
            (p.stock_actual * p.costo_unitario).quantize(Decimal("0.01")),
        ]
        for p in products
    ]
    return ExportSheet(
        name="Inventario",
        subtitle=f"{len(rows)} producto(s)",
        headers=[
            "SKU",
            "Producto",
            "Almacén",
            "Ubicación",
            "Categoría",
            "Unidad",
            "Stock",
            "Mínimo",
            "Costo unit.",
            "Precio venta",
            "Cond. fiscal",
            "% Retención",
            "Valor costo",
        ],
        rows=rows,
    )


def _sheet_delivery_notes(db: Session, tenant_id: UUID, empresa_id: UUID) -> ExportSheet:
    notes = service.list_delivery_notes(db, tenant_id, empresa_id=empresa_id)
    rows = [
        [
            n.numero_nota,
            "Recepción" if n.modo == "compra" else "Despacho",
            n.contraparte_nombre,
            n.contraparte_rif,
            n.fecha_emision,
            n.fecha_entrega or "",
            n.estado,
            n.transportista,
            n.recibido_por,
            n.direccion_entrega,
        ]
        for n in notes
    ]
    return ExportSheet(
        name="Notas de entrega",
        subtitle=f"{len(rows)} nota(s)",
        headers=[
            "N.º Nota",
            "Tipo",
            "Contraparte",
            "RIF",
            "Emisión",
            "Entrega",
            "Estado",
            "Transportista",
            "Recibido por",
            "Dirección",
        ],
        rows=rows,
    )


def _sheet_accounting(db: Session, tenant_id: UUID, empresa_id: UUID) -> list[ExportSheet]:
    accounts = service.list_accounts_with_balances(db, tenant_id, empresa_id=empresa_id)
    entries = service.list_journal_entries(db, tenant_id, empresa_id=empresa_id, limit=500)
    s_plan = ExportSheet(
        name="Plan de cuentas",
        subtitle=f"{len(accounts)} cuenta(s)",
        headers=["Código", "Cuenta", "Tipo", "Naturaleza", "Moneda", "Debe", "Haber", "Saldo"],
        rows=[
            [
                a["codigo"],
                a["nombre"],
                a["tipo"],
                a["naturaleza"],
                a["moneda"],
                _d(a.get("debe_total", 0)),
                _d(a.get("haber_total", 0)),
                _d(a.get("saldo", 0)),
            ]
            for a in accounts
        ],
    )
    s_journal = ExportSheet(
        name="Libro diario",
        subtitle=f"{len(entries)} asiento(s)",
        headers=[
            "Asiento",
            "Fecha",
            "Proceso",
            "Referencia",
            "Descripción",
            "Total Debe",
            "Total Haber",
        ],
        rows=[
            [
                f"#{e['numero']}",
                e["fecha"],
                e["proceso"],
                e.get("referencia_codigo") or "",
                e["descripcion"],
                _d(e["total_debe"]),
                _d(e["total_haber"]),
            ]
            for e in entries
        ],
    )
    return [s_plan, s_journal]


def export_treasury(
    db: Session,
    tenant_id: UUID,
    actor: Actor,
    *,
    section: str,
    fmt: ExportFormat,
    empresa_id: UUID | None = None,
    modo: str | None = None,
) -> tuple[bytes, str, str]:
    """Construye el archivo Excel (.xlsx) o PDF para una sección de Pagos y tesorería."""
    if section not in SECTION_LABELS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Sección de exportación inválida: {section}",
        )
    company = service.ensure_defaults(db, tenant_id, empresa_id)
    emp_id = company.id
    db.commit()

    sheets: list[ExportSheet] = []
    if section == "resumen":
        sheets.append(_sheet_summary(db, tenant_id, emp_id))
        sheets.extend(_sheet_banks(db, tenant_id, emp_id))
        sheets.append(_sheet_inventory(db, tenant_id, emp_id))
        sheets.append(_sheet_orders(db, tenant_id, emp_id))
        sheets.append(_sheet_invoices(db, tenant_id, emp_id, name="Facturas CxP-CxC"))
        sheets.append(_sheet_payments(db, tenant_id, emp_id))
        sheets.append(_sheet_delivery_notes(db, tenant_id, emp_id))
        sheets.append(_sheet_budgets(db, tenant_id, emp_id))
        sheets.extend(_sheet_accounting(db, tenant_id, emp_id))
    elif section == "ordenes":
        sheets.append(_sheet_orders(db, tenant_id, emp_id, modo=modo))
    elif section == "cuentas":
        sheets.append(_sheet_invoices(db, tenant_id, emp_id, modo=modo, name="CxP y CxC"))
        sheets.append(_sheet_payments(db, tenant_id, emp_id))
    elif section == "presupuestos":
        sheets.append(_sheet_budgets(db, tenant_id, emp_id))
    elif section == "bancos":
        sheets.extend(_sheet_banks(db, tenant_id, emp_id))
    elif section == "inventario":
        sheets.append(_sheet_inventory(db, tenant_id, emp_id))
    elif section == "fiscal":
        sheets.append(_sheet_invoices(db, tenant_id, emp_id, modo=modo, name="Facturación fiscal"))
    elif section == "entregas":
        sheets.append(_sheet_delivery_notes(db, tenant_id, emp_id))
    elif section == "contabilidad":
        sheets.extend(_sheet_accounting(db, tenant_id, emp_id))

    label = SECTION_LABELS[section]
    title = f"Pagos y tesorería · {label}"
    subtitle = f"Empresa: {company.nombre}" + (f" ({company.rif})" if company.rif else "")
    base_name = f"tesoreria_{section}_{company.nombre}"

    if fmt == "xlsx":
        data = build_xlsx(sheets, title=f"{title} — {company.nombre}")
        mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        filename = safe_filename(base_name, "xlsx")
    else:
        data = build_tabular_pdf(title, subtitle, sheets, landscape=True)
        mime = "application/pdf"
        filename = safe_filename(base_name, "pdf")

    audit.record_by(
        db,
        actor,
        "tesoreria.exportado",
        "tesoreria",
        descripcion=f"Exportó {label} ({fmt.upper()}) de {company.nombre}",
        detalles={"section": section, "format": fmt, "empresa_id": str(emp_id)},
    )
    db.commit()
    return data, mime, filename
