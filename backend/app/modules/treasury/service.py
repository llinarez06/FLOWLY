"""Lógica de negocio de Pagos y tesorería: inventario, compras/ventas, fiscal y contabilidad."""

from __future__ import annotations

import hashlib
import io
import re
import threading
from collections.abc import Iterator, Sequence
from datetime import UTC, date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, BinaryIO
from uuid import UUID, uuid4

from fastapi import HTTPException, status
from sqlalchemy import case, func, or_, select, text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.file_security import FileRejectedError, inspect_upload
from app.core.logging import log
from app.core.storage import StorageError, build_key, get_storage
from app.modules.audit import service as audit
from app.modules.audit.service import Actor
from app.modules.cases.models import Case
from app.modules.documents.models import Document
from app.modules.taxonomy.models import CaseCategory
from app.modules.treasury.invoice_pdf import (
    render_delivery_note_pdf,
    render_fiscal_invoice_pdf,
)
from app.modules.treasury.models import (
    Account,
    AccountingMapping,
    BankAccount,
    BankMovement,
    Branch,
    DeliveryNote,
    FiscalConfig,
    FiscalInvoice,
    InventoryMovement,
    JournalEntry,
    JournalLine,
    PaymentRecord,
    Product,
    SupplierBudget,
    TreasuryCompany,
    TreasuryOrder,
    Warehouse,
)
from app.modules.treasury.schemas import (
    AccountCreate,
    AccountingMappingUpsert,
    AccountUpdate,
    BankAccountCreate,
    BankAccountUpdate,
    BankMovementCreate,
    BranchCreate,
    BranchUpdate,
    CompanyCreate,
    CompanyUpdate,
    DeliveryNoteAuthorizeRequest,
    DeliveryNoteCreate,
    DeliveryNoteUpdate,
    FiscalConfigUpdate,
    ManualJournalCreate,
    OrderCreate,
    OrderInvoiceRequest,
    PaymentCreate,
    PosCheckoutRequest,
    ProductCreate,
    ProductUpdate,
    StockAdjustCreate,
    SupplierBudgetCreate,
    SupplierBudgetUpdate,
    WarehouseCreate,
    WarehouseUpdate,
)

Q2 = Decimal("0.01")
Q3 = Decimal("0.001")

DEFAULT_NATURE: dict[str, str] = {
    "activo": "deudora",
    "gasto": "deudora",
    "pasivo": "acreedora",
    "patrimonio": "acreedora",
    "ingreso": "acreedora",
}

DEFAULT_ACCOUNTS: tuple[tuple[str, str, str, str, bool], ...] = (
    ("1.1.01", "Caja General", "activo", "deudora", True),
    ("1.1.02", "Bancos Nacionales", "activo", "deudora", True),
    ("1.1.03", "Cuentas por Cobrar Clientes", "activo", "deudora", False),
    ("1.1.04", "Inventario de Mercancías", "activo", "deudora", False),
    ("1.1.05", "IVA Crédito Fiscal", "activo", "deudora", False),
    ("2.1.01", "Cuentas por Pagar Proveedores", "pasivo", "acreedora", False),
    ("2.1.02", "IVA Débito Fiscal", "pasivo", "acreedora", False),
    ("3.1.01", "Capital Social", "patrimonio", "acreedora", False),
    ("4.1.01", "Ingresos por Ventas", "ingreso", "acreedora", False),
    ("5.1.01", "Costo de Ventas", "gasto", "deudora", False),
    ("5.1.02", "Ajustes y Mermas de Inventario", "gasto", "deudora", False),
)

# proceso -> (descripcion, codigo_debe, codigo_haber, codigo_impuesto)
DEFAULT_MAPPINGS: tuple[tuple[str, str, str, str, str | None], ...] = (
    (
        "compra",
        "Compra a proveedor: ingreso a inventario, IVA crédito fiscal y cuenta por pagar",
        "1.1.04",
        "2.1.01",
        "1.1.05",
    ),
    (
        "pago_proveedor",
        "Pago a proveedor: cancelación de cuenta por pagar contra banco o caja",
        "2.1.01",
        "1.1.02",
        None,
    ),
    (
        "venta",
        "Venta siendo proveedor: cuenta por cobrar contra ingresos por ventas e IVA débito fiscal",
        "1.1.03",
        "4.1.01",
        "2.1.02",
    ),
    (
        "costo_venta",
        "Rebaja de inventario por venta: reconocimiento de costo de ventas",
        "5.1.01",
        "1.1.04",
        None,
    ),
    (
        "cobro_cliente",
        "Cobro de cliente: ingreso a banco o caja contra cuenta por cobrar",
        "1.1.02",
        "1.1.03",
        None,
    ),
    (
        "ajuste_inventario",
        "Ajuste manual de inventario: variación de existencias contra ajustes y mermas",
        "1.1.04",
        "5.1.02",
        None,
    ),
)

DEFAULT_DYNAMIC_FIELDS: list[dict[str, Any]] = [
    {
        "key": "condicion_pago",
        "label": "Condición de pago",
        "type": "text",
        "required": False,
        "default_value": "Crédito 30 días",
    },
    {
        "key": "orden_referencia",
        "label": "Orden / Nota de entrega",
        "type": "text",
        "required": False,
        "default_value": "",
    },
    {
        "key": "observaciones_fiscales",
        "label": "Observaciones fiscales",
        "type": "text",
        "required": False,
        "default_value": "",
    },
]


def _q2(value: Decimal | int | float) -> Decimal:
    return Decimal(str(value)).quantize(Q2, rounding=ROUND_HALF_UP)


def _q3(value: Decimal | int | float) -> Decimal:
    return Decimal(str(value)).quantize(Q3, rounding=ROUND_HALF_UP)


_bootstrapped_lock = threading.Lock()
_bootstrapped_companies: set[tuple[UUID, UUID]] = set()


def _ensure_defaults_state(
    db: Session, tenant_id: UUID, empresa_id: UUID | None = None
) -> tuple[TreasuryCompany, bool]:
    """Resuelve la empresa activa e inicializa cuentas, mapeos, config fiscal y bancos.

    Retorna ``(company, created_any)`` evitando consultas redundantes cuando la empresa
    ya fue verificada en este proceso.
    """
    created_any = False
    if empresa_id is not None:
        company = db.execute(
            select(TreasuryCompany).where(
                TreasuryCompany.tenant_id == tenant_id, TreasuryCompany.id == empresa_id
            )
        ).scalar_one_or_none()
        if company is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Empresa no encontrada"
            )
    else:
        company = (
            db.execute(
                select(TreasuryCompany)
                .where(TreasuryCompany.tenant_id == tenant_id)
                .order_by(TreasuryCompany.activa.desc(), TreasuryCompany.created_at.asc())
            )
            .scalars()
            .first()
        )
        if company is None:
            from app.modules.tenants.models import Tenant

            tenant_row = db.get(Tenant, tenant_id)
            tenant_name = (tenant_row.name if tenant_row else "").strip() or "Empresa Principal"
            company = TreasuryCompany(
                tenant_id=tenant_id,
                nombre=tenant_name,
                rif="",
                direccion_fiscal="",
                telefono="",
                correo="",
                moneda="VES",
            )
            db.add(company)
            db.flush()
            created_any = True

    emp_id = company.id
    cache_key = (tenant_id, emp_id)
    if not created_any:
        with _bootstrapped_lock:
            is_bootstrapped = cache_key in _bootstrapped_companies
        if is_bootstrapped:
            has_cfg = (
                db.execute(
                    select(FiscalConfig.id).where(
                        FiscalConfig.tenant_id == tenant_id, FiscalConfig.empresa_id == emp_id
                    )
                ).scalar_one_or_none()
                is not None
            )
            if has_cfg:
                return company, False
            with _bootstrapped_lock:
                _bootstrapped_companies.discard(cache_key)

    moneda = company.moneda or "VES"

    existing_accounts = {
        acc.codigo: acc
        for acc in db.execute(
            select(Account).where(Account.tenant_id == tenant_id, Account.empresa_id == emp_id)
        ).scalars()
    }
    if not existing_accounts:
        for codigo, nombre, tipo, naturaleza, es_banco in DEFAULT_ACCOUNTS:
            acc = Account(
                tenant_id=tenant_id,
                empresa_id=emp_id,
                codigo=codigo,
                nombre=nombre,
                tipo=tipo,
                naturaleza=naturaleza,
                es_banco_caja=es_banco,
                moneda=moneda,
                activa=True,
            )
            db.add(acc)
            existing_accounts[codigo] = acc
        db.flush()
        created_any = True

    existing_mappings = {
        m.proceso
        for m in db.execute(
            select(AccountingMapping).where(
                AccountingMapping.tenant_id == tenant_id,
                AccountingMapping.empresa_id == emp_id,
            )
        ).scalars()
    }
    for proceso, descripcion, debe_code, haber_code, tax_code in DEFAULT_MAPPINGS:
        if proceso in existing_mappings:
            continue
        c_debe = existing_accounts.get(debe_code)
        c_haber = existing_accounts.get(haber_code)
        if c_debe is None or c_haber is None:
            continue
        c_tax = existing_accounts.get(tax_code) if tax_code else None
        db.add(
            AccountingMapping(
                tenant_id=tenant_id,
                empresa_id=emp_id,
                proceso=proceso,
                descripcion=descripcion,
                cuenta_debe_id=c_debe.id,
                cuenta_haber_id=c_haber.id,
                cuenta_impuesto_id=c_tax.id if c_tax else None,
                activo=True,
            )
        )
        created_any = True

    cfg = db.execute(
        select(FiscalConfig).where(
            FiscalConfig.tenant_id == tenant_id, FiscalConfig.empresa_id == emp_id
        )
    ).scalar_one_or_none()
    if cfg is None:
        cfg = FiscalConfig(
            tenant_id=tenant_id,
            empresa_id=emp_id,
            razon_social=company.nombre,
            rif=company.rif or "J-00000000-0",
            direccion_fiscal=company.direccion_fiscal or "",
            telefono=company.telefono or "",
            prefijo_factura="FAC",
            serie_control="00",
            siguiente_numero=1,
            siguiente_control=1,
            alicuota_iva=Decimal("16.00"),
            moneda_defecto=moneda,
            pie_legal=(
                "Documento fiscal emitido conforme a la normativa SENIAT vigente. "
                "Conserve este comprobante para efectos de auditoría y crédito fiscal."
            ),
            campos_dinamicos=list(DEFAULT_DYNAMIC_FIELDS),
        )
        db.add(cfg)
        created_any = True

    has_banks = (
        db.execute(
            select(func.count(BankAccount.id)).where(
                BankAccount.tenant_id == tenant_id, BankAccount.empresa_id == emp_id
            )
        ).scalar_one()
        > 0
    )
    if not has_banks:
        acc_banco = existing_accounts.get("1.1.02")
        acc_caja = existing_accounts.get("1.1.01")
        if acc_banco:
            db.add(
                BankAccount(
                    tenant_id=tenant_id,
                    empresa_id=emp_id,
                    cuenta_contable_id=acc_banco.id,
                    banco_nombre="Banco Principal · Cuenta Corriente",
                    numero_cuenta="",
                    tipo_cuenta="corriente",
                    titular=company.nombre,
                    moneda=moneda,
                    saldo_inicial=Decimal("0.00"),
                )
            )
            created_any = True
        if acc_caja:
            db.add(
                BankAccount(
                    tenant_id=tenant_id,
                    empresa_id=emp_id,
                    cuenta_contable_id=acc_caja.id,
                    banco_nombre="Caja Principal",
                    numero_cuenta="CAJA-001",
                    tipo_cuenta="caja",
                    titular=company.nombre,
                    moneda=moneda,
                    saldo_inicial=Decimal("0.00"),
                )
            )
            created_any = True

    if created_any:
        db.flush()
    with _bootstrapped_lock:
        _bootstrapped_companies.add(cache_key)
    return company, created_any


def ensure_defaults(
    db: Session, tenant_id: UUID, empresa_id: UUID | None = None
) -> TreasuryCompany:
    """Resuelve la empresa activa e inicializa sus valores por defecto dentro de la tx."""
    company, _ = _ensure_defaults_state(db, tenant_id, empresa_id)
    return company


def ensure_defaults_for_read(
    db: Session, tenant_id: UUID, empresa_id: UUID | None = None
) -> TreasuryCompany:
    """Versión para endpoints GET: evita db.commit() cuando no se crearon defaults nuevos."""
    company, created_any = _ensure_defaults_state(db, tenant_id, empresa_id)
    if created_any:
        db.commit()
    return company


def seed_demo_treasury(db: Session, tenant_id: UUID) -> None:
    """Precarga catálogo demo de inventario y saldo inicial de bancos (idempotente)."""
    primary = ensure_defaults(db, tenant_id)
    emp_id = primary.id
    has_products = (
        db.execute(
            select(func.count(Product.id)).where(
                Product.tenant_id == tenant_id, Product.empresa_id == emp_id
            )
        ).scalar_one()
        > 0
    )
    if not has_products:
        demo_products = [
            Product(
                tenant_id=tenant_id,
                empresa_id=emp_id,
                sku="PRD-001",
                nombre="Licencia Enterprise Flowly (Anual)",
                descripcion="Suscripción anual por usuario corporativo con módulo documental.",
                categoria="Software",
                unidad="licencia",
                stock_actual=Decimal("25.000"),
                stock_minimo=Decimal("5.000"),
                costo_unitario=Decimal("120.00"),
                precio_venta=Decimal("240.00"),
                aplica_iva=True,
            ),
            Product(
                tenant_id=tenant_id,
                empresa_id=emp_id,
                sku="PRD-002",
                nombre="Escáner Documental Duplex Pro",
                descripcion="Escáner de alta velocidad 60 ppm para digitalización masiva.",
                categoria="Hardware",
                unidad="unidad",
                stock_actual=Decimal("12.000"),
                stock_minimo=Decimal("3.000"),
                costo_unitario=Decimal("380.00"),
                precio_venta=Decimal("590.00"),
                aplica_iva=True,
            ),
            Product(
                tenant_id=tenant_id,
                empresa_id=emp_id,
                sku="PRD-003",
                nombre="Resma Papel Seguridad A4 (500 hojas)",
                descripcion="Papel certificado libre de ácido para archivo físico y fiscal.",
                categoria="Insumos",
                unidad="resma",
                stock_actual=Decimal("40.000"),
                stock_minimo=Decimal("10.000"),
                costo_unitario=Decimal("8.50"),
                precio_venta=Decimal("15.00"),
                aplica_iva=True,
            ),
        ]
        for prod in demo_products:
            db.add(prod)
        db.flush()

    has_entries = (
        db.execute(
            select(func.count(JournalEntry.id)).where(
                JournalEntry.tenant_id == tenant_id, JournalEntry.empresa_id == emp_id
            )
        ).scalar_one()
        > 0
    )
    if not has_entries:
        accounts = {
            a.codigo: a
            for a in db.execute(
                select(Account).where(Account.tenant_id == tenant_id, Account.empresa_id == emp_id)
            ).scalars()
        }
        banco = accounts.get("1.1.02")
        inv = accounts.get("1.1.04")
        cap = accounts.get("3.1.01")
        if banco and inv and cap:
            inv_val = _q2(
                Decimal("25") * Decimal("120")
                + Decimal("12") * Decimal("380")
                + Decimal("40") * Decimal("8.50")
            )
            cash_val = Decimal("25000.00")
            total = _q2(inv_val + cash_val)
            _post_journal(
                db,
                tenant_id=tenant_id,
                empresa_id=emp_id,
                fecha=date.today(),
                proceso="apertura",
                descripcion="Asiento de apertura: bancos e inventario inicial",
                referencia_tipo="apertura",
                referencia_id=None,
                referencia_codigo="AP-0001",
                lines=[
                    (banco.id, "Saldo inicial en Bancos Nacionales", cash_val, Decimal("0.00")),
                    (inv.id, "Inventario inicial valorizado", inv_val, Decimal("0.00")),
                    (cap.id, "Capital Social inicial", Decimal("0.00"), total),
                ],
                actor=None,
            )

    companies = list(
        db.execute(
            select(TreasuryCompany)
            .where(TreasuryCompany.tenant_id == tenant_id)
            .order_by(TreasuryCompany.created_at.asc())
        ).scalars()
    )
    if len(companies) < 2:
        second = TreasuryCompany(
            tenant_id=tenant_id,
            nombre="Inversiones Flowly Logística, S.A.",
            rif="J-40987654-3",
            direccion_fiscal="Zona Industrial La Yaguara, Caracas, Venezuela",
            telefono="+58 212 555-0240",
            correo="finanzas@logistica.flowly.com",
            moneda="VES",
        )
        db.add(second)
        db.flush()
        ensure_defaults(db, tenant_id, second.id)
        companies.append(second)
    else:
        for comp in companies[1:]:
            ensure_defaults(db, tenant_id, comp.id)

    has_budgets = (
        db.execute(
            select(func.count(SupplierBudget.id)).where(SupplierBudget.tenant_id == tenant_id)
        ).scalar_one()
        > 0
    )
    if not has_budgets and companies:
        today = date.today()
        period_label = today.strftime("%Y-%m")
        db.add(
            SupplierBudget(
                tenant_id=tenant_id,
                empresa_id=companies[0].id,
                nombre=f"Presupuesto Proveedores {period_label}",
                periodo=period_label,
                categoria="Inventario y proveedores",
                moneda="VES",
                monto_asignado=Decimal("15000.00"),
                monto_ejecutado=Decimal("0.00"),
                fecha_inicio=today.replace(day=1),
                fecha_fin=today + timedelta(days=30),
                estado="activo",
                notas="Partida mensual autorizada para pagos a proveedores operativos.",
            )
        )
        if len(companies) > 1:
            db.add(
                SupplierBudget(
                    tenant_id=tenant_id,
                    empresa_id=companies[1].id,
                    nombre=f"Presupuesto Logística y Servicios {period_label}",
                    periodo=period_label,
                    categoria="Servicios y fletes",
                    moneda="VES",
                    monto_asignado=Decimal("8000.00"),
                    monto_ejecutado=Decimal("0.00"),
                    fecha_inicio=today.replace(day=1),
                    fecha_fin=today + timedelta(days=30),
                    estado="activo",
                    notas="Fondo destinado a pagos de proveedores de logística.",
                )
            )
        db.flush()


# --- Helpers contables -------------------------------------------------------
def _lock_sequence(db: Session, empresa_id: UUID, kind: str) -> None:
    """Lock transaccional por empresa/correlativo para evitar colisiones concurrentes."""
    db.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 0))"),
        {"k": f"seq:{empresa_id}:{kind}"},
    )


def _next_journal_number(db: Session, tenant_id: UUID, empresa_id: UUID) -> int:
    _lock_sequence(db, empresa_id, "journal")
    last = db.execute(
        select(func.coalesce(func.max(JournalEntry.numero), 0)).where(
            JournalEntry.tenant_id == tenant_id, JournalEntry.empresa_id == empresa_id
        )
    ).scalar_one()
    return int(last) + 1


def _post_journal(
    db: Session,
    *,
    tenant_id: UUID,
    empresa_id: UUID,
    fecha: date,
    proceso: str,
    descripcion: str,
    referencia_tipo: str | None,
    referencia_id: UUID | None,
    referencia_codigo: str | None,
    lines: list[tuple[UUID, str, Decimal, Decimal]],
    actor: Actor | None,
) -> JournalEntry:
    clean_lines: list[tuple[UUID, str, Decimal, Decimal]] = []
    total_debe = Decimal("0.00")
    total_haber = Decimal("0.00")
    for cuenta_id, desc, debe, haber in lines:
        d = _q2(debe)
        h = _q2(haber)
        if d == 0 and h == 0:
            continue
        if d < 0 or h < 0 or (d > 0 and h > 0):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    "Cada línea del asiento debe tener monto positivo solo en Debe o solo en Haber"
                ),
            )
        total_debe += d
        total_haber += h
        clean_lines.append((cuenta_id, desc, d, h))

    if not clean_lines or total_debe != total_haber:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"El asiento contable no cuadra (Debe {total_debe} != Haber {total_haber})",
        )

    entry = JournalEntry(
        tenant_id=tenant_id,
        empresa_id=empresa_id,
        numero=_next_journal_number(db, tenant_id, empresa_id),
        fecha=fecha,
        proceso=proceso,
        descripcion=descripcion[:256],
        referencia_tipo=referencia_tipo,
        referencia_id=referencia_id,
        referencia_codigo=referencia_codigo,
        total_debe=total_debe,
        total_haber=total_haber,
        creado_por=actor.id if actor else None,
    )
    db.add(entry)
    db.flush()
    for cuenta_id, desc, d, h in clean_lines:
        db.add(
            JournalLine(
                tenant_id=tenant_id,
                empresa_id=empresa_id,
                asiento_id=entry.id,
                cuenta_id=cuenta_id,
                descripcion=desc[:256],
                debe=d,
                haber=h,
            )
        )
    db.flush()
    return entry


def _get_mapping(db: Session, tenant_id: UUID, empresa_id: UUID, proceso: str) -> AccountingMapping:
    mapping = db.execute(
        select(AccountingMapping).where(
            AccountingMapping.tenant_id == tenant_id,
            AccountingMapping.empresa_id == empresa_id,
            AccountingMapping.proceso == proceso,
            AccountingMapping.activo.is_(True),
        )
    ).scalar_one_or_none()
    if mapping is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"No existe un mapeo contable activo para el proceso «{proceso}». "
                "Configúrelo en la pestaña Contabilidad → Mapeo contable."
            ),
        )
    return mapping


def _get_account_or_404(
    db: Session, tenant_id: UUID, account_id: UUID, *, empresa_id: UUID | None = None
) -> Account:
    stmt = select(Account).where(Account.tenant_id == tenant_id, Account.id == account_id)
    if empresa_id is not None:
        stmt = stmt.where(Account.empresa_id == empresa_id)
    acc = db.execute(stmt).scalar_one_or_none()
    if acc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Cuenta contable no encontrada"
        )
    return acc


def _get_product_or_404(
    db: Session, tenant_id: UUID, product_id: UUID, *, empresa_id: UUID | None = None
) -> Product:
    stmt = select(Product).where(Product.tenant_id == tenant_id, Product.id == product_id)
    if empresa_id is not None:
        stmt = stmt.where(Product.empresa_id == empresa_id)
    prod = db.execute(stmt).scalar_one_or_none()
    if prod is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Producto de inventario no encontrado"
        )
    return prod


# --- Plan de cuentas ---------------------------------------------------------
def list_accounts_with_balances(
    db: Session,
    tenant_id: UUID,
    *,
    empresa_id: UUID | None = None,
    _resolved_emp_id: UUID | None = None,
) -> list[dict[str, Any]]:
    emp_id = _resolved_emp_id or ensure_defaults_for_read(db, tenant_id, empresa_id).id
    accounts = list(
        db.execute(
            select(Account)
            .where(Account.tenant_id == tenant_id, Account.empresa_id == emp_id)
            .order_by(Account.codigo)
        ).scalars()
    )
    sums = db.execute(
        select(
            JournalLine.cuenta_id,
            func.coalesce(func.sum(JournalLine.debe), 0),
            func.coalesce(func.sum(JournalLine.haber), 0),
        )
        .where(JournalLine.tenant_id == tenant_id, JournalLine.empresa_id == emp_id)
        .group_by(JournalLine.cuenta_id)
    ).all()
    by_id: dict[UUID, tuple[Decimal, Decimal]] = {
        cid: (_q2(debe), _q2(haber)) for cid, debe, haber in sums
    }
    rows: list[dict[str, Any]] = []
    for acc in accounts:
        debe, haber = by_id.get(acc.id, (Decimal("0.00"), Decimal("0.00")))
        saldo = _q2(debe - haber) if acc.naturaleza == "deudora" else _q2(haber - debe)
        rows.append(
            {
                "id": acc.id,
                "codigo": acc.codigo,
                "nombre": acc.nombre,
                "tipo": acc.tipo,
                "naturaleza": acc.naturaleza,
                "es_banco_caja": acc.es_banco_caja,
                "moneda": acc.moneda,
                "activa": acc.activa,
                "debe_total": debe,
                "haber_total": haber,
                "saldo": saldo,
            }
        )
    return rows


def create_account(
    db: Session,
    tenant_id: UUID,
    payload: AccountCreate,
    actor: Actor,
    *,
    empresa_id: UUID | None = None,
) -> dict[str, Any]:
    company = ensure_defaults(db, tenant_id, empresa_id)
    emp_id = company.id
    code = payload.codigo.strip()
    exists = db.execute(
        select(Account).where(
            Account.tenant_id == tenant_id, Account.empresa_id == emp_id, Account.codigo == code
        )
    ).scalar_one_or_none()
    if exists:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Ya existe una cuenta con el código {code}",
        )
    nature = payload.naturaleza or DEFAULT_NATURE[payload.tipo]
    acc = Account(
        tenant_id=tenant_id,
        empresa_id=emp_id,
        codigo=code,
        nombre=payload.nombre.strip(),
        tipo=payload.tipo,
        naturaleza=nature,
        es_banco_caja=payload.es_banco_caja,
        moneda=payload.moneda.upper(),
        activa=True,
    )
    db.add(acc)
    db.flush()
    audit.record_by(
        db,
        actor,
        "tesoreria.cuenta_creada",
        "cuenta_contable",
        entidad_id=acc.id,
        descripcion=f"Creó cuenta contable {acc.codigo} · {acc.nombre}",
    )
    db.commit()
    return {
        "id": acc.id,
        "codigo": acc.codigo,
        "nombre": acc.nombre,
        "tipo": acc.tipo,
        "naturaleza": acc.naturaleza,
        "es_banco_caja": acc.es_banco_caja,
        "moneda": acc.moneda,
        "activa": acc.activa,
        "debe_total": Decimal("0.00"),
        "haber_total": Decimal("0.00"),
        "saldo": Decimal("0.00"),
    }


def update_account(
    db: Session, tenant_id: UUID, account_id: UUID, payload: AccountUpdate, actor: Actor
) -> dict[str, Any]:
    acc = _get_account_or_404(db, tenant_id, account_id)
    if payload.nombre is not None:
        acc.nombre = payload.nombre.strip()
    if payload.tipo is not None:
        acc.tipo = payload.tipo
    if payload.naturaleza is not None:
        acc.naturaleza = payload.naturaleza
    if payload.es_banco_caja is not None:
        acc.es_banco_caja = payload.es_banco_caja
    if payload.moneda is not None:
        acc.moneda = payload.moneda.upper()
    if payload.activa is not None:
        acc.activa = payload.activa
    audit.record_by(
        db,
        actor,
        "tesoreria.cuenta_actualizada",
        "cuenta_contable",
        entidad_id=acc.id,
        descripcion=f"Actualizó cuenta contable {acc.codigo} · {acc.nombre}",
    )
    db.commit()
    for row in list_accounts_with_balances(db, tenant_id, empresa_id=acc.empresa_id):
        if row["id"] == acc.id:
            return row
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Cuenta no encontrada")


# --- Mapeo contable ----------------------------------------------------------
def _serialize_mapping(m: AccountingMapping) -> dict[str, Any]:
    return {
        "id": m.id,
        "proceso": m.proceso,
        "descripcion": m.descripcion,
        "cuenta_debe_id": m.cuenta_debe_id,
        "cuenta_debe_codigo": m.cuenta_debe.codigo,
        "cuenta_debe_nombre": m.cuenta_debe.nombre,
        "cuenta_haber_id": m.cuenta_haber_id,
        "cuenta_haber_codigo": m.cuenta_haber.codigo,
        "cuenta_haber_nombre": m.cuenta_haber.nombre,
        "cuenta_impuesto_id": m.cuenta_impuesto_id,
        "cuenta_impuesto_codigo": m.cuenta_impuesto.codigo if m.cuenta_impuesto else None,
        "cuenta_impuesto_nombre": m.cuenta_impuesto.nombre if m.cuenta_impuesto else None,
        "activo": m.activo,
    }


def list_mappings(
    db: Session, tenant_id: UUID, *, empresa_id: UUID | None = None
) -> list[dict[str, Any]]:
    emp_id = ensure_defaults_for_read(db, tenant_id, empresa_id).id
    rows = db.execute(
        select(AccountingMapping)
        .where(AccountingMapping.tenant_id == tenant_id, AccountingMapping.empresa_id == emp_id)
        .order_by(AccountingMapping.proceso)
    ).scalars()
    return [_serialize_mapping(m) for m in rows]


def upsert_mapping(
    db: Session,
    tenant_id: UUID,
    payload: AccountingMappingUpsert,
    actor: Actor,
    *,
    empresa_id: UUID | None = None,
) -> dict[str, Any]:
    company = ensure_defaults(db, tenant_id, empresa_id)
    emp_id = company.id
    _get_account_or_404(db, tenant_id, payload.cuenta_debe_id, empresa_id=emp_id)
    _get_account_or_404(db, tenant_id, payload.cuenta_haber_id, empresa_id=emp_id)
    if payload.cuenta_impuesto_id is not None:
        _get_account_or_404(db, tenant_id, payload.cuenta_impuesto_id, empresa_id=emp_id)

    row = db.execute(
        select(AccountingMapping).where(
            AccountingMapping.tenant_id == tenant_id,
            AccountingMapping.empresa_id == emp_id,
            AccountingMapping.proceso == payload.proceso,
        )
    ).scalar_one_or_none()
    if row is None:
        row = AccountingMapping(
            tenant_id=tenant_id,
            empresa_id=emp_id,
            proceso=payload.proceso,
            descripcion=payload.descripcion.strip(),
            cuenta_debe_id=payload.cuenta_debe_id,
            cuenta_haber_id=payload.cuenta_haber_id,
            cuenta_impuesto_id=payload.cuenta_impuesto_id,
            activo=payload.activo,
        )
        db.add(row)
    else:
        row.descripcion = payload.descripcion.strip() or row.descripcion
        row.cuenta_debe_id = payload.cuenta_debe_id
        row.cuenta_haber_id = payload.cuenta_haber_id
        row.cuenta_impuesto_id = payload.cuenta_impuesto_id
        row.activo = payload.activo
    db.flush()
    audit.record_by(
        db,
        actor,
        "tesoreria.mapeo_actualizado",
        "mapeo_contable",
        entidad_id=row.id,
        descripcion=f"Actualizó mapeo contable del proceso «{row.proceso}»",
    )
    db.commit()
    db.refresh(row)
    return _serialize_mapping(row)


# --- Configuración fiscal dinámica -------------------------------------------
def get_fiscal_config(
    db: Session, tenant_id: UUID, *, empresa_id: UUID | None = None
) -> FiscalConfig:
    company = ensure_defaults_for_read(db, tenant_id, empresa_id)
    cfg = db.execute(
        select(FiscalConfig).where(
            FiscalConfig.tenant_id == tenant_id, FiscalConfig.empresa_id == company.id
        )
    ).scalar_one()
    return cfg


def update_fiscal_config(
    db: Session,
    tenant_id: UUID,
    payload: FiscalConfigUpdate,
    actor: Actor,
    *,
    empresa_id: UUID | None = None,
) -> FiscalConfig:
    cfg = get_fiscal_config(db, tenant_id, empresa_id=empresa_id)
    cfg.razon_social = payload.razon_social.strip()
    cfg.rif = payload.rif.strip().upper()
    cfg.direccion_fiscal = payload.direccion_fiscal.strip()
    cfg.telefono = payload.telefono.strip()
    cfg.prefijo_factura = payload.prefijo_factura.strip().upper()
    cfg.serie_control = payload.serie_control.strip()
    cfg.alicuota_iva = _q2(payload.alicuota_iva)
    cfg.moneda_defecto = payload.moneda_defecto.strip().upper()
    cfg.pie_legal = payload.pie_legal.strip()
    cfg.campos_dinamicos = [f.model_dump() for f in payload.campos_dinamicos]
    audit.record_by(
        db,
        actor,
        "tesoreria.config_fiscal_actualizada",
        "config_fiscal",
        entidad_id=cfg.id,
        descripcion=f"Actualizó configuración de facturación fiscal ({cfg.rif})",
    )
    db.commit()
    db.refresh(cfg)
    return cfg


# --- Almacenes ---------------------------------------------------------------
def _serialize_warehouse(
    wh: Warehouse, *, empresa_nombre: str, productos_count: int
) -> dict[str, Any]:
    return {
        "id": wh.id,
        "empresa_id": wh.empresa_id,
        "empresa_nombre": empresa_nombre,
        "codigo": wh.codigo,
        "nombre": wh.nombre,
        "ubicacion": wh.ubicacion,
        "descripcion": wh.descripcion,
        "activo": wh.activo,
        "productos_count": productos_count,
        "created_at": wh.created_at,
        "updated_at": wh.updated_at,
    }


def _resolve_warehouse(
    db: Session, tenant_id: UUID, empresa_id: UUID, almacen_id: UUID | None
) -> Warehouse | None:
    if almacen_id is None:
        return None
    wh = db.execute(
        select(Warehouse).where(
            Warehouse.tenant_id == tenant_id,
            Warehouse.empresa_id == empresa_id,
            Warehouse.id == almacen_id,
        )
    ).scalar_one_or_none()
    if wh is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Almacén no encontrado para esta empresa",
        )
    return wh


def list_warehouses(
    db: Session,
    tenant_id: UUID,
    *,
    empresa_id: UUID | None = None,
    all_companies: bool = False,
) -> list[dict[str, Any]]:
    comp = ensure_defaults_for_read(db, tenant_id, None if all_companies else empresa_id)
    companies = {
        c.id: c.nombre
        for c in db.execute(
            select(TreasuryCompany).where(TreasuryCompany.tenant_id == tenant_id)
        ).scalars()
    }
    stmt = select(Warehouse).where(Warehouse.tenant_id == tenant_id)
    if not all_companies:
        stmt = stmt.where(Warehouse.empresa_id == comp.id)
    warehouses = db.execute(stmt.order_by(Warehouse.codigo.asc())).scalars().all()
    counts = dict(
        db.execute(
            select(Product.almacen_id, func.count(Product.id))
            .where(Product.tenant_id == tenant_id, Product.almacen_id.is_not(None))
            .group_by(Product.almacen_id)
        ).all()
    )
    return [
        _serialize_warehouse(
            wh,
            empresa_nombre=companies.get(wh.empresa_id, ""),
            productos_count=int(counts.get(wh.id, 0)),
        )
        for wh in warehouses
    ]


def create_warehouse(
    db: Session,
    tenant_id: UUID,
    payload: WarehouseCreate,
    actor: Actor,
    *,
    empresa_id: UUID | None = None,
) -> dict[str, Any]:
    company = ensure_defaults(db, tenant_id, empresa_id)
    codigo = payload.codigo.strip().upper()
    exists = db.execute(
        select(Warehouse).where(
            Warehouse.tenant_id == tenant_id,
            Warehouse.empresa_id == company.id,
            Warehouse.codigo == codigo,
        )
    ).scalar_one_or_none()
    if exists is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Ya existe un almacén con el código {codigo} en esta empresa",
        )
    wh = Warehouse(
        tenant_id=tenant_id,
        empresa_id=company.id,
        codigo=codigo,
        nombre=payload.nombre.strip(),
        ubicacion=payload.ubicacion.strip(),
        descripcion=(payload.descripcion or "").strip() or None,
        activo=payload.activo,
    )
    db.add(wh)
    db.flush()
    audit.record_by(
        db,
        actor,
        "inventario.almacen_creado",
        "almacen",
        entidad_id=wh.id,
        descripcion=f"Creó almacén {wh.codigo} · {wh.nombre} ({company.nombre})",
    )
    db.commit()
    db.refresh(wh)
    return _serialize_warehouse(wh, empresa_nombre=company.nombre, productos_count=0)


def update_warehouse(
    db: Session,
    tenant_id: UUID,
    warehouse_id: UUID,
    payload: WarehouseUpdate,
    actor: Actor,
) -> dict[str, Any]:
    wh = db.execute(
        select(Warehouse).where(Warehouse.tenant_id == tenant_id, Warehouse.id == warehouse_id)
    ).scalar_one_or_none()
    if wh is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Almacén no encontrado")
    if payload.nombre is not None:
        wh.nombre = payload.nombre.strip()
    if payload.ubicacion is not None:
        wh.ubicacion = payload.ubicacion.strip()
    if payload.descripcion is not None:
        wh.descripcion = payload.descripcion.strip() or None
    if payload.activo is not None:
        wh.activo = payload.activo
    audit.record_by(
        db,
        actor,
        "inventario.almacen_actualizado",
        "almacen",
        entidad_id=wh.id,
        descripcion=f"Actualizó almacén {wh.codigo} · {wh.nombre}",
    )
    db.commit()
    db.refresh(wh)
    company = db.get(TreasuryCompany, wh.empresa_id)
    count = int(
        db.execute(
            select(func.count(Product.id)).where(
                Product.tenant_id == tenant_id, Product.almacen_id == wh.id
            )
        ).scalar_one()
    )
    return _serialize_warehouse(
        wh, empresa_nombre=company.nombre if company else "", productos_count=count
    )


# --- Sucursales y tiendas ----------------------------------------------------
def _serialize_branch(
    branch: Branch, *, empresa_nombre: str, usuarios_count: int
) -> dict[str, Any]:
    return {
        "id": branch.id,
        "empresa_id": branch.empresa_id,
        "empresa_nombre": empresa_nombre,
        "almacen_id": branch.almacen_id,
        "almacen_nombre": branch.almacen.nombre if branch.almacen else None,
        "almacen_ubicacion": branch.almacen.ubicacion if branch.almacen else None,
        "codigo": branch.codigo,
        "nombre": branch.nombre,
        "tipo": branch.tipo,
        "ubicacion": branch.ubicacion,
        "telefono": branch.telefono,
        "responsable": branch.responsable,
        "activa": branch.activa,
        "usuarios_count": usuarios_count,
        "created_at": branch.created_at,
        "updated_at": branch.updated_at,
    }


def list_branches(
    db: Session,
    tenant_id: UUID,
    *,
    empresa_id: UUID | None = None,
    all_companies: bool = False,
) -> list[dict[str, Any]]:
    from app.modules.users.models import User

    comp = ensure_defaults_for_read(db, tenant_id, None if all_companies else empresa_id)
    companies = {
        c.id: c.nombre
        for c in db.execute(
            select(TreasuryCompany).where(TreasuryCompany.tenant_id == tenant_id)
        ).scalars()
    }
    stmt = select(Branch).where(Branch.tenant_id == tenant_id)
    if not all_companies:
        stmt = stmt.where(Branch.empresa_id == comp.id)
    branches = db.execute(stmt.order_by(Branch.codigo.asc())).unique().scalars().all()
    counts = dict(
        db.execute(
            select(User.sucursal_id, func.count(User.id))
            .where(User.tenant_id == tenant_id, User.sucursal_id.is_not(None))
            .group_by(User.sucursal_id)
        ).all()
    )
    return [
        _serialize_branch(
            b,
            empresa_nombre=companies.get(b.empresa_id, ""),
            usuarios_count=int(counts.get(b.id, 0)),
        )
        for b in branches
    ]


def create_branch(
    db: Session,
    tenant_id: UUID,
    payload: BranchCreate,
    actor: Actor,
    *,
    empresa_id: UUID | None = None,
) -> dict[str, Any]:
    company = ensure_defaults(db, tenant_id, empresa_id)
    codigo = payload.codigo.strip().upper()
    exists = db.execute(
        select(Branch).where(
            Branch.tenant_id == tenant_id,
            Branch.empresa_id == company.id,
            Branch.codigo == codigo,
        )
    ).unique().scalar_one_or_none()
    if exists is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Ya existe una sucursal o tienda con el código {codigo} en esta empresa",
        )
    warehouse = _resolve_warehouse(db, tenant_id, company.id, payload.almacen_id)
    branch = Branch(
        tenant_id=tenant_id,
        empresa_id=company.id,
        almacen_id=warehouse.id if warehouse else None,
        codigo=codigo,
        nombre=payload.nombre.strip(),
        tipo=payload.tipo,
        ubicacion=payload.ubicacion.strip(),
        telefono=payload.telefono.strip(),
        responsable=payload.responsable.strip(),
        activa=payload.activa,
    )
    db.add(branch)
    db.flush()
    audit.record_by(
        db,
        actor,
        "sucursales.creada",
        "sucursal",
        entidad_id=branch.id,
        descripcion=f"Creó {branch.tipo} {branch.codigo} · {branch.nombre} ({company.nombre})",
    )
    db.commit()
    db.refresh(branch)
    return _serialize_branch(branch, empresa_nombre=company.nombre, usuarios_count=0)


def update_branch(
    db: Session,
    tenant_id: UUID,
    branch_id: UUID,
    payload: BranchUpdate,
    actor: Actor,
) -> dict[str, Any]:
    from app.modules.users.models import User

    branch = db.execute(
        select(Branch).where(Branch.tenant_id == tenant_id, Branch.id == branch_id)
    ).unique().scalar_one_or_none()
    if branch is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Sucursal o tienda no encontrada"
        )
    if payload.nombre is not None:
        branch.nombre = payload.nombre.strip()
    if payload.tipo is not None:
        branch.tipo = payload.tipo
    if payload.ubicacion is not None:
        branch.ubicacion = payload.ubicacion.strip()
    if payload.telefono is not None:
        branch.telefono = payload.telefono.strip()
    if payload.responsable is not None:
        branch.responsable = payload.responsable.strip()
    if "almacen_id" in payload.model_fields_set:
        warehouse = _resolve_warehouse(db, tenant_id, branch.empresa_id, payload.almacen_id)
        branch.almacen_id = warehouse.id if warehouse else None
    if payload.activa is not None:
        branch.activa = payload.activa
    audit.record_by(
        db,
        actor,
        "sucursales.actualizada",
        "sucursal",
        entidad_id=branch.id,
        descripcion=f"Actualizó {branch.tipo} {branch.codigo} · {branch.nombre}",
    )
    db.commit()
    db.refresh(branch)
    company = db.get(TreasuryCompany, branch.empresa_id)
    count = int(
        db.execute(
            select(func.count(User.id)).where(
                User.tenant_id == tenant_id, User.sucursal_id == branch.id
            )
        ).scalar_one()
    )
    return _serialize_branch(
        branch, empresa_nombre=company.nombre if company else "", usuarios_count=count
    )


# --- Inventario --------------------------------------------------------------
def _resolve_tax_fields(
    *,
    condicion_fiscal: str | None,
    aplica_iva: bool | None,
    porcentaje_retencion: Decimal | None,
    current_condicion: str = "gravable",
    current_retencion: Decimal = Decimal("0.00"),
) -> tuple[str, bool, Decimal]:
    if condicion_fiscal is not None:
        cond = condicion_fiscal
    elif aplica_iva is not None:
        cond = "gravable" if aplica_iva else "exento"
    else:
        cond = current_condicion
    if cond == "exento":
        return "exento", False, Decimal("0.00")
    ret = _q2(porcentaje_retencion if porcentaje_retencion is not None else current_retencion)
    return "gravable", True, ret


def list_products(
    db: Session,
    tenant_id: UUID,
    *,
    empresa_id: UUID | None = None,
    q: str | None = None,
    almacen_id: UUID | None = None,
    sin_almacen: bool = False,
    categoria: str | None = None,
    limit: int = 200,
    offset: int = 0,
) -> Sequence[Product]:
    company = ensure_defaults_for_read(db, tenant_id, empresa_id)
    stmt = select(Product).where(Product.tenant_id == tenant_id, Product.empresa_id == company.id)
    if sin_almacen:
        stmt = stmt.where(Product.almacen_id.is_(None))
    elif almacen_id is not None:
        stmt = stmt.where(Product.almacen_id == almacen_id)
    if categoria and categoria.strip():
        stmt = stmt.where(func.lower(Product.categoria) == categoria.strip().lower())
    if q and q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Product.sku.ilike(like),
                Product.nombre.ilike(like),
                Product.categoria.ilike(like),
            )
        )
    return (
        db.execute(stmt.order_by(Product.sku).offset(offset).limit(limit)).unique().scalars().all()
    )


def create_product(
    db: Session,
    tenant_id: UUID,
    payload: ProductCreate,
    actor: Actor,
    *,
    empresa_id: UUID | None = None,
) -> Product:
    company = ensure_defaults(db, tenant_id, empresa_id)
    emp_id = company.id
    sku = payload.sku.strip().upper()
    exists = db.execute(
        select(Product).where(
            Product.tenant_id == tenant_id, Product.empresa_id == emp_id, Product.sku == sku
        )
    ).scalar_one_or_none()
    if exists:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Ya existe un producto con el SKU {sku}",
        )
    warehouse = _resolve_warehouse(db, tenant_id, emp_id, payload.almacen_id)
    condicion, aplica_iva, retencion = _resolve_tax_fields(
        condicion_fiscal=payload.condicion_fiscal,
        aplica_iva=payload.aplica_iva,
        porcentaje_retencion=payload.porcentaje_retencion,
    )
    prod = Product(
        tenant_id=tenant_id,
        empresa_id=emp_id,
        almacen_id=warehouse.id if warehouse else None,
        sku=sku,
        nombre=payload.nombre.strip(),
        descripcion=(payload.descripcion or "").strip() or None,
        categoria=payload.categoria.strip() or "General",
        unidad=payload.unidad.strip() or "unidad",
        stock_actual=_q3(payload.stock_actual),
        stock_minimo=_q3(payload.stock_minimo),
        costo_unitario=_q2(payload.costo_unitario),
        precio_venta=_q2(payload.precio_venta),
        condicion_fiscal=condicion,
        porcentaje_retencion=retencion,
        aplica_iva=aplica_iva,
        activo=True,
    )
    db.add(prod)
    db.flush()
    if prod.stock_actual > 0:
        val = _q2(prod.stock_actual * prod.costo_unitario)
        db.add(
            InventoryMovement(
                tenant_id=tenant_id,
                empresa_id=emp_id,
                producto_id=prod.id,
                tipo="ajuste_entrada",
                cantidad=prod.stock_actual,
                costo_unitario=prod.costo_unitario,
                valor_total=val,
                stock_resultante=prod.stock_actual,
                referencia_tipo="producto",
                referencia_id=prod.id,
                referencia_codigo=prod.sku,
                notas="Stock inicial al crear producto",
                creado_por=actor.id,
            )
        )
    audit.record_by(
        db,
        actor,
        "inventario.producto_creado",
        "producto",
        entidad_id=prod.id,
        descripcion=f"Creó producto {prod.sku} · {prod.nombre}",
    )
    db.commit()
    db.refresh(prod)
    return prod


def update_product(
    db: Session, tenant_id: UUID, product_id: UUID, payload: ProductUpdate, actor: Actor
) -> Product:
    prod = _get_product_or_404(db, tenant_id, product_id)
    if payload.nombre is not None:
        prod.nombre = payload.nombre.strip()
    if payload.descripcion is not None:
        prod.descripcion = payload.descripcion.strip() or None
    if payload.categoria is not None:
        prod.categoria = payload.categoria.strip() or "General"
    if payload.unidad is not None:
        prod.unidad = payload.unidad.strip() or "unidad"
    if "almacen_id" in payload.model_fields_set:
        warehouse = _resolve_warehouse(db, tenant_id, prod.empresa_id, payload.almacen_id)
        prod.almacen_id = warehouse.id if warehouse else None
    if payload.stock_minimo is not None:
        prod.stock_minimo = _q3(payload.stock_minimo)
    if payload.costo_unitario is not None:
        prod.costo_unitario = _q2(payload.costo_unitario)
    if payload.precio_venta is not None:
        prod.precio_venta = _q2(payload.precio_venta)
    if (
        payload.condicion_fiscal is not None
        or payload.aplica_iva is not None
        or payload.porcentaje_retencion is not None
    ):
        condicion, aplica_iva, retencion = _resolve_tax_fields(
            condicion_fiscal=payload.condicion_fiscal,
            aplica_iva=payload.aplica_iva,
            porcentaje_retencion=payload.porcentaje_retencion,
            current_condicion=prod.condicion_fiscal,
            current_retencion=prod.porcentaje_retencion,
        )
        prod.condicion_fiscal = condicion
        prod.aplica_iva = aplica_iva
        prod.porcentaje_retencion = retencion
    if payload.activo is not None:
        prod.activo = payload.activo
    audit.record_by(
        db,
        actor,
        "inventario.producto_actualizado",
        "producto",
        entidad_id=prod.id,
        descripcion=f"Actualizó producto {prod.sku} · {prod.nombre}",
    )
    db.commit()
    db.refresh(prod)
    return prod


def adjust_stock(
    db: Session, tenant_id: UUID, product_id: UUID, payload: StockAdjustCreate, actor: Actor
) -> Product:
    prod = _get_product_or_404(db, tenant_id, product_id)
    emp_id = prod.empresa_id
    ensure_defaults(db, tenant_id, emp_id)
    qty = _q3(payload.cantidad)
    unit_cost = (
        _q2(payload.costo_unitario) if payload.costo_unitario is not None else prod.costo_unitario
    )

    if payload.tipo == "ajuste_salida":
        if prod.stock_actual < qty:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Stock insuficiente para {prod.nombre}: "
                    f"disponible {prod.stock_actual}, solicitado {qty}"
                ),
            )
        prod.stock_actual = _q3(prod.stock_actual - qty)
    else:
        if payload.costo_unitario is not None and (prod.stock_actual + qty) > 0:
            total_val = prod.stock_actual * prod.costo_unitario + qty * unit_cost
            prod.costo_unitario = _q2(total_val / (prod.stock_actual + qty))
        prod.stock_actual = _q3(prod.stock_actual + qty)

    valor = _q2(qty * unit_cost)
    mov = InventoryMovement(
        tenant_id=tenant_id,
        empresa_id=emp_id,
        producto_id=prod.id,
        tipo=payload.tipo,
        cantidad=qty,
        costo_unitario=unit_cost,
        valor_total=valor,
        stock_resultante=prod.stock_actual,
        referencia_tipo="ajuste",
        referencia_id=prod.id,
        referencia_codigo=prod.sku,
        notas=(payload.notas or "").strip() or None,
        creado_por=actor.id,
    )
    db.add(mov)
    db.flush()

    if valor > 0:
        mapping = _get_mapping(db, tenant_id, emp_id, "ajuste_inventario")
        if payload.tipo == "ajuste_entrada":
            lines = [
                (mapping.cuenta_debe_id, f"Ajuste entrada {prod.sku}", valor, Decimal("0.00")),
                (
                    mapping.cuenta_haber_id,
                    f"Contrapartida ajuste {prod.sku}",
                    Decimal("0.00"),
                    valor,
                ),
            ]
        else:
            lines = [
                (
                    mapping.cuenta_haber_id,
                    f"Merma/ajuste salida {prod.sku}",
                    valor,
                    Decimal("0.00"),
                ),
                (mapping.cuenta_debe_id, f"Salida inventario {prod.sku}", Decimal("0.00"), valor),
            ]
        _post_journal(
            db,
            tenant_id=tenant_id,
            empresa_id=emp_id,
            fecha=date.today(),
            proceso="ajuste_inventario",
            descripcion=f"Ajuste de inventario {prod.sku} ({payload.tipo})",
            referencia_tipo="inventario",
            referencia_id=mov.id,
            referencia_codigo=prod.sku,
            lines=lines,
            actor=actor,
        )

    audit.record_by(
        db,
        actor,
        "inventario.ajuste",
        "producto",
        entidad_id=prod.id,
        descripcion=f"Ajustó inventario de {prod.sku} ({payload.tipo}: {qty})",
    )
    db.commit()
    db.refresh(prod)
    return prod


def list_inventory_movements(
    db: Session, tenant_id: UUID, *, empresa_id: UUID | None = None, limit: int = 100
) -> list[dict[str, Any]]:
    company = ensure_defaults_for_read(db, tenant_id, empresa_id)
    rows = db.execute(
        select(InventoryMovement)
        .where(
            InventoryMovement.tenant_id == tenant_id,
            InventoryMovement.empresa_id == company.id,
        )
        .order_by(InventoryMovement.created_at.desc())
        .limit(limit)
    ).scalars()
    return [
        {
            "id": m.id,
            "producto_id": m.producto_id,
            "producto_sku": m.producto.sku if m.producto else "",
            "producto_nombre": m.producto.nombre if m.producto else "",
            "tipo": m.tipo,
            "cantidad": m.cantidad,
            "costo_unitario": m.costo_unitario,
            "valor_total": m.valor_total,
            "stock_resultante": m.stock_resultante,
            "referencia_tipo": m.referencia_tipo,
            "referencia_codigo": m.referencia_codigo,
            "notas": m.notas,
            "created_at": m.created_at,
        }
        for m in rows
    ]


# --- Órdenes (Compra / Venta) y Facturación Fiscal ---------------------------
def _next_order_code(db: Session, tenant_id: UUID, empresa_id: UUID, modo: str) -> str:
    prefix = "OC" if modo == "compra" else "OV"
    _lock_sequence(db, empresa_id, f"order:{prefix}")
    count = db.execute(
        select(func.count(TreasuryOrder.id)).where(
            TreasuryOrder.tenant_id == tenant_id,
            TreasuryOrder.empresa_id == empresa_id,
            TreasuryOrder.modo == modo,
        )
    ).scalar_one()
    seq = int(count) + 1
    while True:
        code = f"{prefix}-{seq:04d}"
        exists = db.execute(
            select(TreasuryOrder.id).where(
                TreasuryOrder.tenant_id == tenant_id,
                TreasuryOrder.empresa_id == empresa_id,
                TreasuryOrder.codigo == code,
            )
        ).scalar_one_or_none()
        if exists is None:
            return code
        seq += 1


def list_orders(
    db: Session,
    tenant_id: UUID,
    *,
    empresa_id: UUID | None = None,
    modo: str | None = None,
    limit: int = 200,
    offset: int = 0,
) -> Sequence[TreasuryOrder]:
    company = ensure_defaults_for_read(db, tenant_id, empresa_id)
    stmt = select(TreasuryOrder).where(
        TreasuryOrder.tenant_id == tenant_id, TreasuryOrder.empresa_id == company.id
    )
    if modo:
        stmt = stmt.where(TreasuryOrder.modo == modo)
    return (
        db.execute(stmt.order_by(TreasuryOrder.created_at.desc()).offset(offset).limit(limit))
        .scalars()
        .all()
    )


def _normalize_payment_terms(
    *,
    modo: str,
    condicion_pago: str,
    cantidad_cuotas: int,
    porcentaje_pago_inicial: Decimal,
    total: Decimal,
) -> tuple[str, int, Decimal, Decimal]:
    """Valida y calcula la condición de pago (contado vs crédito/Cashea con inicial y cuotas)."""
    if modo != "venta" or condicion_pago not in ("credito", "cashea"):
        return "contado", 0, Decimal("0.00"), Decimal("0.00")
    if cantidad_cuotas < 1 or cantidad_cuotas > 60:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="En una venta a crédito o Cashea debe definir entre 1 y 60 cuotas",
        )
    pct = _q2(porcentaje_pago_inicial)
    if pct < Decimal("0.00") or pct >= Decimal("100.00"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El porcentaje de pago inicial debe estar entre 0% y menos de 100%",
        )
    monto_inicial = _q2(total * pct / Decimal("100"))
    return condicion_pago, int(cantidad_cuotas), pct, monto_inicial


def create_order(
    db: Session,
    tenant_id: UUID,
    payload: OrderCreate,
    actor: Actor,
    *,
    empresa_id: UUID | None = None,
) -> TreasuryOrder:
    company = ensure_defaults(db, tenant_id, empresa_id)
    emp_id = company.id
    cfg = db.execute(
        select(FiscalConfig).where(
            FiscalConfig.tenant_id == tenant_id, FiscalConfig.empresa_id == emp_id
        )
    ).scalar_one()
    iva_rate = cfg.alicuota_iva / Decimal("100")

    items_data: list[dict[str, Any]] = []
    subtotal_gravado = Decimal("0.00")
    subtotal_exento = Decimal("0.00")
    monto_iva = Decimal("0.00")

    for row in payload.items:
        prod = _get_product_or_404(db, tenant_id, row.producto_id, empresa_id=emp_id)
        qty = _q3(row.cantidad)
        if payload.modo == "venta" and prod.stock_actual < qty:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Stock insuficiente para «{prod.nombre}» ({prod.sku}): "
                    f"disponible {prod.stock_actual}, solicitado {qty}"
                ),
            )
        default_price = prod.costo_unitario if payload.modo == "compra" else prod.precio_venta
        unit_price = _q2(row.precio_unitario) if row.precio_unitario is not None else default_price
        applies_iva = prod.aplica_iva if row.aplica_iva is None else row.aplica_iva
        line_sub = _q2(qty * unit_price)
        line_iva = _q2(line_sub * iva_rate) if applies_iva else Decimal("0.00")
        line_total = _q2(line_sub + line_iva)
        if applies_iva:
            subtotal_gravado += line_sub
        else:
            subtotal_exento += line_sub
        monto_iva += line_iva
        items_data.append(
            {
                "producto_id": str(prod.id),
                "sku": prod.sku,
                "nombre": prod.nombre,
                "unidad": prod.unidad,
                "cantidad": str(qty),
                "precio_unitario": str(unit_price),
                "costo_unitario": str(prod.costo_unitario),
                "aplica_iva": applies_iva,
                "subtotal": str(line_sub),
                "iva": str(line_iva),
                "total": str(line_total),
            }
        )

    total = _q2(subtotal_gravado + subtotal_exento + monto_iva)
    condicion_pago, cantidad_cuotas, pct_inicial, monto_inicial = _normalize_payment_terms(
        modo=payload.modo,
        condicion_pago=payload.condicion_pago,
        cantidad_cuotas=payload.cantidad_cuotas,
        porcentaje_pago_inicial=payload.porcentaje_pago_inicial,
        total=total,
    )
    emision = payload.fecha_emision or date.today()
    default_due_days = 30 * cantidad_cuotas if condicion_pago == "credito" else 30
    vencimiento = payload.fecha_vencimiento or (emision + timedelta(days=default_due_days))
    order = TreasuryOrder(
        tenant_id=tenant_id,
        empresa_id=emp_id,
        modo=payload.modo,
        codigo=_next_order_code(db, tenant_id, emp_id, payload.modo),
        caso_id=payload.caso_id,
        contraparte_nombre=payload.contraparte_nombre.strip(),
        contraparte_rif=payload.contraparte_rif.strip().upper(),
        fecha_emision=emision,
        fecha_vencimiento=vencimiento,
        estado="pendiente",
        moneda=(payload.moneda or cfg.moneda_defecto).upper(),
        subtotal=_q2(subtotal_gravado),
        monto_exento=_q2(subtotal_exento),
        monto_iva=_q2(monto_iva),
        total=total,
        condicion_pago=condicion_pago,
        cantidad_cuotas=cantidad_cuotas,
        porcentaje_pago_inicial=pct_inicial,
        monto_pago_inicial=monto_inicial,
        items=items_data,
        notas=(payload.notas or "").strip() or None,
        creado_por=actor.id,
    )
    db.add(order)
    db.flush()

    audit.record_by(
        db,
        actor,
        f"tesoreria.orden_{payload.modo}_creada",
        "orden_tesoreria",
        entidad_id=order.id,
        caso_id=order.caso_id,
        descripcion=f"Creó orden {order.codigo} ({payload.modo}) · {order.contraparte_nombre}",
        detalles={
            "total": str(order.total),
            "items": len(items_data),
            "condicion_pago": order.condicion_pago,
            "cantidad_cuotas": order.cantidad_cuotas,
            "porcentaje_pago_inicial": str(order.porcentaje_pago_inicial),
        },
    )

    created_invoice: FiscalInvoice | None = None
    created_delivery_note: DeliveryNote | None = None
    should_invoice = True if payload.modo == "venta" else payload.facturar_inmediato
    if should_invoice:
        created_invoice = _invoice_order_in_tx(
            db,
            tenant_id=tenant_id,
            order=order,
            req=OrderInvoiceRequest(
                fecha_emision=emision,
                fecha_vencimiento=vencimiento,
                numero_factura_proveedor=payload.numero_factura_proveedor,
                numero_control_proveedor=payload.numero_control_proveedor,
                receptor_direccion=payload.direccion_entrega,
                campos_dinamicos=payload.campos_dinamicos,
            ),
            actor=actor,
        )
        if payload.modo == "venta":
            created_delivery_note = db.execute(
                select(DeliveryNote)
                .where(
                    DeliveryNote.tenant_id == tenant_id,
                    DeliveryNote.orden_id == order.id,
                )
                .order_by(DeliveryNote.created_at.desc())
            ).scalars().first()

    db.commit()
    db.expire(order)
    db.refresh(order)
    _dispatch_order_email(db, tenant_id, company, order)
    if created_invoice is not None:
        db.refresh(created_invoice)
        _dispatch_invoice_email(db, tenant_id, company, created_invoice)
    if created_delivery_note is not None:
        db.refresh(created_delivery_note)
        _dispatch_delivery_note_email(db, tenant_id, company, created_delivery_note, cfg)
    return order


def _invoice_order_in_tx(
    db: Session,
    *,
    tenant_id: UUID,
    order: TreasuryOrder,
    req: OrderInvoiceRequest,
    actor: Actor,
) -> FiscalInvoice:
    emp_id = order.empresa_id
    if order.estado == "facturada":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"La orden {order.codigo} ya fue facturada",
        )
    if order.estado == "anulada":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"La orden {order.codigo} está anulada",
        )

    cfg = db.execute(
        select(FiscalConfig).where(
            FiscalConfig.tenant_id == tenant_id, FiscalConfig.empresa_id == emp_id
        )
    ).scalar_one()
    emision = req.fecha_emision or date.today()
    vencimiento = req.fecha_vencimiento or order.fecha_vencimiento or (emision + timedelta(days=30))

    dyn_values: dict[str, Any] = {}
    for field_def in cfg.campos_dinamicos:
        key = str(field_def.get("key", ""))
        if not key:
            continue
        raw_val = req.campos_dinamicos.get(key)
        val = raw_val if raw_val not in (None, "") else field_def.get("default_value", "")
        if field_def.get("required") and not str(val).strip():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"El campo fiscal «{field_def.get('label', key)}» es obligatorio",
            )
        if str(val).strip():
            dyn_values[key] = val
    for k, v in req.campos_dinamicos.items():
        if k not in dyn_values and str(v).strip():
            dyn_values[k] = v

    loaded_products: list[tuple[Product, dict[str, Any], Decimal, Decimal]] = []
    for item in order.items:
        prod = _get_product_or_404(db, tenant_id, UUID(str(item["producto_id"])), empresa_id=emp_id)
        qty = _q3(Decimal(str(item["cantidad"])))
        price = _q2(Decimal(str(item["precio_unitario"])))
        if order.modo == "venta" and prod.stock_actual < qty:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Stock insuficiente para «{prod.nombre}» ({prod.sku}): "
                    f"disponible {prod.stock_actual}, solicitado {qty}"
                ),
            )
        loaded_products.append((prod, item, qty, price))

    if order.modo == "venta":
        num_fac = f"{cfg.prefijo_factura}-{cfg.siguiente_numero:06d}"
        num_ctrl = f"{cfg.serie_control}-{cfg.siguiente_control:06d}"
        cfg.siguiente_numero += 1
        cfg.siguiente_control += 1
        emisor_nombre, emisor_rif, emisor_dir = cfg.razon_social, cfg.rif, cfg.direccion_fiscal
        receptor_nombre, receptor_rif, receptor_dir = (
            order.contraparte_nombre,
            order.contraparte_rif,
            req.receptor_direccion.strip(),
        )
    else:
        num_fac = (req.numero_factura_proveedor or "").strip() or f"FC-{order.codigo}"
        num_ctrl = (req.numero_control_proveedor or "").strip() or f"CTRL-{order.codigo}"
        emisor_nombre, emisor_rif, emisor_dir = (
            order.contraparte_nombre,
            order.contraparte_rif,
            req.receptor_direccion.strip(),
        )
        receptor_nombre, receptor_rif, receptor_dir = (
            cfg.razon_social,
            cfg.rif,
            cfg.direccion_fiscal,
        )

    invoice = FiscalInvoice(
        tenant_id=tenant_id,
        empresa_id=emp_id,
        modo=order.modo,
        orden_id=order.id,
        caso_id=order.caso_id,
        numero_factura=num_fac,
        numero_control=num_ctrl,
        fecha_emision=emision,
        fecha_vencimiento=vencimiento,
        emisor_nombre=emisor_nombre,
        emisor_rif=emisor_rif,
        emisor_direccion=emisor_dir,
        receptor_nombre=receptor_nombre,
        receptor_rif=receptor_rif,
        receptor_direccion=receptor_dir,
        moneda=order.moneda,
        alicuota_iva=cfg.alicuota_iva,
        subtotal_gravado=order.subtotal,
        subtotal_exento=order.monto_exento,
        monto_iva=order.monto_iva,
        total=order.total,
        saldo_pendiente=order.total,
        estado_pago="pendiente",
        condicion_pago=order.condicion_pago,
        cantidad_cuotas=order.cantidad_cuotas,
        porcentaje_pago_inicial=order.porcentaje_pago_inicial,
        monto_pago_inicial=order.monto_pago_inicial,
        items=order.items,
        campos_dinamicos=dyn_values,
        pie_legal=cfg.pie_legal,
        creado_por=actor.id,
    )
    db.add(invoice)
    db.flush()

    for prod, _item, qty, price in loaded_products:
        if order.modo == "compra":
            prev_val = prod.stock_actual * prod.costo_unitario
            new_qty = _q3(prod.stock_actual + qty)
            if new_qty > 0:
                prod.costo_unitario = _q2((prev_val + qty * price) / new_qty)
            prod.stock_actual = new_qty
            val = _q2(qty * price)
            db.add(
                InventoryMovement(
                    tenant_id=tenant_id,
                    empresa_id=emp_id,
                    producto_id=prod.id,
                    tipo="entrada_compra",
                    cantidad=qty,
                    costo_unitario=price,
                    valor_total=val,
                    stock_resultante=prod.stock_actual,
                    referencia_tipo="factura",
                    referencia_id=invoice.id,
                    referencia_codigo=invoice.numero_factura,
                    notas=f"Recepción compra {order.codigo} · {order.contraparte_nombre}",
                    creado_por=actor.id,
                )
            )
        # En ventas, el inventario y el costo de venta se rebajan al autorizar la nota de entrega.

    # Asientos contables automáticos según mapeo contable
    base_neta = _q2(invoice.subtotal_gravado + invoice.subtotal_exento)
    if order.modo == "compra":
        mapping = _get_mapping(db, tenant_id, emp_id, "compra")
        lines: list[tuple[UUID, str, Decimal, Decimal]] = []
        if invoice.monto_iva > 0 and mapping.cuenta_impuesto_id:
            lines.append(
                (
                    mapping.cuenta_debe_id,
                    f"Compra {invoice.numero_factura}",
                    base_neta,
                    Decimal("0.00"),
                )
            )
            lines.append(
                (
                    mapping.cuenta_impuesto_id,
                    f"IVA Crédito Fiscal {invoice.numero_factura}",
                    invoice.monto_iva,
                    Decimal("0.00"),
                )
            )
        else:
            lines.append(
                (
                    mapping.cuenta_debe_id,
                    f"Compra {invoice.numero_factura}",
                    invoice.total,
                    Decimal("0.00"),
                )
            )
        lines.append(
            (
                mapping.cuenta_haber_id,
                f"CxP {order.contraparte_nombre} · {invoice.numero_factura}",
                Decimal("0.00"),
                invoice.total,
            )
        )
        _post_journal(
            db,
            tenant_id=tenant_id,
            empresa_id=emp_id,
            fecha=emision,
            proceso="compra",
            descripcion=f"Factura de compra {invoice.numero_factura} · {order.contraparte_nombre}",
            referencia_tipo="factura",
            referencia_id=invoice.id,
            referencia_codigo=invoice.numero_factura,
            lines=lines,
            actor=actor,
        )
    else:
        mapping_sale = _get_mapping(db, tenant_id, emp_id, "venta")
        sale_lines: list[tuple[UUID, str, Decimal, Decimal]] = [
            (
                mapping_sale.cuenta_debe_id,
                f"CxC {order.contraparte_nombre} · {invoice.numero_factura}",
                invoice.total,
                Decimal("0.00"),
            )
        ]
        if invoice.monto_iva > 0 and mapping_sale.cuenta_impuesto_id:
            sale_lines.append(
                (
                    mapping_sale.cuenta_haber_id,
                    f"Venta {invoice.numero_factura}",
                    Decimal("0.00"),
                    base_neta,
                )
            )
            sale_lines.append(
                (
                    mapping_sale.cuenta_impuesto_id,
                    f"IVA Débito Fiscal {invoice.numero_factura}",
                    Decimal("0.00"),
                    invoice.monto_iva,
                )
            )
        else:
            sale_lines.append(
                (
                    mapping_sale.cuenta_haber_id,
                    f"Venta {invoice.numero_factura}",
                    Decimal("0.00"),
                    invoice.total,
                )
            )
        _post_journal(
            db,
            tenant_id=tenant_id,
            empresa_id=emp_id,
            fecha=emision,
            proceso="venta",
            descripcion=f"Factura fiscal {invoice.numero_factura} · {order.contraparte_nombre}",
            referencia_tipo="factura",
            referencia_id=invoice.id,
            referencia_codigo=invoice.numero_factura,
            lines=sale_lines,
            actor=actor,
        )

    order.estado = "facturada"
    archived_doc = _archive_invoice_to_case(
        db,
        tenant_id=tenant_id,
        invoice=invoice,
        cfg=cfg,
        actor=actor,
    )
    audit.record_by(
        db,
        actor,
        f"tesoreria.factura_{order.modo}_emitida",
        "factura",
        entidad_id=invoice.id,
        caso_id=invoice.caso_id,
        documento_id=archived_doc.id if archived_doc else None,
        descripcion=(
            f"Emitió factura fiscal {invoice.numero_factura} ({order.modo}) "
            f"por {invoice.total} {invoice.moneda}"
        ),
        detalles={
            "numero_control": invoice.numero_control,
            "orden": order.codigo,
            "total": str(invoice.total),
            "condicion_pago": invoice.condicion_pago,
            "archivada_en_categoria": (archived_doc.categoria_nombre if archived_doc else None),
        },
    )
    if order.modo == "venta":
        _create_auto_delivery_note_for_sale_in_tx(
            db,
            tenant_id=tenant_id,
            order=order,
            invoice=invoice,
            cfg=cfg,
            direccion_entrega=req.receptor_direccion.strip(),
            actor=actor,
        )
    return invoice


def _create_auto_delivery_note_for_sale_in_tx(
    db: Session,
    *,
    tenant_id: UUID,
    order: TreasuryOrder,
    invoice: FiscalInvoice,
    cfg: FiscalConfig,
    direccion_entrega: str,
    actor: Actor,
) -> DeliveryNote:
    """Genera automáticamente la nota de entrega pendiente para una orden de venta."""
    existing = db.execute(
        select(DeliveryNote).where(
            DeliveryNote.tenant_id == tenant_id,
            DeliveryNote.orden_id == order.id,
            DeliveryNote.estado.notin_(("anulada", "devuelta")),
        )
    ).scalars().first()
    if existing is not None:
        return existing

    emp_id = order.empresa_id
    numero = _next_delivery_note_number(db, tenant_id, emp_id)
    items_out = [
        {
            "producto_id": item.get("producto_id"),
            "sku": str(item.get("sku", "")),
            "nombre": str(item.get("nombre", "")),
            "unidad": str(item.get("unidad", "unidad")),
            "cantidad": str(item.get("cantidad", "0")),
            "observacion": "",
        }
        for item in (order.items or [])
    ]
    note = DeliveryNote(
        tenant_id=tenant_id,
        empresa_id=emp_id,
        modo="venta",
        numero_nota=numero,
        orden_id=order.id,
        factura_id=invoice.id,
        caso_id=order.caso_id,
        contraparte_nombre=order.contraparte_nombre,
        contraparte_rif=order.contraparte_rif,
        direccion_entrega=direccion_entrega,
        transportista="",
        recibido_por="",
        fecha_emision=invoice.fecha_emision,
        fecha_entrega=None,
        estado="pendiente",
        afecta_inventario=False,
        requiere_autorizacion=True,
        autorizada=False,
        autorizado_por=None,
        autorizado_por_nombre="",
        autorizado_at=None,
        items=items_out,
        observaciones=(
            f"Generada automáticamente desde orden {order.codigo} y factura "
            f"{invoice.numero_factura}. "
            "Pendiente de autorización para rebajar inventario."
        ),
        creado_por=actor.id,
    )
    db.add(note)
    db.flush()

    archived_doc = _archive_delivery_note_to_case(
        db, tenant_id=tenant_id, note=note, cfg=cfg, actor=actor
    )
    audit.record_by(
        db,
        actor,
        "tesoreria.nota_entrega_creada",
        "nota_entrega",
        entidad_id=note.id,
        caso_id=note.caso_id,
        documento_id=archived_doc.id if archived_doc else None,
        descripcion=(
            f"Generó automáticamente nota de entrega {note.numero_nota} para {order.codigo} "
            "(pendiente de autorización)"
        ),
        detalles={
            "auto_generada": True,
            "requiere_autorizacion": True,
            "afecta_inventario": False,
            "orden_codigo": order.codigo,
            "numero_factura": invoice.numero_factura,
            "items": len(items_out),
        },
    )
    return note


def _archive_invoice_to_case(
    db: Session,
    *,
    tenant_id: UUID,
    invoice: FiscalInvoice,
    cfg: FiscalConfig,
    actor: Actor,
) -> Document | None:
    """Guarda automáticamente el PDF de la factura fiscal en el expediente único del proveedor.

    Se archiva únicamente si el expediente (``invoice.caso_id``) existe y su definición
    tiene una categoría marcada con ``guardar_factura_proveedor=True``.
    """
    if invoice.caso_id is None:
        return None
    case = db.execute(
        select(Case).where(Case.tenant_id == tenant_id, Case.id == invoice.caso_id)
    ).scalar_one_or_none()
    if case is None:
        return None
    target_category = (
        db.execute(
            select(CaseCategory)
            .where(
                CaseCategory.tenant_id == tenant_id,
                CaseCategory.definicion_id == case.definicion_id,
                CaseCategory.guardar_factura_proveedor.is_(True),
            )
            .order_by(CaseCategory.orden.asc())
        )
        .scalars()
        .first()
    )
    if target_category is None:
        return None

    field_labels = {
        str(f.get("key", "")): str(f.get("label", f.get("key", "")))
        for f in (cfg.campos_dinamicos or [])
        if isinstance(f, dict)
    }
    pdf_bytes = render_fiscal_invoice_pdf(invoice, field_labels)
    sha256 = hashlib.sha256(pdf_bytes).hexdigest()
    safe_num = re.sub(r"[^A-Za-z0-9_-]+", "_", invoice.numero_factura).strip("_") or "factura"
    file_name = f"factura_{safe_num}.pdf"
    storage = get_storage()
    storage_key = build_key(tenant_id, case.id, target_category.id, ".pdf")
    try:
        storage.put(
            storage_key,
            io.BytesIO(pdf_bytes),
            size=len(pdf_bytes),
            mime_type="application/pdf",
            sha256=sha256,
            tenant_id=tenant_id,
        )
    except StorageError as exc:
        log.error("treasury.invoice_archive_storage_failed", error=str(exc))
        return None

    modo_lbl = "Compra" if invoice.modo == "compra" else "Venta"
    doc_datos: dict[str, Any] = {
        "numero_factura": invoice.numero_factura,
        "numero_control": invoice.numero_control,
        "modo": invoice.modo,
        "moneda": invoice.moneda,
        "total": str(invoice.total),
        "emisor": invoice.emisor_nombre,
        "receptor": invoice.receptor_nombre,
    }
    for k, v in (invoice.campos_dinamicos or {}).items():
        if v is not None and str(v).strip() != "":
            doc_datos[k] = v

    doc = Document(
        tenant_id=tenant_id,
        caso_id=case.id,
        categoria_id=target_category.id,
        nombre=f"Factura fiscal {invoice.numero_factura} ({modo_lbl})"[:256],
        file_name=file_name[:512],
        storage_key=storage_key,
        mime_type="application/pdf",
        size_bytes=len(pdf_bytes),
        datos=doc_datos,
        sha256=sha256,
        storage_driver=storage.driver,
        estado_revision="aprobado",
        fecha_vencimiento=invoice.fecha_vencimiento,
        vencimiento_origen="metadata" if invoice.fecha_vencimiento else None,
        created_by=actor.id,
    )
    db.add(doc)
    db.flush()
    invoice.documento_id = doc.id
    audit.record_by(
        db,
        actor,
        "documento.cargado",
        "documento",
        entidad_id=doc.id,
        caso_id=case.id,
        documento_id=doc.id,
        descripcion=(
            f"Archivó automáticamente «{doc.nombre}» en {target_category.nombre} "
            f"(expediente {case.codigo})"
        ),
        detalles={
            "archivo": file_name,
            "origen": "pagos_tesoreria",
            "numero_factura": invoice.numero_factura,
            "sha256": sha256,
        },
    )
    return doc


def invoice_order(
    db: Session, tenant_id: UUID, order_id: UUID, req: OrderInvoiceRequest, actor: Actor
) -> FiscalInvoice:
    order = db.execute(
        select(TreasuryOrder).where(
            TreasuryOrder.tenant_id == tenant_id, TreasuryOrder.id == order_id
        )
    ).scalar_one_or_none()
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Orden no encontrada")
    company = ensure_defaults(db, tenant_id, order.empresa_id)
    invoice = _invoice_order_in_tx(db, tenant_id=tenant_id, order=order, req=req, actor=actor)
    db.commit()
    db.refresh(invoice)
    _dispatch_invoice_email(db, tenant_id, company, invoice)
    return invoice


def list_invoices(
    db: Session,
    tenant_id: UUID,
    *,
    empresa_id: UUID | None = None,
    modo: str | None = None,
    estado_pago: str | None = None,
    limit: int = 200,
    offset: int = 0,
) -> Sequence[FiscalInvoice]:
    company = ensure_defaults_for_read(db, tenant_id, empresa_id)
    stmt = select(FiscalInvoice).where(
        FiscalInvoice.tenant_id == tenant_id, FiscalInvoice.empresa_id == company.id
    )
    if modo:
        stmt = stmt.where(FiscalInvoice.modo == modo)
    if estado_pago:
        stmt = stmt.where(FiscalInvoice.estado_pago == estado_pago)
    return (
        db.execute(stmt.order_by(FiscalInvoice.created_at.desc()).offset(offset).limit(limit))
        .scalars()
        .all()
    )


# --- Pagos a proveedores y cobros a clientes ---------------------------------
def register_payment(
    db: Session, tenant_id: UUID, payload: PaymentCreate, actor: Actor
) -> dict[str, Any]:
    invoice = db.execute(
        select(FiscalInvoice).where(
            FiscalInvoice.tenant_id == tenant_id, FiscalInvoice.id == payload.factura_id
        )
    ).scalar_one_or_none()
    if invoice is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Factura no encontrada")
    emp_id = invoice.empresa_id
    ensure_defaults(db, tenant_id, emp_id)
    if invoice.estado_pago == "anulada":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="La factura está anulada"
        )
    monto = _q2(payload.monto)
    if monto > invoice.saldo_pendiente:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"El monto ({monto}) supera el saldo pendiente ({invoice.saldo_pendiente})",
        )

    bank_acc = _get_account_or_404(db, tenant_id, payload.cuenta_banco_id, empresa_id=emp_id)
    fecha = payload.fecha_pago or date.today()
    tipo = "pago_proveedor" if invoice.modo == "compra" else "cobro_cliente"
    mapping = _get_mapping(db, tenant_id, emp_id, tipo)
    contraparte = invoice.emisor_nombre if invoice.modo == "compra" else invoice.receptor_nombre

    budget: SupplierBudget | None = None
    if payload.presupuesto_id is not None and tipo == "pago_proveedor":
        budget = db.execute(
            select(SupplierBudget).where(
                SupplierBudget.tenant_id == tenant_id,
                SupplierBudget.empresa_id == emp_id,
                SupplierBudget.id == payload.presupuesto_id,
            )
        ).scalar_one_or_none()
        if budget is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Presupuesto no encontrado"
            )
        if budget.estado != "activo":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="El presupuesto seleccionado está cerrado",
            )
        disponible = _q2(budget.monto_asignado - budget.monto_ejecutado)
        if monto > disponible:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Monto ({monto}) supera el saldo disponible del presupuesto "
                    f"«{budget.nombre}» ({disponible})"
                ),
            )

    if tipo == "pago_proveedor":
        entry_lines = [
            (
                mapping.cuenta_debe_id,
                f"Pago a {contraparte} · {invoice.numero_factura}",
                monto,
                Decimal("0.00"),
            ),
            (
                bank_acc.id,
                f"Egreso {bank_acc.nombre} · ref. {payload.referencia or invoice.numero_factura}",
                Decimal("0.00"),
                monto,
            ),
        ]
        desc = f"Pago a proveedor {contraparte} · {invoice.numero_factura}"
    else:
        entry_lines = [
            (
                bank_acc.id,
                f"Ingreso {bank_acc.nombre} · ref. {payload.referencia or invoice.numero_factura}",
                monto,
                Decimal("0.00"),
            ),
            (
                mapping.cuenta_haber_id,
                f"Cobro a {contraparte} · {invoice.numero_factura}",
                Decimal("0.00"),
                monto,
            ),
        ]
        desc = f"Cobro de cliente {contraparte} · {invoice.numero_factura}"

    entry = _post_journal(
        db,
        tenant_id=tenant_id,
        empresa_id=emp_id,
        fecha=fecha,
        proceso=tipo,
        descripcion=desc,
        referencia_tipo="pago",
        referencia_id=invoice.id,
        referencia_codigo=payload.referencia.strip() or invoice.numero_factura,
        lines=entry_lines,
        actor=actor,
    )

    default_rif = invoice.emisor_rif if invoice.modo == "compra" else invoice.receptor_rif
    prov_nombre = payload.proveedor_nombre.strip() or contraparte
    prov_rif = payload.proveedor_rif.strip() or default_rif
    banco_nombre = payload.banco_nombre.strip() or bank_acc.nombre
    prov_datos = (payload.proveedor_datos or "").strip() or None

    inferred_cuota = payload.cuota_numero
    if inferred_cuota is None and invoice.condicion_pago in ("credito", "cashea"):
        for tramo in invoice.plan_cuotas:
            if tramo["estado"] != "pagada":
                inferred_cuota = int(tramo["numero"])
                break

    payment = PaymentRecord(
        tenant_id=tenant_id,
        empresa_id=emp_id,
        tipo=tipo,
        factura_id=invoice.id,
        cuenta_banco_id=bank_acc.id,
        presupuesto_id=budget.id if budget else None,
        cuota_numero=inferred_cuota,
        fecha_pago=fecha,
        monto=monto,
        metodo=payload.metodo,
        referencia=payload.referencia.strip(),
        banco_nombre=banco_nombre,
        proveedor_nombre=prov_nombre,
        proveedor_rif=prov_rif,
        proveedor_datos=prov_datos,
        notas=(payload.notas or "").strip() or None,
        asiento_id=entry.id,
        creado_por=actor.id,
    )
    db.add(payment)

    if budget is not None:
        budget.monto_ejecutado = _q2(budget.monto_ejecutado + monto)

    invoice.saldo_pendiente = _q2(invoice.saldo_pendiente - monto)
    invoice.estado_pago = "pagada" if invoice.saldo_pendiente == Decimal("0.00") else "parcial"
    db.flush()

    audit.record_by(
        db,
        actor,
        f"tesoreria.{tipo}",
        "pago",
        entidad_id=payment.id,
        caso_id=invoice.caso_id,
        descripcion=(
            f"{'Pagó a' if tipo == 'pago_proveedor' else 'Cobró de'} {prov_nombre} "
            f"{monto} {invoice.moneda} ({invoice.numero_factura})"
        ),
        detalles={
            "cuenta_banco": f"{bank_acc.codigo} {bank_acc.nombre}",
            "banco": banco_nombre,
            "proveedor_rif": prov_rif,
            "presupuesto": budget.nombre if budget else None,
            "metodo": payment.metodo,
            "referencia": payment.referencia,
            "asiento_numero": entry.numero,
        },
    )
    db.commit()
    db.refresh(payment)
    if payment.tipo == "pago_proveedor":
        company_obj = db.get(TreasuryCompany, payment.empresa_id)
        if company_obj is not None:
            _dispatch_payment_email(db, tenant_id, company_obj, payment, invoice)
    return _serialize_payment(payment)


def _serialize_payment(p: PaymentRecord) -> dict[str, Any]:
    inv = p.factura
    contraparte = (
        (inv.emisor_nombre if inv.modo == "compra" else inv.receptor_nombre) if inv else ""
    )
    etiqueta_cuota: str | None = None
    if p.cuota_numero is not None:
        if p.cuota_numero == 0:
            etiqueta_cuota = "Pago inicial"
        elif inv and inv.cantidad_cuotas > 0:
            etiqueta_cuota = f"Cuota {p.cuota_numero} de {inv.cantidad_cuotas}"
        else:
            etiqueta_cuota = f"Cuota {p.cuota_numero}"
    return {
        "id": p.id,
        "tipo": p.tipo,
        "factura_id": p.factura_id,
        "orden_id": inv.orden_id if inv else None,
        "orden_codigo": inv.orden_codigo if inv else None,
        "numero_factura": inv.numero_factura if inv else "",
        "contraparte_nombre": p.proveedor_nombre or contraparte,
        "cuenta_banco_id": p.cuenta_banco_id,
        "cuenta_banco_codigo": p.cuenta_banco.codigo if p.cuenta_banco else "",
        "cuenta_banco_nombre": p.cuenta_banco.nombre if p.cuenta_banco else "",
        "presupuesto_id": p.presupuesto_id,
        "presupuesto_nombre": p.presupuesto.nombre if p.presupuesto else None,
        "cuota_numero": p.cuota_numero,
        "etiqueta_cuota": etiqueta_cuota,
        "fecha_pago": p.fecha_pago,
        "monto": p.monto,
        "metodo": p.metodo,
        "referencia": p.referencia,
        "banco_nombre": p.banco_nombre or (p.cuenta_banco.nombre if p.cuenta_banco else ""),
        "proveedor_nombre": p.proveedor_nombre or contraparte,
        "proveedor_rif": p.proveedor_rif
        or ((inv.emisor_rif if inv.modo == "compra" else inv.receptor_rif) if inv else ""),
        "proveedor_datos": p.proveedor_datos,
        "comprobante_file_name": p.comprobante_file_name,
        "comprobante_mime_type": p.comprobante_mime_type,
        "comprobante_size_bytes": p.comprobante_size_bytes,
        "tiene_comprobante": bool(p.comprobante_storage_key),
        "notas": p.notas,
        "asiento_id": p.asiento_id,
        "created_at": p.created_at,
    }


def upload_payment_voucher(
    db: Session,
    tenant_id: UUID,
    payment_id: UUID,
    *,
    filename: str,
    stream: BinaryIO,
    actor: Actor,
) -> dict[str, Any]:
    payment = db.execute(
        select(PaymentRecord).where(
            PaymentRecord.tenant_id == tenant_id, PaymentRecord.id == payment_id
        )
    ).unique().scalar_one_or_none()
    if payment is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pago no encontrado")
    try:
        inspected = inspect_upload(
            stream, filename, max_bytes=settings.MAX_UPLOAD_MB * 1024 * 1024
        )
    except FileRejectedError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc

    key = f"{tenant_id}/payments/{payment.id}/{uuid4().hex}{inspected.extension[:12]}"
    storage = get_storage()
    try:
        storage.put(
            key,
            inspected.stream,
            size=inspected.size,
            mime_type=inspected.mime_type,
            sha256=inspected.sha256,
            tenant_id=tenant_id,
        )
    except StorageError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="No se pudo almacenar el comprobante de pago",
        ) from exc
    finally:
        inspected.stream.close()

    old_key = payment.comprobante_storage_key
    payment.comprobante_file_name = filename[:255] or f"comprobante{inspected.extension}"
    payment.comprobante_mime_type = inspected.mime_type
    payment.comprobante_size_bytes = inspected.size
    payment.comprobante_storage_key = key

    audit.record_by(
        db,
        actor,
        "tesoreria.pago_comprobante",
        "pago",
        entidad_id=payment.id,
        descripcion=f"Cargó comprobante de pago «{payment.comprobante_file_name}»",
        detalles={"mime_type": inspected.mime_type, "size": inspected.size},
    )
    db.commit()
    db.refresh(payment)
    if old_key and old_key != key:
        try:
            storage.delete(old_key)
        except StorageError:
            log.warning("payment_voucher.cleanup_failed", key=old_key)
    return _serialize_payment(payment)


def get_payment_voucher(
    db: Session, tenant_id: UUID, payment_id: UUID
) -> tuple[Iterator[bytes], str, str]:
    payment = db.execute(
        select(PaymentRecord).where(
            PaymentRecord.tenant_id == tenant_id, PaymentRecord.id == payment_id
        )
    ).unique().scalar_one_or_none()
    if payment is None or not payment.comprobante_storage_key:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Este pago no tiene comprobante adjunto",
        )
    storage = get_storage()
    if not storage.exists(payment.comprobante_storage_key):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="El archivo del comprobante no está disponible en almacenamiento",
        )
    return (
        storage.iter_chunks(payment.comprobante_storage_key),
        payment.comprobante_mime_type or "application/octet-stream",
        payment.comprobante_file_name or "comprobante.pdf",
    )


def list_payments(
    db: Session,
    tenant_id: UUID,
    *,
    empresa_id: UUID | None = None,
    tipo: str | None = None,
    limit: int = 200,
    offset: int = 0,
) -> list[dict[str, Any]]:
    company = ensure_defaults_for_read(db, tenant_id, empresa_id)
    stmt = select(PaymentRecord).where(
        PaymentRecord.tenant_id == tenant_id, PaymentRecord.empresa_id == company.id
    )
    if tipo:
        stmt = stmt.where(PaymentRecord.tipo == tipo)
    rows = db.execute(
        stmt.order_by(PaymentRecord.created_at.desc()).offset(offset).limit(limit)
    ).scalars()
    return [_serialize_payment(p) for p in rows]


# --- Asientos contables ------------------------------------------------------
def _serialize_entry(e: JournalEntry) -> dict[str, Any]:
    return {
        "id": e.id,
        "numero": e.numero,
        "fecha": e.fecha,
        "proceso": e.proceso,
        "descripcion": e.descripcion,
        "referencia_tipo": e.referencia_tipo,
        "referencia_codigo": e.referencia_codigo,
        "total_debe": e.total_debe,
        "total_haber": e.total_haber,
        "created_at": e.created_at,
        "lineas": [
            {
                "id": line.id,
                "cuenta_id": line.cuenta_id,
                "cuenta_codigo": line.cuenta.codigo if line.cuenta else "",
                "cuenta_nombre": line.cuenta.nombre if line.cuenta else "",
                "descripcion": line.descripcion,
                "debe": line.debe,
                "haber": line.haber,
            }
            for line in e.lineas
        ],
    }


def list_journal_entries(
    db: Session, tenant_id: UUID, *, empresa_id: UUID | None = None, limit: int = 100
) -> list[dict[str, Any]]:
    company = ensure_defaults_for_read(db, tenant_id, empresa_id)
    rows = (
        db.execute(
            select(JournalEntry)
            .where(JournalEntry.tenant_id == tenant_id, JournalEntry.empresa_id == company.id)
            .order_by(JournalEntry.numero.desc())
            .limit(limit)
        )
        .unique()
        .scalars()
    )
    return [_serialize_entry(e) for e in rows]


def create_manual_entry(
    db: Session,
    tenant_id: UUID,
    payload: ManualJournalCreate,
    actor: Actor,
    *,
    empresa_id: UUID | None = None,
) -> dict[str, Any]:
    company = ensure_defaults(db, tenant_id, empresa_id)
    emp_id = company.id
    lines: list[tuple[UUID, str, Decimal, Decimal]] = []
    for item in payload.lineas:
        _get_account_or_404(db, tenant_id, item.cuenta_id, empresa_id=emp_id)
        lines.append(
            (
                item.cuenta_id,
                item.descripcion.strip() or payload.descripcion.strip(),
                item.debe,
                item.haber,
            )
        )
    entry = _post_journal(
        db,
        tenant_id=tenant_id,
        empresa_id=emp_id,
        fecha=payload.fecha or date.today(),
        proceso="manual",
        descripcion=payload.descripcion.strip(),
        referencia_tipo="manual",
        referencia_id=None,
        referencia_codigo=(payload.referencia_codigo or "").strip() or None,
        lines=lines,
        actor=actor,
    )
    audit.record_by(
        db,
        actor,
        "tesoreria.asiento_manual",
        "asiento",
        entidad_id=entry.id,
        descripcion=f"Registró asiento manual #{entry.numero} por {entry.total_debe}",
    )
    db.commit()
    loaded = (
        db.execute(select(JournalEntry).where(JournalEntry.id == entry.id)).unique().scalar_one()
    )
    return _serialize_entry(loaded)


# --- Resumen KPI -------------------------------------------------------------
def get_summary(db: Session, tenant_id: UUID, *, empresa_id: UUID | None = None) -> dict[str, Any]:
    company = ensure_defaults_for_read(db, tenant_id, empresa_id)
    emp_id = company.id
    moneda_defecto = db.execute(
        select(FiscalConfig.moneda_defecto).where(
            FiscalConfig.tenant_id == tenant_id, FiscalConfig.empresa_id == emp_id
        )
    ).scalar_one()

    # 1. CxP / CxC agregadas en SQL (sin hidratar facturas históricas en Python)
    inv_rows = db.execute(
        select(
            FiscalInvoice.modo,
            func.coalesce(func.sum(FiscalInvoice.saldo_pendiente), Decimal("0.00")),
            func.count(FiscalInvoice.id),
        )
        .where(
            FiscalInvoice.tenant_id == tenant_id,
            FiscalInvoice.empresa_id == emp_id,
            FiscalInvoice.estado_pago != "anulada",
            FiscalInvoice.saldo_pendiente > Decimal("0.00"),
        )
        .group_by(FiscalInvoice.modo)
    ).all()
    cxp_pendiente = Decimal("0.00")
    cxp_open_count = 0
    cxc_pendiente = Decimal("0.00")
    cxc_open_count = 0
    for inv_modo, saldo_sum, cnt in inv_rows:
        if inv_modo == "compra":
            cxp_pendiente = _q2(Decimal(saldo_sum))
            cxp_open_count = int(cnt)
        elif inv_modo == "venta":
            cxc_pendiente = _q2(Decimal(saldo_sum))
            cxc_open_count = int(cnt)

    # 2. Inventario agregado en SQL
    inv_prod_count, inv_val_raw, low_stock_raw = db.execute(
        select(
            func.count(Product.id),
            func.coalesce(func.sum(Product.stock_actual * Product.costo_unitario), Decimal("0.00")),
            func.coalesce(
                func.sum(case((Product.stock_actual <= Product.stock_minimo, 1), else_=0)), 0
            ),
        ).where(
            Product.tenant_id == tenant_id,
            Product.empresa_id == emp_id,
            Product.activo.is_(True),
        )
    ).one()
    inv_val = _q2(Decimal(inv_val_raw))
    low_stock = int(low_stock_raw)

    # 3. Saldo neto de cuentas banco/caja activas en SQL
    bank_balance_raw = db.execute(
        select(
            func.coalesce(
                func.sum(
                    case(
                        (
                            Account.naturaleza == "deudora",
                            JournalLine.debe - JournalLine.haber,
                        ),
                        else_=JournalLine.haber - JournalLine.debe,
                    )
                ),
                Decimal("0.00"),
            )
        )
        .select_from(Account)
        .join(
            JournalLine,
            (JournalLine.cuenta_id == Account.id)
            & (JournalLine.tenant_id == tenant_id)
            & (JournalLine.empresa_id == emp_id),
        )
        .where(
            Account.tenant_id == tenant_id,
            Account.empresa_id == emp_id,
            Account.es_banco_caja.is_(True),
            Account.activa.is_(True),
        )
    ).scalar_one()
    bank_balance = _q2(Decimal(bank_balance_raw))

    # 4. Órdenes pendientes agrupadas en una sola consulta SQL
    ord_rows = db.execute(
        select(TreasuryOrder.modo, func.count(TreasuryOrder.id))
        .where(
            TreasuryOrder.tenant_id == tenant_id,
            TreasuryOrder.empresa_id == emp_id,
            TreasuryOrder.estado == "pendiente",
        )
        .group_by(TreasuryOrder.modo)
    ).all()
    ord_counts = {m: int(c) for m, c in ord_rows}
    oc_pend = ord_counts.get("compra", 0)
    ov_pend = ord_counts.get("venta", 0)

    asientos_total = db.execute(
        select(func.count(JournalEntry.id)).where(
            JournalEntry.tenant_id == tenant_id, JournalEntry.empresa_id == emp_id
        )
    ).scalar_one()

    # 5. Presupuestos activos agregados en SQL
    pres_asig_raw, pres_ejec_raw = db.execute(
        select(
            func.coalesce(func.sum(SupplierBudget.monto_asignado), Decimal("0.00")),
            func.coalesce(func.sum(SupplierBudget.monto_ejecutado), Decimal("0.00")),
        ).where(
            SupplierBudget.tenant_id == tenant_id,
            SupplierBudget.empresa_id == emp_id,
            SupplierBudget.estado == "activo",
        )
    ).one()
    pres_asig = _q2(Decimal(pres_asig_raw))
    pres_ejec = _q2(Decimal(pres_ejec_raw))
    pres_disp = _q2(max(Decimal("0.00"), pres_asig - pres_ejec))

    bancos_activos = db.execute(
        select(func.count(BankAccount.id)).where(
            BankAccount.tenant_id == tenant_id,
            BankAccount.empresa_id == emp_id,
            BankAccount.activa.is_(True),
        )
    ).scalar_one()

    return {
        "moneda": moneda_defecto,
        "cxp_pendiente": cxp_pendiente,
        "cxp_facturas_abiertas": cxp_open_count,
        "cxc_pendiente": cxc_pendiente,
        "cxc_facturas_abiertas": cxc_open_count,
        "inventario_valor": inv_val,
        "inventario_productos": int(inv_prod_count),
        "inventario_stock_bajo": low_stock,
        "saldo_bancos_caja": bank_balance,
        "ordenes_compra_pendientes": oc_pend,
        "ordenes_venta_pendientes": ov_pend,
        "asientos_total": int(asientos_total),
        "presupuesto_asignado": pres_asig,
        "presupuesto_ejecutado": pres_ejec,
        "presupuesto_disponible": pres_disp,
        "bancos_activos": int(bancos_activos),
    }


# --- Empresas (multi-empresa) ------------------------------------------------
def list_companies(db: Session, tenant_id: UUID) -> Sequence[TreasuryCompany]:
    ensure_defaults_for_read(db, tenant_id)
    return (
        db.execute(
            select(TreasuryCompany)
            .where(TreasuryCompany.tenant_id == tenant_id)
            .order_by(TreasuryCompany.created_at.asc())
        )
        .scalars()
        .all()
    )


def create_company(
    db: Session, tenant_id: UUID, payload: CompanyCreate, actor: Actor
) -> TreasuryCompany:
    ensure_defaults(db, tenant_id)
    name = payload.nombre.strip()
    dup = db.execute(
        select(TreasuryCompany).where(
            TreasuryCompany.tenant_id == tenant_id, TreasuryCompany.nombre == name
        )
    ).scalar_one_or_none()
    if dup:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Ya existe la empresa «{name}»",
        )
    comp = TreasuryCompany(
        tenant_id=tenant_id,
        nombre=name,
        rif=payload.rif.strip().upper(),
        direccion_fiscal=payload.direccion_fiscal.strip(),
        telefono=payload.telefono.strip(),
        correo=payload.correo.strip(),
        moneda=payload.moneda.strip().upper(),
    )
    db.add(comp)
    db.flush()
    ensure_defaults(db, tenant_id, comp.id)
    audit.record_by(
        db,
        actor,
        "tesoreria.empresa_creada",
        "empresa",
        entidad_id=comp.id,
        descripcion=f"Registró empresa {comp.nombre} ({comp.rif or 'sin RIF'})",
    )
    db.commit()
    db.refresh(comp)
    return comp


def update_company(
    db: Session, tenant_id: UUID, company_id: UUID, payload: CompanyUpdate, actor: Actor
) -> TreasuryCompany:
    comp = db.execute(
        select(TreasuryCompany).where(
            TreasuryCompany.tenant_id == tenant_id, TreasuryCompany.id == company_id
        )
    ).scalar_one_or_none()
    if comp is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Empresa no encontrada")
    if payload.nombre is not None:
        comp.nombre = payload.nombre.strip()
    if payload.rif is not None:
        comp.rif = payload.rif.strip().upper()
    if payload.direccion_fiscal is not None:
        comp.direccion_fiscal = payload.direccion_fiscal.strip()
    if payload.telefono is not None:
        comp.telefono = payload.telefono.strip()
    if payload.correo is not None:
        comp.correo = payload.correo.strip()
    if payload.moneda is not None:
        comp.moneda = payload.moneda.strip().upper()
    if payload.activa is not None:
        comp.activa = payload.activa
    audit.record_by(
        db,
        actor,
        "tesoreria.empresa_actualizada",
        "empresa",
        entidad_id=comp.id,
        descripcion=f"Actualizó empresa {comp.nombre}",
    )
    db.commit()
    db.refresh(comp)
    return comp


# --- Manejo de bancos --------------------------------------------------------
def _account_balances_map(
    db: Session,
    tenant_id: UUID,
    *,
    empresa_id: UUID | None = None,
    _resolved_emp_id: UUID | None = None,
) -> dict[UUID, Decimal]:
    return {
        a["id"]: Decimal(a["saldo"])
        for a in list_accounts_with_balances(
            db, tenant_id, empresa_id=empresa_id, _resolved_emp_id=_resolved_emp_id
        )
    }


def _serialize_bank(b: BankAccount, balances: dict[UUID, Decimal]) -> dict[str, Any]:
    return {
        "id": b.id,
        "empresa_id": b.empresa_id,
        "empresa_nombre": b.empresa.nombre if b.empresa else None,
        "cuenta_contable_id": b.cuenta_contable_id,
        "cuenta_contable_codigo": b.cuenta_contable.codigo if b.cuenta_contable else "",
        "cuenta_contable_nombre": b.cuenta_contable.nombre if b.cuenta_contable else "",
        "banco_nombre": b.banco_nombre,
        "numero_cuenta": b.numero_cuenta,
        "tipo_cuenta": b.tipo_cuenta,
        "titular": b.titular,
        "moneda": b.moneda,
        "saldo_inicial": b.saldo_inicial,
        "saldo_actual": balances.get(b.cuenta_contable_id, Decimal("0.00")),
        "activa": b.activa,
        "created_at": b.created_at,
    }


def list_bank_accounts(
    db: Session, tenant_id: UUID, *, empresa_id: UUID | None = None
) -> list[dict[str, Any]]:
    emp_id = ensure_defaults_for_read(db, tenant_id, empresa_id).id
    balances = _account_balances_map(db, tenant_id, _resolved_emp_id=emp_id)
    rows = db.execute(
        select(BankAccount)
        .where(BankAccount.tenant_id == tenant_id, BankAccount.empresa_id == emp_id)
        .order_by(BankAccount.banco_nombre.asc())
    ).scalars()
    return [_serialize_bank(b, balances) for b in rows]


def _next_bank_account_code(db: Session, tenant_id: UUID, empresa_id: UUID) -> str:
    codes = set(
        db.execute(
            select(Account.codigo).where(
                Account.tenant_id == tenant_id, Account.empresa_id == empresa_id
            )
        )
        .scalars()
        .all()
    )
    for i in range(1, 999):
        candidate = f"1.1.02.{i:02d}"
        if candidate not in codes:
            return candidate
    return f"1.1.02.{len(codes) + 1}"


def create_bank_account(
    db: Session,
    tenant_id: UUID,
    payload: BankAccountCreate,
    actor: Actor,
    *,
    empresa_id: UUID | None = None,
) -> dict[str, Any]:
    target_emp_id = payload.empresa_id or empresa_id
    company = ensure_defaults(db, tenant_id, target_emp_id)
    emp_id = company.id
    titular = payload.titular.strip() or company.nombre

    created_new_acc = False
    if payload.cuenta_contable_id is not None:
        acc = _get_account_or_404(db, tenant_id, payload.cuenta_contable_id, empresa_id=emp_id)
        if not acc.es_banco_caja:
            acc.es_banco_caja = True
    else:
        code = _next_bank_account_code(db, tenant_id, emp_id)
        acc = Account(
            tenant_id=tenant_id,
            empresa_id=emp_id,
            codigo=code,
            nombre=f"{payload.banco_nombre.strip()} ({payload.tipo_cuenta})",
            tipo="activo",
            naturaleza="deudora",
            es_banco_caja=True,
            moneda=payload.moneda.strip().upper(),
        )
        db.add(acc)
        db.flush()
        created_new_acc = True

    saldo_ini = _q2(payload.saldo_inicial)
    bank = BankAccount(
        tenant_id=tenant_id,
        empresa_id=emp_id,
        cuenta_contable_id=acc.id,
        banco_nombre=payload.banco_nombre.strip(),
        numero_cuenta=payload.numero_cuenta.strip(),
        tipo_cuenta=payload.tipo_cuenta,
        titular=titular,
        moneda=payload.moneda.strip().upper(),
        saldo_inicial=saldo_ini,
    )
    db.add(bank)
    db.flush()

    if created_new_acc and saldo_ini > Decimal("0.00"):
        cap = db.execute(
            select(Account).where(
                Account.tenant_id == tenant_id,
                Account.empresa_id == emp_id,
                Account.codigo == "3.1.01",
            )
        ).scalar_one_or_none()
        if cap is not None:
            _post_journal(
                db,
                tenant_id=tenant_id,
                empresa_id=emp_id,
                fecha=date.today(),
                proceso="apertura_banco",
                descripcion=f"Saldo inicial cuenta bancaria {bank.banco_nombre}",
                referencia_tipo="banco",
                referencia_id=bank.id,
                referencia_codigo=bank.numero_cuenta or acc.codigo,
                lines=[
                    (acc.id, f"Saldo inicial {bank.banco_nombre}", saldo_ini, Decimal("0.00")),
                    (
                        cap.id,
                        f"Contrapartida saldo inicial {bank.banco_nombre}",
                        Decimal("0.00"),
                        saldo_ini,
                    ),
                ],
                actor=actor,
            )

    audit.record_by(
        db,
        actor,
        "tesoreria.banco_creado",
        "banco",
        entidad_id=bank.id,
        descripcion=(
            f"Registró cuenta bancaria {bank.banco_nombre} ({bank.numero_cuenta or acc.codigo})"
        ),
    )
    db.commit()
    db.refresh(bank)
    balances = _account_balances_map(db, tenant_id, empresa_id=emp_id)
    return _serialize_bank(bank, balances)


def update_bank_account(
    db: Session, tenant_id: UUID, bank_id: UUID, payload: BankAccountUpdate, actor: Actor
) -> dict[str, Any]:
    bank = db.execute(
        select(BankAccount).where(BankAccount.tenant_id == tenant_id, BankAccount.id == bank_id)
    ).scalar_one_or_none()
    if bank is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Cuenta bancaria no encontrada"
        )
    if payload.empresa_id is not None:
        bank.empresa_id = payload.empresa_id
    if payload.banco_nombre is not None:
        bank.banco_nombre = payload.banco_nombre.strip()
    if payload.numero_cuenta is not None:
        bank.numero_cuenta = payload.numero_cuenta.strip()
    if payload.tipo_cuenta is not None:
        bank.tipo_cuenta = payload.tipo_cuenta
    if payload.titular is not None:
        bank.titular = payload.titular.strip()
    if payload.activa is not None:
        bank.activa = payload.activa
    audit.record_by(
        db,
        actor,
        "tesoreria.banco_actualizado",
        "banco",
        entidad_id=bank.id,
        descripcion=f"Actualizó cuenta bancaria {bank.banco_nombre}",
    )
    db.commit()
    db.refresh(bank)
    balances = _account_balances_map(db, tenant_id, empresa_id=bank.empresa_id)
    return _serialize_bank(bank, balances)


def _serialize_bank_movement(m: BankMovement) -> dict[str, Any]:
    return {
        "id": m.id,
        "banco_id": m.banco_id,
        "banco_nombre": m.banco.banco_nombre if m.banco else "",
        "banco_destino_id": m.banco_destino_id,
        "banco_destino_nombre": m.banco_destino.banco_nombre if m.banco_destino else None,
        "tipo": m.tipo,
        "fecha": m.fecha,
        "monto": m.monto,
        "referencia": m.referencia,
        "descripcion": m.descripcion,
        "asiento_id": m.asiento_id,
        "created_at": m.created_at,
    }


def list_bank_movements(
    db: Session, tenant_id: UUID, *, empresa_id: UUID | None = None, limit: int = 120
) -> list[dict[str, Any]]:
    company = ensure_defaults_for_read(db, tenant_id, empresa_id)
    rows = db.execute(
        select(BankMovement)
        .where(BankMovement.tenant_id == tenant_id, BankMovement.empresa_id == company.id)
        .order_by(BankMovement.created_at.desc())
        .limit(limit)
    ).scalars()
    return [_serialize_bank_movement(m) for m in rows]


def create_bank_movement(
    db: Session, tenant_id: UUID, payload: BankMovementCreate, actor: Actor
) -> dict[str, Any]:
    banco = db.execute(
        select(BankAccount).where(
            BankAccount.tenant_id == tenant_id, BankAccount.id == payload.banco_id
        )
    ).scalar_one_or_none()
    if banco is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Cuenta bancaria de origen no encontrada"
        )
    company = ensure_defaults(db, tenant_id, banco.empresa_id)
    emp_id = company.id

    monto = _q2(payload.monto)
    fecha = payload.fecha or date.today()
    desc = payload.descripcion.strip()
    ref = payload.referencia.strip()
    banco_destino: BankAccount | None = None
    contra_id: UUID | None = None

    if payload.tipo == "transferencia":
        if payload.banco_destino_id is None or payload.banco_destino_id == banco.id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Seleccione una cuenta bancaria destino diferente a la cuenta origen",
            )
        banco_destino = db.execute(
            select(BankAccount).where(
                BankAccount.tenant_id == tenant_id,
                BankAccount.empresa_id == emp_id,
                BankAccount.id == payload.banco_destino_id,
            )
        ).scalar_one_or_none()
        if banco_destino is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Cuenta bancaria destino no encontrada",
            )
        entry_lines = [
            (
                banco_destino.cuenta_contable_id,
                f"Transferencia recibida de {banco.banco_nombre} · {desc}",
                monto,
                Decimal("0.00"),
            ),
            (
                banco.cuenta_contable_id,
                f"Transferencia enviada a {banco_destino.banco_nombre} · {desc}",
                Decimal("0.00"),
                monto,
            ),
        ]
    else:
        if payload.cuenta_contrapartida_id is not None:
            contra = _get_account_or_404(
                db, tenant_id, payload.cuenta_contrapartida_id, empresa_id=emp_id
            )
        else:
            default_code = "3.1.01" if payload.tipo == "deposito" else "5.1.02"
            found_contra = db.execute(
                select(Account).where(
                    Account.tenant_id == tenant_id,
                    Account.empresa_id == emp_id,
                    Account.codigo == default_code,
                )
            ).scalar_one_or_none()
            if found_contra is None:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Seleccione una cuenta contable de contrapartida",
                )
            contra = found_contra
        contra_id = contra.id
        if payload.tipo == "deposito":
            entry_lines = [
                (
                    banco.cuenta_contable_id,
                    f"Depósito en {banco.banco_nombre} · {desc}",
                    monto,
                    Decimal("0.00"),
                ),
                (contra.id, f"Contrapartida depósito · {desc}", Decimal("0.00"), monto),
            ]
        else:
            entry_lines = [
                (
                    contra.id,
                    f"Egreso / retiro desde {banco.banco_nombre} · {desc}",
                    monto,
                    Decimal("0.00"),
                ),
                (
                    banco.cuenta_contable_id,
                    f"Retiro de {banco.banco_nombre} · {desc}",
                    Decimal("0.00"),
                    monto,
                ),
            ]

    entry = _post_journal(
        db,
        tenant_id=tenant_id,
        empresa_id=emp_id,
        fecha=fecha,
        proceso=f"banco_{payload.tipo}",
        descripcion=f"{payload.tipo.capitalize()} bancario · {desc}",
        referencia_tipo="banco",
        referencia_id=banco.id,
        referencia_codigo=ref or banco.numero_cuenta or None,
        lines=entry_lines,
        actor=actor,
    )

    mov = BankMovement(
        tenant_id=tenant_id,
        empresa_id=emp_id,
        banco_id=banco.id,
        banco_destino_id=banco_destino.id if banco_destino else None,
        tipo=payload.tipo,
        fecha=fecha,
        monto=monto,
        referencia=ref,
        descripcion=desc,
        cuenta_contrapartida_id=contra_id,
        asiento_id=entry.id,
        creado_por=actor.id,
    )
    db.add(mov)
    db.flush()
    audit.record_by(
        db,
        actor,
        "tesoreria.movimiento_bancario",
        "banco",
        entidad_id=mov.id,
        descripcion=f"Registró {mov.tipo} de {monto} en {banco.banco_nombre}",
        detalles={"referencia": ref, "asiento_numero": entry.numero},
    )
    db.commit()
    db.refresh(mov)
    return _serialize_bank_movement(mov)


# --- Presupuestos de empresas para pago a proveedores ------------------------
def _serialize_budget(b: SupplierBudget) -> dict[str, Any]:
    disponible = _q2(max(Decimal("0.00"), b.monto_asignado - b.monto_ejecutado))
    pct = (
        round(float(b.monto_ejecutado / b.monto_asignado * Decimal("100")), 1)
        if b.monto_asignado > 0
        else 0.0
    )
    return {
        "id": b.id,
        "empresa_id": b.empresa_id,
        "empresa_nombre": b.empresa.nombre if b.empresa else "",
        "empresa_rif": b.empresa.rif if b.empresa else "",
        "nombre": b.nombre,
        "periodo": b.periodo,
        "categoria": b.categoria,
        "moneda": b.moneda,
        "monto_asignado": b.monto_asignado,
        "monto_ejecutado": b.monto_ejecutado,
        "monto_disponible": disponible,
        "porcentaje_ejecutado": pct,
        "fecha_inicio": b.fecha_inicio,
        "fecha_fin": b.fecha_fin,
        "estado": b.estado,
        "notas": b.notas,
        "created_at": b.created_at,
    }


def list_budgets(
    db: Session,
    tenant_id: UUID,
    *,
    empresa_id: UUID | None = None,
    limit: int = 200,
    offset: int = 0,
) -> list[dict[str, Any]]:
    company = ensure_defaults_for_read(db, tenant_id, empresa_id)
    stmt = select(SupplierBudget).where(
        SupplierBudget.tenant_id == tenant_id, SupplierBudget.empresa_id == company.id
    )
    rows = db.execute(
        stmt.order_by(SupplierBudget.created_at.desc()).offset(offset).limit(limit)
    ).scalars()
    return [_serialize_budget(b) for b in rows]


def create_budget(
    db: Session, tenant_id: UUID, payload: SupplierBudgetCreate, actor: Actor
) -> dict[str, Any]:
    ensure_defaults(db, tenant_id)
    comp = db.execute(
        select(TreasuryCompany).where(
            TreasuryCompany.tenant_id == tenant_id, TreasuryCompany.id == payload.empresa_id
        )
    ).scalar_one_or_none()
    if comp is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Empresa no encontrada")
    budget = SupplierBudget(
        tenant_id=tenant_id,
        empresa_id=comp.id,
        nombre=payload.nombre.strip(),
        periodo=payload.periodo.strip(),
        categoria=payload.categoria.strip() or "Proveedores",
        moneda=payload.moneda.strip().upper(),
        monto_asignado=_q2(payload.monto_asignado),
        monto_ejecutado=Decimal("0.00"),
        fecha_inicio=payload.fecha_inicio or date.today(),
        fecha_fin=payload.fecha_fin,
        estado="activo",
        notas=(payload.notas or "").strip() or None,
        creado_por=actor.id,
    )
    db.add(budget)
    db.flush()
    audit.record_by(
        db,
        actor,
        "tesoreria.presupuesto_cargado",
        "presupuesto",
        entidad_id=budget.id,
        descripcion=(
            f"Cargó presupuesto «{budget.nombre}» para {comp.nombre} "
            f"por {budget.monto_asignado} {budget.moneda}"
        ),
    )
    db.commit()
    db.refresh(budget)
    return _serialize_budget(budget)


def update_budget(
    db: Session, tenant_id: UUID, budget_id: UUID, payload: SupplierBudgetUpdate, actor: Actor
) -> dict[str, Any]:
    budget = db.execute(
        select(SupplierBudget).where(
            SupplierBudget.tenant_id == tenant_id, SupplierBudget.id == budget_id
        )
    ).scalar_one_or_none()
    if budget is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Presupuesto no encontrado"
        )
    if payload.nombre is not None:
        budget.nombre = payload.nombre.strip()
    if payload.periodo is not None:
        budget.periodo = payload.periodo.strip()
    if payload.categoria is not None:
        budget.categoria = payload.categoria.strip()
    if payload.monto_asignado is not None:
        nuevo = _q2(payload.monto_asignado)
        if nuevo < budget.monto_ejecutado:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"El monto asignado ({nuevo}) no puede ser menor al ya ejecutado "
                    f"({budget.monto_ejecutado})"
                ),
            )
        budget.monto_asignado = nuevo
    if payload.fecha_fin is not None:
        budget.fecha_fin = payload.fecha_fin
    if payload.estado is not None:
        budget.estado = payload.estado
    if payload.notas is not None:
        budget.notas = payload.notas.strip() or None
    audit.record_by(
        db,
        actor,
        "tesoreria.presupuesto_actualizado",
        "presupuesto",
        entidad_id=budget.id,
        descripcion=(
            f"Actualizó presupuesto «{budget.nombre}» ({budget.monto_asignado} {budget.moneda})"
        ),
    )
    db.commit()
    db.refresh(budget)
    return _serialize_budget(budget)


# --- Notas de entrega --------------------------------------------------------
def _next_delivery_note_number(db: Session, tenant_id: UUID, empresa_id: UUID) -> str:
    _lock_sequence(db, empresa_id, "delivery_note")
    count = db.execute(
        select(func.count(DeliveryNote.id)).where(
            DeliveryNote.tenant_id == tenant_id, DeliveryNote.empresa_id == empresa_id
        )
    ).scalar_one()
    seq = int(count) + 1
    while True:
        code = f"NE-{seq:06d}"
        exists = db.execute(
            select(DeliveryNote.id).where(
                DeliveryNote.tenant_id == tenant_id,
                DeliveryNote.empresa_id == empresa_id,
                DeliveryNote.numero_nota == code,
            )
        ).scalar_one_or_none()
        if exists is None:
            return code
        seq += 1


def _archive_delivery_note_to_case(
    db: Session,
    *,
    tenant_id: UUID,
    note: DeliveryNote,
    cfg: FiscalConfig,
    actor: Actor,
) -> Document | None:
    if note.caso_id is None:
        return None
    case = db.execute(
        select(Case).where(Case.tenant_id == tenant_id, Case.id == note.caso_id)
    ).scalar_one_or_none()
    if case is None:
        return None
    target_category = (
        db.execute(
            select(CaseCategory)
            .where(
                CaseCategory.tenant_id == tenant_id,
                CaseCategory.definicion_id == case.definicion_id,
                CaseCategory.guardar_factura_proveedor.is_(True),
            )
            .order_by(CaseCategory.orden.asc())
        )
        .scalars()
        .first()
    )
    if target_category is None:
        return None

    pdf_bytes = render_delivery_note_pdf(note, cfg)
    sha256 = hashlib.sha256(pdf_bytes).hexdigest()
    safe_num = re.sub(r"[^A-Za-z0-9_-]+", "_", note.numero_nota).strip("_") or "nota"
    file_name = f"nota_entrega_{safe_num}.pdf"
    storage = get_storage()
    storage_key = build_key(tenant_id, case.id, target_category.id, ".pdf")
    try:
        storage.put(
            storage_key,
            io.BytesIO(pdf_bytes),
            size=len(pdf_bytes),
            mime_type="application/pdf",
            sha256=sha256,
            tenant_id=tenant_id,
        )
    except StorageError as exc:
        log.error("treasury.delivery_note_archive_failed", error=str(exc))
        return None

    modo_lbl = "Despacho" if note.modo == "venta" else "Recepción"
    doc = Document(
        tenant_id=tenant_id,
        caso_id=case.id,
        categoria_id=target_category.id,
        nombre=f"Nota de entrega {note.numero_nota} ({modo_lbl})"[:256],
        file_name=file_name[:512],
        storage_key=storage_key,
        mime_type="application/pdf",
        size_bytes=len(pdf_bytes),
        datos={
            "numero_nota": note.numero_nota,
            "modo": note.modo,
            "contraparte": note.contraparte_nombre,
            "transportista": note.transportista,
            "estado": note.estado,
        },
        sha256=sha256,
        storage_driver=storage.driver,
        estado_revision="aprobado",
        created_by=actor.id,
    )
    db.add(doc)
    db.flush()
    note.documento_id = doc.id
    audit.record_by(
        db,
        actor,
        "documento.cargado",
        "documento",
        entidad_id=doc.id,
        caso_id=case.id,
        documento_id=doc.id,
        descripcion=(
            f"Archivó automáticamente «{doc.nombre}» en {target_category.nombre} "
            f"(expediente {case.codigo})"
        ),
        detalles={"archivo": file_name, "origen": "nota_entrega", "sha256": sha256},
    )
    return doc


def list_delivery_notes(
    db: Session,
    tenant_id: UUID,
    *,
    empresa_id: UUID | None = None,
    modo: str | None = None,
    limit: int = 200,
    offset: int = 0,
) -> Sequence[DeliveryNote]:
    company = ensure_defaults_for_read(db, tenant_id, empresa_id)
    stmt = select(DeliveryNote).where(
        DeliveryNote.tenant_id == tenant_id, DeliveryNote.empresa_id == company.id
    )
    if modo:
        stmt = stmt.where(DeliveryNote.modo == modo)
    return (
        db.execute(stmt.order_by(DeliveryNote.created_at.desc()).offset(offset).limit(limit))
        .scalars()
        .all()
    )


def create_delivery_note(
    db: Session,
    tenant_id: UUID,
    payload: DeliveryNoteCreate,
    actor: Actor,
    *,
    empresa_id: UUID | None = None,
) -> DeliveryNote:
    company = ensure_defaults(db, tenant_id, empresa_id)
    emp_id = company.id
    cfg = db.execute(
        select(FiscalConfig).where(
            FiscalConfig.tenant_id == tenant_id, FiscalConfig.empresa_id == emp_id
        )
    ).scalar_one()

    if payload.orden_id is not None or payload.factura_id is not None:
        dup_filters = []
        if payload.orden_id is not None:
            dup_filters.append(DeliveryNote.orden_id == payload.orden_id)
        if payload.factura_id is not None:
            dup_filters.append(DeliveryNote.factura_id == payload.factura_id)
        existing_active = db.execute(
            select(DeliveryNote).where(
                DeliveryNote.tenant_id == tenant_id,
                DeliveryNote.empresa_id == emp_id,
                DeliveryNote.estado.notin_(("anulada", "devuelta")),
                or_(*dup_filters),
            )
        ).scalars().first()
        if existing_active is not None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Ya existe la nota de entrega activa {existing_active.numero_nota} "
                    "asociada a esta orden o factura"
                ),
            )

    numero = _next_delivery_note_number(db, tenant_id, emp_id)
    fecha_emision = payload.fecha_emision or date.today()
    items_out: list[dict[str, Any]] = []
    pending_movements: list[InventoryMovement] = []
    total_stock_val = Decimal("0.00")

    for raw in payload.items:
        qty = _q3(raw.cantidad)
        prod: Product | None = None
        if raw.producto_id is not None:
            prod = db.execute(
                select(Product).where(
                    Product.tenant_id == tenant_id,
                    Product.empresa_id == emp_id,
                    Product.id == raw.producto_id,
                )
            ).scalar_one_or_none()
            if prod is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND, detail="Producto no encontrado"
                )
            sku = prod.sku
            nombre = prod.nombre
            unidad = prod.unidad
        else:
            sku = raw.sku.strip() or "ITEM"
            nombre = raw.nombre.strip()
            unidad = raw.unidad.strip() or "unidad"
            if not nombre:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Cada ítem debe tener un producto o descripción",
                )

        if payload.afecta_inventario and prod is not None:
            unit_cost = prod.costo_unitario
            val = _q2(qty * unit_cost)
            total_stock_val += val
            if payload.modo == "venta":
                if prod.stock_actual < qty:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=(
                            f"Stock insuficiente para {prod.nombre}: "
                            f"disponible {prod.stock_actual}, solicitado {qty}"
                        ),
                    )
                prod.stock_actual = _q3(prod.stock_actual - qty)
                mov_tipo = "salida_venta"
            else:
                prod.stock_actual = _q3(prod.stock_actual + qty)
                mov_tipo = "entrada_compra"
            pending_movements.append(
                InventoryMovement(
                    tenant_id=tenant_id,
                    empresa_id=emp_id,
                    producto_id=prod.id,
                    tipo=mov_tipo,
                    cantidad=qty,
                    costo_unitario=unit_cost,
                    valor_total=val,
                    stock_resultante=prod.stock_actual,
                    referencia_tipo="nota_entrega",
                    referencia_codigo=numero,
                    notas=f"Nota de entrega {numero} · {payload.contraparte_nombre.strip()}",
                    creado_por=actor.id,
                )
            )

        items_out.append(
            {
                "producto_id": str(prod.id) if prod else None,
                "sku": sku,
                "nombre": nombre,
                "unidad": unidad,
                "cantidad": str(qty),
                "observacion": raw.observacion.strip(),
            }
        )

    note = DeliveryNote(
        tenant_id=tenant_id,
        empresa_id=emp_id,
        modo=payload.modo,
        numero_nota=numero,
        orden_id=payload.orden_id,
        factura_id=payload.factura_id,
        caso_id=payload.caso_id,
        contraparte_nombre=payload.contraparte_nombre.strip(),
        contraparte_rif=payload.contraparte_rif.strip(),
        direccion_entrega=payload.direccion_entrega.strip(),
        transportista=payload.transportista.strip(),
        recibido_por=payload.recibido_por.strip(),
        fecha_emision=fecha_emision,
        fecha_entrega=(
            payload.fecha_entrega or (fecha_emision if payload.estado == "entregada" else None)
        ),
        estado=payload.estado,
        afecta_inventario=payload.afecta_inventario,
        requiere_autorizacion=False,
        autorizada=True,
        items=items_out,
        observaciones=(payload.observaciones or "").strip() or None,
        creado_por=actor.id,
    )
    db.add(note)
    db.flush()

    for mov in pending_movements:
        mov.referencia_id = note.id
        db.add(mov)

    if payload.afecta_inventario and total_stock_val > 0:
        mapping = _get_mapping(db, tenant_id, emp_id, "ajuste_inventario")
        if payload.modo == "venta":
            entry_lines = [
                (
                    mapping.cuenta_haber_id,
                    f"Despacho nota {numero}",
                    total_stock_val,
                    Decimal("0.00"),
                ),
                (
                    mapping.cuenta_debe_id,
                    f"Salida inventario nota {numero}",
                    Decimal("0.00"),
                    total_stock_val,
                ),
            ]
        else:
            entry_lines = [
                (
                    mapping.cuenta_debe_id,
                    f"Recepción inventario nota {numero}",
                    total_stock_val,
                    Decimal("0.00"),
                ),
                (
                    mapping.cuenta_haber_id,
                    f"Contrapartida nota {numero}",
                    Decimal("0.00"),
                    total_stock_val,
                ),
            ]
        _post_journal(
            db,
            tenant_id=tenant_id,
            empresa_id=emp_id,
            fecha=fecha_emision,
            proceso="nota_entrega",
            descripcion=f"Movimiento de inventario por nota de entrega {numero}",
            referencia_tipo="nota_entrega",
            referencia_id=note.id,
            referencia_codigo=numero,
            lines=entry_lines,
            actor=actor,
        )

    archived_doc = _archive_delivery_note_to_case(
        db, tenant_id=tenant_id, note=note, cfg=cfg, actor=actor
    )
    audit.record_by(
        db,
        actor,
        "tesoreria.nota_entrega_creada",
        "nota_entrega",
        entidad_id=note.id,
        caso_id=note.caso_id,
        documento_id=archived_doc.id if archived_doc else None,
        descripcion=(
            f"Emitió nota de entrega {note.numero_nota} ({note.modo}) · {note.contraparte_nombre}"
        ),
        detalles={
            "estado": note.estado,
            "afecta_inventario": note.afecta_inventario,
            "items": len(items_out),
        },
    )
    db.commit()
    db.refresh(note)
    _dispatch_delivery_note_email(db, tenant_id, company, note, cfg)
    return note


def _resolve_refund_bank(
    db: Session,
    tenant_id: UUID,
    emp_id: UUID,
    requested_id: UUID | None,
) -> tuple[UUID, BankAccount | None]:
    """Resuelve cuenta contable de banco/caja y (si existe) el registro BankAccount."""
    if requested_id is not None:
        bank_by_id = db.execute(
            select(BankAccount).where(
                BankAccount.tenant_id == tenant_id,
                BankAccount.empresa_id == emp_id,
                BankAccount.id == requested_id,
            )
        ).scalar_one_or_none()
        if bank_by_id is not None:
            return bank_by_id.cuenta_contable_id, bank_by_id

        bank_by_ledger = db.execute(
            select(BankAccount).where(
                BankAccount.tenant_id == tenant_id,
                BankAccount.empresa_id == emp_id,
                BankAccount.cuenta_contable_id == requested_id,
            )
        ).scalar_one_or_none()
        if bank_by_ledger is not None:
            return bank_by_ledger.cuenta_contable_id, bank_by_ledger

        acc = _get_account_or_404(db, tenant_id, requested_id, empresa_id=emp_id)
        return acc.id, None

    first_bank = db.execute(
        select(BankAccount)
        .where(
            BankAccount.tenant_id == tenant_id,
            BankAccount.empresa_id == emp_id,
            BankAccount.activa.is_(True),
        )
        .order_by(BankAccount.created_at.asc())
    ).scalars().first()
    if first_bank is not None:
        return first_bank.cuenta_contable_id, first_bank

    fallback_acc = db.execute(
        select(Account)
        .where(
            Account.tenant_id == tenant_id,
            Account.empresa_id == emp_id,
            Account.codigo.in_(("1.1.02", "1.1.01")),
        )
        .order_by(Account.codigo.desc())
    ).scalars().first()
    if fallback_acc is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Seleccione una cuenta de banco o caja para registrar la devolución de dinero",
        )
    return fallback_acc.id, None


def _process_delivery_note_return(
    db: Session,
    *,
    tenant_id: UUID,
    note: DeliveryNote,
    payload: DeliveryNoteUpdate,
    actor: Actor,
) -> dict[str, Any]:
    """Ejecuta la devolución: reintegra inventario y devuelve el dinero correspondiente."""
    emp_id = note.empresa_id
    ensure_defaults(db, tenant_id, emp_id)
    fecha_dev = payload.fecha_entrega or date.today()
    motivo = (payload.motivo_devolucion or "").strip()

    # 1. Devolver productos al inventario solo si realmente hubo rebaja previa de stock
    returned_qty = Decimal("0.000")
    returned_stock_val = Decimal("0.00")
    should_restore_stock = (
        bool(note.afecta_inventario)
        if note.requiere_autorizacion
        else bool(note.afecta_inventario or note.factura_id is not None)
    )
    if should_restore_stock:
        for raw_item in note.items or []:
            prod_id_raw = raw_item.get("producto_id")
            if not prod_id_raw:
                continue
            try:
                prod_uuid = UUID(str(prod_id_raw))
            except (ValueError, TypeError):
                continue
            prod = db.execute(
                select(Product).where(
                    Product.tenant_id == tenant_id,
                    Product.empresa_id == emp_id,
                    Product.id == prod_uuid,
                )
            ).scalar_one_or_none()
            if prod is None:
                continue
            qty = _q3(Decimal(str(raw_item.get("cantidad", "0"))))
            if qty <= 0:
                continue
            unit_cost = prod.costo_unitario
            val = _q2(qty * unit_cost)
            returned_qty = _q3(returned_qty + qty)
            returned_stock_val = _q2(returned_stock_val + val)

            if note.modo == "venta":
                prod.stock_actual = _q3(prod.stock_actual + qty)
                mov_tipo = "devolucion_entrada"
            else:
                if prod.stock_actual < qty:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=(
                            f"Stock insuficiente para devolver {prod.nombre}: "
                            f"disponible {prod.stock_actual}, a devolver {qty}"
                        ),
                    )
                prod.stock_actual = _q3(prod.stock_actual - qty)
                mov_tipo = "devolucion_salida"

            db.add(
                InventoryMovement(
                    tenant_id=tenant_id,
                    empresa_id=emp_id,
                    producto_id=prod.id,
                    tipo=mov_tipo,
                    cantidad=qty,
                    costo_unitario=unit_cost,
                    valor_total=val,
                    stock_resultante=prod.stock_actual,
                    referencia_tipo="nota_entrega",
                    referencia_id=note.id,
                    referencia_codigo=note.numero_nota,
                    notas=(
                        f"Devolución nota de entrega {note.numero_nota} · "
                        f"{note.contraparte_nombre}"
                        + (f" ({motivo})" if motivo else "")
                    ),
                    creado_por=actor.id,
                )
            )

        if returned_stock_val > 0:
            mapping_inv = _get_mapping(db, tenant_id, emp_id, "ajuste_inventario")
            if note.modo == "venta":
                inv_lines = [
                    (
                        mapping_inv.cuenta_debe_id,
                        f"Reingreso inventario devolución {note.numero_nota}",
                        returned_stock_val,
                        Decimal("0.00"),
                    ),
                    (
                        mapping_inv.cuenta_haber_id,
                        f"Reverso despacho devolución {note.numero_nota}",
                        Decimal("0.00"),
                        returned_stock_val,
                    ),
                ]
            else:
                inv_lines = [
                    (
                        mapping_inv.cuenta_haber_id,
                        f"Devolución a proveedor {note.numero_nota}",
                        returned_stock_val,
                        Decimal("0.00"),
                    ),
                    (
                        mapping_inv.cuenta_debe_id,
                        f"Salida inventario devolución {note.numero_nota}",
                        Decimal("0.00"),
                        returned_stock_val,
                    ),
                ]
            _post_journal(
                db,
                tenant_id=tenant_id,
                empresa_id=emp_id,
                fecha=fecha_dev,
                proceso="devolucion_inventario",
                descripcion=f"Reverso de inventario por devolución de nota {note.numero_nota}",
                referencia_tipo="nota_entrega",
                referencia_id=note.id,
                referencia_codigo=note.numero_nota,
                lines=inv_lines,
                actor=actor,
            )

    # 2. Localizar factura / orden asociada y ejecutar devolución de dinero
    invoice: FiscalInvoice | None = None
    if note.factura_id is not None:
        invoice = db.execute(
            select(FiscalInvoice).where(
                FiscalInvoice.tenant_id == tenant_id,
                FiscalInvoice.id == note.factura_id,
            )
        ).scalar_one_or_none()
    elif note.orden_id is not None:
        invoice = db.execute(
            select(FiscalInvoice)
            .where(
                FiscalInvoice.tenant_id == tenant_id,
                FiscalInvoice.orden_id == note.orden_id,
                FiscalInvoice.estado_pago != "anulada",
            )
            .order_by(FiscalInvoice.created_at.desc())
        ).scalars().first()

    order_id = note.orden_id or (invoice.orden_id if invoice else None)
    order: TreasuryOrder | None = None
    if order_id is not None:
        order = db.execute(
            select(TreasuryOrder).where(
                TreasuryOrder.tenant_id == tenant_id,
                TreasuryOrder.id == order_id,
            )
        ).scalar_one_or_none()

    total_refunded = Decimal("0.00")

    def _record_money_refund(
        ledger_acc_id: UUID,
        bank_obj: BankAccount | None,
        contra_acc_id: UUID,
        amount: Decimal,
        label: str,
    ) -> None:
        nonlocal total_refunded
        amt = _q2(amount)
        if amt <= 0:
            return
        if note.modo == "venta":
            # Devolvemos dinero al cliente -> sale de banco/caja
            j_lines = [
                (contra_acc_id, label, amt, Decimal("0.00")),
                (ledger_acc_id, f"Reembolso nota {note.numero_nota}", Decimal("0.00"), amt),
            ]
            bm_tipo = "retiro"
            proc = "devolucion_venta"
        else:
            # Proveedor nos devuelve el dinero -> ingresa a banco/caja
            j_lines = [
                (ledger_acc_id, f"Reembolso proveedor {note.numero_nota}", amt, Decimal("0.00")),
                (contra_acc_id, label, Decimal("0.00"), amt),
            ]
            bm_tipo = "deposito"
            proc = "devolucion_compra"

        refund_entry = _post_journal(
            db,
            tenant_id=tenant_id,
            empresa_id=emp_id,
            fecha=fecha_dev,
            proceso=proc,
            descripcion=label,
            referencia_tipo="nota_entrega",
            referencia_id=note.id,
            referencia_codigo=note.numero_nota,
            lines=j_lines,
            actor=actor,
        )
        if bank_obj is not None:
            db.add(
                BankMovement(
                    tenant_id=tenant_id,
                    empresa_id=emp_id,
                    banco_id=bank_obj.id,
                    tipo=bm_tipo,
                    fecha=fecha_dev,
                    monto=amt,
                    referencia=note.numero_nota,
                    descripcion=label[:256],
                    cuenta_contrapartida_id=contra_acc_id,
                    asiento_id=refund_entry.id,
                    creado_por=actor.id,
                )
            )
        total_refunded = _q2(total_refunded + amt)

    if invoice is not None and invoice.estado_pago != "anulada":
        payments = list(
            db.execute(
                select(PaymentRecord)
                .where(
                    PaymentRecord.tenant_id == tenant_id,
                    PaymentRecord.factura_id == invoice.id,
                )
                .order_by(PaymentRecord.created_at.asc())
            ).scalars()
        )
        base_neta = _q2(invoice.subtotal_gravado + invoice.subtotal_exento)
        if invoice.modo == "venta":
            mapping_sale = _get_mapping(db, tenant_id, emp_id, "venta")
            rev_lines: list[tuple[UUID, str, Decimal, Decimal]] = []
            if invoice.monto_iva > 0 and mapping_sale.cuenta_impuesto_id:
                rev_lines.append(
                    (
                        mapping_sale.cuenta_haber_id,
                        f"Devolución venta {invoice.numero_factura}",
                        base_neta,
                        Decimal("0.00"),
                    )
                )
                rev_lines.append(
                    (
                        mapping_sale.cuenta_impuesto_id,
                        f"Reverso IVA Débito {invoice.numero_factura}",
                        invoice.monto_iva,
                        Decimal("0.00"),
                    )
                )
            else:
                rev_lines.append(
                    (
                        mapping_sale.cuenta_haber_id,
                        f"Devolución venta {invoice.numero_factura}",
                        invoice.total,
                        Decimal("0.00"),
                    )
                )
            rev_lines.append(
                (
                    mapping_sale.cuenta_debe_id,
                    f"Reverso CxC {note.contraparte_nombre} · {invoice.numero_factura}",
                    Decimal("0.00"),
                    invoice.total,
                )
            )
            _post_journal(
                db,
                tenant_id=tenant_id,
                empresa_id=emp_id,
                fecha=fecha_dev,
                proceso="devolucion_venta",
                descripcion=(
                    f"Reverso factura {invoice.numero_factura} por devolución {note.numero_nota}"
                ),
                referencia_tipo="nota_entrega",
                referencia_id=note.id,
                referencia_codigo=note.numero_nota,
                lines=rev_lines,
                actor=actor,
            )
        else:
            mapping_buy = _get_mapping(db, tenant_id, emp_id, "compra")
            rev_buy_lines: list[tuple[UUID, str, Decimal, Decimal]] = [
                (
                    mapping_buy.cuenta_haber_id,
                    f"Reverso CxP {note.contraparte_nombre} · {invoice.numero_factura}",
                    invoice.total,
                    Decimal("0.00"),
                )
            ]
            if invoice.monto_iva > 0 and mapping_buy.cuenta_impuesto_id:
                rev_buy_lines.append(
                    (
                        mapping_buy.cuenta_debe_id,
                        f"Devolución compra {invoice.numero_factura}",
                        Decimal("0.00"),
                        base_neta,
                    )
                )
                rev_buy_lines.append(
                    (
                        mapping_buy.cuenta_impuesto_id,
                        f"Reverso IVA Crédito {invoice.numero_factura}",
                        Decimal("0.00"),
                        invoice.monto_iva,
                    )
                )
            else:
                rev_buy_lines.append(
                    (
                        mapping_buy.cuenta_debe_id,
                        f"Devolución compra {invoice.numero_factura}",
                        Decimal("0.00"),
                        invoice.total,
                    )
                )
            _post_journal(
                db,
                tenant_id=tenant_id,
                empresa_id=emp_id,
                fecha=fecha_dev,
                proceso="devolucion_compra",
                descripcion=(
                    f"Reverso factura {invoice.numero_factura} por devolución {note.numero_nota}"
                ),
                referencia_tipo="nota_entrega",
                referencia_id=note.id,
                referencia_codigo=note.numero_nota,
                lines=rev_buy_lines,
                actor=actor,
            )

        invoice.saldo_pendiente = Decimal("0.00")
        invoice.estado_pago = "anulada"

        paid_total = sum((_q2(p.monto) for p in payments), Decimal("0.00"))
        contra_pay = (
            _get_mapping(db, tenant_id, emp_id, "cobro_cliente").cuenta_haber_id
            if invoice.modo == "venta"
            else _get_mapping(db, tenant_id, emp_id, "pago_proveedor").cuenta_debe_id
        )

        if payments and paid_total > 0:
            if payload.monto_devolucion is not None:
                req_amt = _q2(payload.monto_devolucion)
                if req_amt > 0:
                    target_id = payload.cuenta_banco_id or payments[-1].cuenta_banco_id
                    ledger_id, bank_obj = _resolve_refund_bank(db, tenant_id, emp_id, target_id)
                    _record_money_refund(
                        ledger_id,
                        bank_obj,
                        contra_pay,
                        req_amt,
                        (
                            f"Devolución de dinero nota {note.numero_nota} "
                            f"({invoice.numero_factura}) · {note.contraparte_nombre}"
                        ),
                    )
                # Restaurar presupuestos proporcionalmente / en orden
                rem = req_amt
                for p in payments:
                    if rem <= 0:
                        break
                    if p.presupuesto_id is not None:
                        budget = db.get(SupplierBudget, p.presupuesto_id)
                        if budget is not None:
                            restore = min(rem, _q2(p.monto))
                            budget.monto_ejecutado = max(
                                Decimal("0.00"), _q2(budget.monto_ejecutado - restore)
                            )
                            rem = _q2(rem - restore)
            else:
                for p in payments:
                    target_id = payload.cuenta_banco_id or p.cuenta_banco_id
                    ledger_id, bank_obj = _resolve_refund_bank(db, tenant_id, emp_id, target_id)
                    _record_money_refund(
                        ledger_id,
                        bank_obj,
                        contra_pay,
                        _q2(p.monto),
                        (
                            f"Devolución de dinero nota {note.numero_nota} "
                            f"({invoice.numero_factura}) · {note.contraparte_nombre}"
                        ),
                    )
                    if p.presupuesto_id is not None:
                        budget = db.get(SupplierBudget, p.presupuesto_id)
                        if budget is not None:
                            budget.monto_ejecutado = max(
                                Decimal("0.00"), _q2(budget.monto_ejecutado - _q2(p.monto))
                            )
        elif payload.monto_devolucion is not None and _q2(payload.monto_devolucion) > 0:
            ledger_id, bank_obj = _resolve_refund_bank(
                db, tenant_id, emp_id, payload.cuenta_banco_id
            )
            _record_money_refund(
                ledger_id,
                bank_obj,
                contra_pay,
                _q2(payload.monto_devolucion),
                f"Devolución de dinero nota {note.numero_nota} · {note.contraparte_nombre}",
            )
    elif payload.monto_devolucion is not None and _q2(payload.monto_devolucion) > 0:
        ledger_id, bank_obj = _resolve_refund_bank(db, tenant_id, emp_id, payload.cuenta_banco_id)
        if note.modo == "venta":
            contra_acc_id = _get_mapping(db, tenant_id, emp_id, "venta").cuenta_haber_id
        else:
            contra_acc_id = _get_mapping(db, tenant_id, emp_id, "compra").cuenta_debe_id
        _record_money_refund(
            ledger_id,
            bank_obj,
            contra_acc_id,
            _q2(payload.monto_devolucion),
            f"Devolución de dinero nota {note.numero_nota} · {note.contraparte_nombre}",
        )

    if order is not None and order.estado != "anulada":
        order.estado = "anulada"

    return {
        "unidades_devueltas": str(returned_qty),
        "valor_inventario_devuelto": str(returned_stock_val),
        "monto_dinero_devuelto": str(total_refunded),
        "factura_anulada": invoice.numero_factura if invoice else None,
        "orden_anulada": order.codigo if order else None,
    }


def authorize_delivery_note(
    db: Session,
    tenant_id: UUID,
    note_id: UUID,
    payload: DeliveryNoteAuthorizeRequest,
    actor: Actor,
) -> DeliveryNote:
    """Autoriza una nota de entrega (rol habilitado) y rebaja el inventario en ese instante."""
    note = db.execute(
        select(DeliveryNote)
        .where(DeliveryNote.tenant_id == tenant_id, DeliveryNote.id == note_id)
        .with_for_update(of=DeliveryNote)
    ).scalar_one_or_none()
    if note is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Nota de entrega no encontrada"
        )

    actor_branch_emp = getattr(actor, "sucursal_empresa_id", None)
    if actor_branch_emp is not None and actor_branch_emp != note.empresa_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Su perfil de sucursal no está autorizado para despachos de esta empresa",
        )

    if note.estado in ("devuelta", "anulada"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No se puede autorizar una nota de entrega anulada o devuelta",
        )
    if note.autorizada or note.afecta_inventario:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La nota de entrega ya fue autorizada y el inventario ya fue actualizado",
        )

    emp_id = note.empresa_id
    ensure_defaults(db, tenant_id, emp_id)
    fecha_auth = date.today()
    total_stock_val = Decimal("0.00")
    loaded_items: list[tuple[Product, Decimal]] = []

    for raw_item in note.items or []:
        prod_id_raw = raw_item.get("producto_id")
        if not prod_id_raw:
            continue
        prod = _get_product_or_404(db, tenant_id, UUID(str(prod_id_raw)), empresa_id=emp_id)
        qty = _q3(Decimal(str(raw_item.get("cantidad", "0"))))
        if qty <= 0:
            continue
        if note.modo == "venta" and prod.stock_actual < qty:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Stock insuficiente para «{prod.nombre}» ({prod.sku}): "
                    f"disponible {prod.stock_actual}, solicitado {qty}"
                ),
            )
        loaded_items.append((prod, qty))

    for prod, qty in loaded_items:
        unit_cost = prod.costo_unitario
        val = _q2(qty * unit_cost)
        total_stock_val += val
        if note.modo == "venta":
            prod.stock_actual = _q3(prod.stock_actual - qty)
            mov_tipo = "salida_venta"
        else:
            prod.stock_actual = _q3(prod.stock_actual + qty)
            mov_tipo = "entrada_compra"
        db.add(
            InventoryMovement(
                tenant_id=tenant_id,
                empresa_id=emp_id,
                producto_id=prod.id,
                tipo=mov_tipo,
                cantidad=qty,
                costo_unitario=unit_cost,
                valor_total=val,
                stock_resultante=prod.stock_actual,
                referencia_tipo="nota_entrega",
                referencia_id=note.id,
                referencia_codigo=note.numero_nota,
                notas=f"Despacho autorizado {note.numero_nota} · {note.contraparte_nombre}",
                creado_por=actor.id,
            )
        )

    if total_stock_val > 0:
        if note.modo == "venta" and note.factura_id is not None:
            mapping_cogs = _get_mapping(db, tenant_id, emp_id, "costo_venta")
            _post_journal(
                db,
                tenant_id=tenant_id,
                empresa_id=emp_id,
                fecha=fecha_auth,
                proceso="costo_venta",
                descripcion=(
                    f"Costo de venta y rebaja de inventario por autorización · {note.numero_nota}"
                ),
                referencia_tipo="nota_entrega",
                referencia_id=note.id,
                referencia_codigo=note.numero_nota,
                lines=[
                    (
                        mapping_cogs.cuenta_debe_id,
                        f"Costo de ventas {note.numero_nota}",
                        total_stock_val,
                        Decimal("0.00"),
                    ),
                    (
                        mapping_cogs.cuenta_haber_id,
                        f"Salida de inventario {note.numero_nota}",
                        Decimal("0.00"),
                        total_stock_val,
                    ),
                ],
                actor=actor,
            )
        else:
            mapping_inv = _get_mapping(db, tenant_id, emp_id, "ajuste_inventario")
            entry_lines = (
                [
                    (
                        mapping_inv.cuenta_haber_id,
                        f"Despacho autorizado {note.numero_nota}",
                        total_stock_val,
                        Decimal("0.00"),
                    ),
                    (
                        mapping_inv.cuenta_debe_id,
                        f"Salida inventario {note.numero_nota}",
                        Decimal("0.00"),
                        total_stock_val,
                    ),
                ]
                if note.modo == "venta"
                else [
                    (
                        mapping_inv.cuenta_debe_id,
                        f"Recepción autorizada {note.numero_nota}",
                        total_stock_val,
                        Decimal("0.00"),
                    ),
                    (
                        mapping_inv.cuenta_haber_id,
                        f"Contrapartida {note.numero_nota}",
                        Decimal("0.00"),
                        total_stock_val,
                    ),
                ]
            )
            _post_journal(
                db,
                tenant_id=tenant_id,
                empresa_id=emp_id,
                fecha=fecha_auth,
                proceso="nota_entrega",
                descripcion=f"Rebaja de inventario por autorización de nota {note.numero_nota}",
                referencia_tipo="nota_entrega",
                referencia_id=note.id,
                referencia_codigo=note.numero_nota,
                lines=entry_lines,
                actor=actor,
            )

    note.autorizada = True
    note.autorizado_por = actor.id
    note.autorizado_por_nombre = getattr(actor, "full_name", "") or getattr(actor, "email", "")
    note.autorizado_at = datetime.now(UTC)
    note.afecta_inventario = True
    if note.estado == "pendiente":
        note.estado = "en_transito"
    if payload.transportista is not None:
        note.transportista = payload.transportista.strip()
    if payload.observaciones is not None and payload.observaciones.strip():
        base_obs = (note.observaciones or "").strip()
        extra = payload.observaciones.strip()
        note.observaciones = f"{base_obs} | Autorización: {extra}" if base_obs else extra

    audit.record_by(
        db,
        actor,
        "tesoreria.nota_entrega_autorizada",
        "nota_entrega",
        entidad_id=note.id,
        caso_id=note.caso_id,
        descripcion=(
            f"Autorizó nota de entrega {note.numero_nota} y rebajó inventario "
            f"({len(loaded_items)} ítem(s))"
        ),
        detalles={
            "autorizado_por": note.autorizado_por_nombre,
            "valor_inventario": str(total_stock_val),
            "estado": note.estado,
        },
    )
    db.commit()
    db.refresh(note)
    return note


def update_delivery_note(
    db: Session, tenant_id: UUID, note_id: UUID, payload: DeliveryNoteUpdate, actor: Actor
) -> DeliveryNote:
    note = db.execute(
        select(DeliveryNote)
        .where(DeliveryNote.tenant_id == tenant_id, DeliveryNote.id == note_id)
        .with_for_update(of=DeliveryNote)
    ).scalar_one_or_none()
    if note is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Nota de entrega no encontrada"
        )

    prev_estado = note.estado
    if payload.estado is not None:
        if prev_estado == "devuelta" and payload.estado != "devuelta":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Una nota de entrega ya marcada como devuelta no puede cambiar de estado",
            )
        if prev_estado == "anulada" and payload.estado == "devuelta":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No se puede registrar una devolución sobre una nota anulada",
            )
        if (
            note.requiere_autorizacion
            and not note.autorizada
            and payload.estado in ("en_transito", "entregada")
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    "La nota de entrega debe ser autorizada por un rol habilitado "
                    "antes de despachar o confirmar la entrega"
                ),
            )

    return_details: dict[str, Any] | None = None
    if payload.estado == "devuelta" and prev_estado != "devuelta":
        return_details = _process_delivery_note_return(
            db, tenant_id=tenant_id, note=note, payload=payload, actor=actor
        )
        note.estado = "devuelta"
        motivo = (payload.motivo_devolucion or "").strip()
        if motivo:
            raw_obs = (
                payload.observaciones if payload.observaciones is not None else note.observaciones
            )
            base_obs = (raw_obs or "").strip()
            note.observaciones = (
                f"{base_obs} | Devolución: {motivo}" if base_obs else f"Devolución: {motivo}"
            )
    elif payload.estado is not None:
        # Confirmar entrega ("entregada") u otros cambios NO afectan inventario
        note.estado = payload.estado
        if payload.estado == "entregada" and note.fecha_entrega is None:
            note.fecha_entrega = payload.fecha_entrega or date.today()

    if payload.direccion_entrega is not None:
        note.direccion_entrega = payload.direccion_entrega.strip()
    if payload.transportista is not None:
        note.transportista = payload.transportista.strip()
    if payload.recibido_por is not None:
        note.recibido_por = payload.recibido_por.strip()
    if payload.fecha_entrega is not None:
        note.fecha_entrega = payload.fecha_entrega
    has_return_reason = payload.estado == "devuelta" and bool(
        (payload.motivo_devolucion or "").strip()
    )
    if payload.observaciones is not None and not has_return_reason:
        note.observaciones = payload.observaciones.strip() or None

    if return_details is not None:
        audit.record_by(
            db,
            actor,
            "tesoreria.nota_entrega_devuelta",
            "nota_entrega",
            entidad_id=note.id,
            caso_id=note.caso_id,
            descripcion=(
                f"Marcó devolución en nota {note.numero_nota} · "
                f"reintegró {return_details['unidades_devueltas']} ud. al inventario"
                + (
                    f" y devolvió {return_details['monto_dinero_devuelto']}"
                    if Decimal(return_details["monto_dinero_devuelto"]) > 0
                    else ""
                )
            ),
            detalles=return_details,
        )
    else:
        audit.record_by(
            db,
            actor,
            "tesoreria.nota_entrega_actualizada",
            "nota_entrega",
            entidad_id=note.id,
            caso_id=note.caso_id,
            descripcion=f"Actualizó nota de entrega {note.numero_nota} → {note.estado}",
        )
    db.commit()
    db.refresh(note)
    return note


# --- Notificaciones automáticas por correo desde Workflows -------------------
def _case_email(db: Session, tenant_id: UUID, caso_id: UUID | None) -> str | None:
    if caso_id is None:
        return None
    from app.modules.workflows.email_service import extract_case_email

    case = db.execute(
        select(Case).where(Case.tenant_id == tenant_id, Case.id == caso_id)
    ).scalar_one_or_none()
    return extract_case_email(case.datos if case else None)


def _format_items_summary(items: list[dict[str, Any]]) -> str:
    if not items:
        return "Sin detalle de ítems"
    parts = [
        f"{it.get('cantidad', 1)}x {it.get('nombre') or it.get('descripcion') or 'Ítem'}"
        for it in items[:6]
    ]
    if len(items) > 6:
        parts.append(f"(+{len(items) - 6} más)")
    return ", ".join(parts)


def _dispatch_order_email(
    db: Session, tenant_id: UUID, company: TreasuryCompany, order: TreasuryOrder
) -> None:
    from app.modules.workflows.email_service import (
        dispatch_treasury_email,
        has_active_treasury_email_rule,
    )

    proceso = "orden_compra" if order.modo == "compra" else "orden_venta"
    if not has_active_treasury_email_rule(db, tenant_id, proceso):
        return
    dispatch_treasury_email(
        db,
        tenant_id,
        proceso=proceso,
        referencia_codigo=order.codigo,
        contraparte_email=_case_email(db, tenant_id, order.caso_id),
        variables={
            "empresa": company.nombre,
            "empresa_rif": company.rif,
            "contraparte": order.contraparte_nombre,
            "contraparte_rif": order.contraparte_rif,
            "codigo": order.codigo,
            "fecha": order.fecha_emision.isoformat(),
            "vencimiento": (
                order.fecha_vencimiento.isoformat() if order.fecha_vencimiento else "—"
            ),
            "moneda": order.moneda,
            "total": f"{order.total:,.2f}",
            "estado": order.estado,
            "items_resumen": _format_items_summary(order.items),
        },
    )


def _dispatch_invoice_email(
    db: Session, tenant_id: UUID, company: TreasuryCompany, invoice: FiscalInvoice
) -> None:
    from app.modules.workflows.email_service import (
        dispatch_treasury_email,
        has_active_treasury_email_rule,
    )

    proceso = "factura_compra" if invoice.modo == "compra" else "factura_venta"
    if not has_active_treasury_email_rule(db, tenant_id, proceso):
        return
    contraparte = invoice.emisor_nombre if invoice.modo == "compra" else invoice.receptor_nombre
    contraparte_rif = invoice.emisor_rif if invoice.modo == "compra" else invoice.receptor_rif
    pdf_bytes = render_fiscal_invoice_pdf(invoice)
    safe_num = re.sub(r"[^A-Za-z0-9_-]+", "_", invoice.numero_factura)
    dispatch_treasury_email(
        db,
        tenant_id,
        proceso=proceso,
        referencia_codigo=invoice.numero_factura,
        contraparte_email=_case_email(db, tenant_id, invoice.caso_id),
        attachment=(f"Factura_{safe_num}.pdf", pdf_bytes, "application/pdf"),
        variables={
            "empresa": company.nombre,
            "empresa_rif": company.rif,
            "contraparte": contraparte,
            "contraparte_rif": contraparte_rif,
            "codigo": invoice.numero_factura,
            "referencia": invoice.numero_control or "—",
            "fecha": invoice.fecha_emision.isoformat(),
            "vencimiento": (
                invoice.fecha_vencimiento.isoformat() if invoice.fecha_vencimiento else "—"
            ),
            "moneda": invoice.moneda,
            "total": f"{invoice.total:,.2f}",
            "estado": invoice.estado_pago,
            "items_resumen": _format_items_summary(invoice.items),
        },
    )


def _dispatch_delivery_note_email(
    db: Session,
    tenant_id: UUID,
    company: TreasuryCompany,
    note: DeliveryNote,
    cfg: FiscalConfig,
) -> None:
    from app.modules.workflows.email_service import (
        dispatch_treasury_email,
        has_active_treasury_email_rule,
    )

    if not has_active_treasury_email_rule(db, tenant_id, "nota_entrega"):
        return
    pdf_bytes = render_delivery_note_pdf(note, cfg)
    safe_num = re.sub(r"[^A-Za-z0-9_-]+", "_", note.numero_nota)
    dispatch_treasury_email(
        db,
        tenant_id,
        proceso="nota_entrega",
        referencia_codigo=note.numero_nota,
        contraparte_email=_case_email(db, tenant_id, note.caso_id),
        attachment=(f"Nota_Entrega_{safe_num}.pdf", pdf_bytes, "application/pdf"),
        variables={
            "empresa": company.nombre,
            "empresa_rif": company.rif,
            "contraparte": note.contraparte_nombre,
            "contraparte_rif": note.contraparte_rif,
            "codigo": note.numero_nota,
            "fecha": note.fecha_emision.isoformat(),
            "vencimiento": note.fecha_entrega.isoformat() if note.fecha_entrega else "—",
            "estado": note.estado,
            "direccion_entrega": note.direccion_entrega or "—",
            "items_resumen": _format_items_summary(note.items),
        },
    )


def _dispatch_payment_email(
    db: Session,
    tenant_id: UUID,
    company: TreasuryCompany,
    payment: PaymentRecord,
    invoice: FiscalInvoice,
) -> None:
    from app.modules.workflows.email_service import (
        dispatch_treasury_email,
        has_active_treasury_email_rule,
        parse_email_list,
    )

    if not has_active_treasury_email_rule(db, tenant_id, "pago_proveedor"):
        return
    email_to = _case_email(db, tenant_id, invoice.caso_id)
    if not email_to and payment.proveedor_datos:
        found = parse_email_list(payment.proveedor_datos)
        if found:
            email_to = found[0]
    fallback_bank = payment.cuenta_banco.nombre if payment.cuenta_banco else ""
    banco_lbl = payment.banco_nombre or fallback_bank
    dispatch_treasury_email(
        db,
        tenant_id,
        proceso="pago_proveedor",
        referencia_codigo=payment.referencia or invoice.numero_factura,
        contraparte_email=email_to,
        variables={
            "empresa": company.nombre,
            "empresa_rif": company.rif,
            "contraparte": payment.proveedor_nombre or invoice.emisor_nombre,
            "contraparte_rif": payment.proveedor_rif or invoice.emisor_rif,
            "codigo": invoice.numero_factura,
            "fecha": payment.fecha_pago.isoformat(),
            "moneda": invoice.moneda,
            "total": f"{payment.monto:,.2f}",
            "metodo": payment.metodo,
            "banco": banco_lbl,
            "referencia": payment.referencia or "—",
            "estado": invoice.estado_pago,
        },
    )


# --- Punto de Venta (POS / Caja) para Sucursales y Tiendas -------------------
def _extract_case_str(datos: dict[str, Any] | None, keys: tuple[str, ...]) -> str:
    if not isinstance(datos, dict):
        return ""
    for k in keys:
        val = datos.get(k)
        if isinstance(val, str) and val.strip():
            return val.strip()
    return ""


def create_pos_sale(
    db: Session,
    tenant_id: UUID,
    payload: PosCheckoutRequest,
    actor: Actor,
    *,
    empresa_id: UUID | None = None,
) -> dict[str, Any]:
    """Ejecuta una venta POS desde caja: rebaja stock, factura, abre CxC y cobra si aplica."""
    actor_branch_id: UUID | None = getattr(actor, "sucursal_id", None)
    branch: Branch | None = None
    warehouse: Warehouse | None = None

    if actor_branch_id is not None:
        branch = db.execute(
            select(Branch).where(Branch.tenant_id == tenant_id, Branch.id == actor_branch_id)
        ).unique().scalar_one_or_none()
        if branch is None or not branch.activa:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="La sucursal o tienda asignada a tu usuario no está activa",
            )
        company = ensure_defaults(db, tenant_id, branch.empresa_id)
        emp_id = company.id
        if branch.almacen_id is not None:
            warehouse = _resolve_warehouse(db, tenant_id, emp_id, branch.almacen_id)
        elif payload.almacen_id is not None:
            warehouse = _resolve_warehouse(db, tenant_id, emp_id, payload.almacen_id)
    elif payload.sucursal_id is not None:
        branch = db.execute(
            select(Branch).where(
                Branch.tenant_id == tenant_id, Branch.id == payload.sucursal_id
            )
        ).unique().scalar_one_or_none()
        if branch is None or not branch.activa:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Sucursal o tienda no encontrada o inactiva",
            )
        company = ensure_defaults(db, tenant_id, branch.empresa_id)
        emp_id = company.id
        if payload.almacen_id is not None:
            warehouse = _resolve_warehouse(db, tenant_id, emp_id, payload.almacen_id)
        elif branch.almacen_id is not None:
            warehouse = _resolve_warehouse(db, tenant_id, emp_id, branch.almacen_id)
    else:
        company = ensure_defaults(db, tenant_id, empresa_id)
        emp_id = company.id
        if payload.almacen_id is not None:
            warehouse = _resolve_warehouse(db, tenant_id, emp_id, payload.almacen_id)

    # Resolver cliente registrado en el sistema (Casos y expedientes)
    case_obj: Case | None = None
    if payload.caso_id is not None:
        case_obj = db.execute(
            select(Case).where(Case.tenant_id == tenant_id, Case.id == payload.caso_id)
        ).scalar_one_or_none()
        if case_obj is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Cliente / expediente no encontrado",
            )

    contraparte_nombre = (payload.contraparte_nombre or "").strip() or (
        case_obj.nombre if case_obj else ""
    )
    if len(contraparte_nombre) < 2:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Seleccione un cliente registrado o indique el nombre del cliente",
        )
    contraparte_rif = payload.contraparte_rif.strip() or _extract_case_str(
        case_obj.datos if case_obj else None,
        ("rif", "RIF", "cedula", "identificacion", "documento"),
    )
    direccion_entrega = payload.direccion_entrega.strip() or _extract_case_str(
        case_obj.datos if case_obj else None,
        ("direccion", "direccion_fiscal", "domicilio"),
    )

    cfg = db.execute(
        select(FiscalConfig).where(
            FiscalConfig.tenant_id == tenant_id, FiscalConfig.empresa_id == emp_id
        )
    ).scalar_one()
    iva_rate = cfg.alicuota_iva / Decimal("100")

    # Bloquear productos, validar almacén/sucursal y stock acumulado
    locked_products: dict[UUID, Product] = {}
    requested_qty_by_prod: dict[UUID, Decimal] = {}
    items_data: list[dict[str, Any]] = []
    stock_deductions: list[tuple[Product, Decimal, Decimal]] = []
    subtotal_gravado = Decimal("0.00")
    subtotal_exento = Decimal("0.00")
    monto_iva = Decimal("0.00")

    for row in payload.items:
        prod = locked_products.get(row.producto_id)
        if prod is None:
            prod = db.execute(
                select(Product)
                .where(
                    Product.tenant_id == tenant_id,
                    Product.empresa_id == emp_id,
                    Product.id == row.producto_id,
                )
                .with_for_update(of=Product)
            ).scalar_one_or_none()
            if prod is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Producto no encontrado en el inventario de esta empresa",
                )
            if not prod.activo:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"El producto «{prod.nombre}» está inactivo",
                )
            if warehouse is not None and prod.almacen_id != warehouse.id:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=(
                        f"El producto «{prod.nombre}» no pertenece al almacén "
                        f"«{warehouse.nombre}»"
                    ),
                )
            locked_products[row.producto_id] = prod

        qty = _q3(row.cantidad)
        cum_qty = _q3(requested_qty_by_prod.get(prod.id, Decimal("0")) + qty)
        if prod.stock_actual < cum_qty:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Stock insuficiente para «{prod.nombre}» ({prod.sku}): "
                    f"disponible {prod.stock_actual}, solicitado {cum_qty}"
                ),
            )
        requested_qty_by_prod[prod.id] = cum_qty

        unit_price = (
            _q2(row.precio_unitario) if row.precio_unitario is not None else prod.precio_venta
        )
        applies_iva = prod.aplica_iva if row.aplica_iva is None else row.aplica_iva
        line_sub = _q2(qty * unit_price)
        line_iva = _q2(line_sub * iva_rate) if applies_iva else Decimal("0.00")
        line_total = _q2(line_sub + line_iva)
        if applies_iva:
            subtotal_gravado += line_sub
        else:
            subtotal_exento += line_sub
        monto_iva += line_iva
        stock_deductions.append((prod, qty, prod.costo_unitario))
        items_data.append(
            {
                "producto_id": str(prod.id),
                "sku": prod.sku,
                "nombre": prod.nombre,
                "unidad": prod.unidad,
                "cantidad": str(qty),
                "precio_unitario": str(unit_price),
                "costo_unitario": str(prod.costo_unitario),
                "aplica_iva": applies_iva,
                "subtotal": str(line_sub),
                "iva": str(line_iva),
                "total": str(line_total),
            }
        )

    total = _q2(subtotal_gravado + subtotal_exento + monto_iva)
    condicion_pago, cantidad_cuotas, pct_inicial, monto_inicial = _normalize_payment_terms(
        modo="venta",
        condicion_pago=payload.condicion_pago,
        cantidad_cuotas=payload.cantidad_cuotas,
        porcentaje_pago_inicial=payload.porcentaje_pago_inicial,
        total=total,
    )

    emision = payload.fecha_emision or date.today()
    codigo = _next_order_code(db, tenant_id, emp_id, "venta")
    branch_label = f"{branch.codigo} · {branch.nombre}" if branch else None
    wh_label = f"{warehouse.codigo} · {warehouse.nombre}" if warehouse else None

    campos_dinamicos: dict[str, Any] = {
        "Canal": "POS / Caja",
        "Condición": (
            "Cashea"
            if condicion_pago == "cashea"
            else ("Crédito" if condicion_pago == "credito" else "Contado")
        ),
    }
    if branch_label:
        campos_dinamicos["Sucursal / Tienda"] = branch_label
    if wh_label:
        campos_dinamicos["Almacén"] = wh_label

    notas_parts = ["Venta POS"]
    if branch_label:
        notas_parts.append(f"Sucursal: {branch_label}")
    if wh_label:
        notas_parts.append(f"Almacén: {wh_label}")
    if (payload.notas or "").strip():
        notas_parts.append((payload.notas or "").strip())

    order = TreasuryOrder(
        tenant_id=tenant_id,
        empresa_id=emp_id,
        modo="venta",
        codigo=codigo,
        caso_id=case_obj.id if case_obj else None,
        contraparte_nombre=contraparte_nombre,
        contraparte_rif=contraparte_rif,
        fecha_emision=emision,
        fecha_vencimiento=payload.fecha_vencimiento,
        estado="pendiente",
        moneda=cfg.moneda_defecto or company.moneda,
        subtotal=_q2(subtotal_gravado + subtotal_exento),
        monto_exento=_q2(subtotal_exento),
        monto_iva=_q2(monto_iva),
        total=total,
        condicion_pago=condicion_pago,
        cantidad_cuotas=cantidad_cuotas,
        porcentaje_pago_inicial=pct_inicial,
        monto_pago_inicial=monto_inicial,
        items=items_data,
        notas=" · ".join(notas_parts),
        creado_por=actor.id,
    )
    db.add(order)
    db.flush()

    # Emitir factura fiscal + asiento de venta (CxC) + archivo en expediente del cliente
    invoice = _invoice_order_in_tx(
        db,
        tenant_id=tenant_id,
        order=order,
        req=OrderInvoiceRequest(
            fecha_emision=emision,
            fecha_vencimiento=payload.fecha_vencimiento,
            receptor_direccion=direccion_entrega,
            campos_dinamicos=campos_dinamicos,
        ),
        actor=actor,
    )

    # Rebajar inventario directamente desde POS + asiento de costo de ventas
    total_cogs = Decimal("0.00")
    pos_origin = f" ({branch.nombre})" if branch else ""
    for prod, qty, unit_cost in stock_deductions:
        prod.stock_actual = _q3(prod.stock_actual - qty)
        cost_val = _q2(qty * unit_cost)
        total_cogs = _q2(total_cogs + cost_val)
        db.add(
            InventoryMovement(
                tenant_id=tenant_id,
                empresa_id=emp_id,
                producto_id=prod.id,
                tipo="salida_venta",
                cantidad=qty,
                costo_unitario=unit_cost,
                valor_total=cost_val,
                stock_resultante=prod.stock_actual,
                referencia_tipo="pos",
                referencia_id=invoice.id,
                referencia_codigo=invoice.numero_factura,
                notas=f"Venta POS{pos_origin} · {contraparte_nombre}",
                creado_por=actor.id,
            )
        )

    if total_cogs > 0:
        mapping_cogs = _get_mapping(db, tenant_id, emp_id, "costo_venta")
        _post_journal(
            db,
            tenant_id=tenant_id,
            empresa_id=emp_id,
            fecha=emision,
            proceso="costo_venta",
            descripcion=f"Costo de ventas POS {invoice.numero_factura} · {contraparte_nombre}",
            referencia_tipo="pos",
            referencia_id=invoice.id,
            referencia_codigo=invoice.numero_factura,
            lines=[
                (
                    mapping_cogs.cuenta_debe_id,
                    f"Costo venta POS {invoice.numero_factura}",
                    total_cogs,
                    Decimal("0.00"),
                ),
                (
                    mapping_cogs.cuenta_haber_id,
                    f"Salida inventario POS {invoice.numero_factura}",
                    Decimal("0.00"),
                    total_cogs,
                ),
            ],
            actor=actor,
        )

    # Cobro inmediato en caja: Contado (100%) o Pago inicial (Cashea / Crédito)
    collect_amount = Decimal("0.00")
    if condicion_pago == "contado":
        collect_amount = total
    elif payload.cobrar_inicial_ahora and monto_inicial > Decimal("0.00"):
        collect_amount = monto_inicial

    payment_obj: PaymentRecord | None = None
    if collect_amount > Decimal("0.00"):
        ledger_acc_id, bank_obj = _resolve_refund_bank(
            db, tenant_id, emp_id, payload.cuenta_banco_id
        )
        bank_acc = _get_account_or_404(db, tenant_id, ledger_acc_id, empresa_id=emp_id)
        mapping_cobro = _get_mapping(db, tenant_id, emp_id, "cobro_cliente")
        ref = payload.referencia.strip() or invoice.numero_factura
        pay_entry = _post_journal(
            db,
            tenant_id=tenant_id,
            empresa_id=emp_id,
            fecha=emision,
            proceso="cobro_cliente",
            descripcion=f"Cobro POS {contraparte_nombre} · {invoice.numero_factura}",
            referencia_tipo="pago",
            referencia_id=invoice.id,
            referencia_codigo=ref,
            lines=[
                (
                    bank_acc.id,
                    f"Ingreso POS {bank_acc.nombre} · ref. {ref}",
                    collect_amount,
                    Decimal("0.00"),
                ),
                (
                    mapping_cobro.cuenta_haber_id,
                    f"Cobro POS {contraparte_nombre} · {invoice.numero_factura}",
                    Decimal("0.00"),
                    collect_amount,
                ),
            ],
            actor=actor,
        )
        pay_notes = (
            f"Pago inicial {pct_inicial}% ({condicion_pago}) · POS"
            if condicion_pago in ("credito", "cashea")
            else "Cobro al contado · POS"
        )
        payment_obj = PaymentRecord(
            tenant_id=tenant_id,
            empresa_id=emp_id,
            tipo="cobro_cliente",
            factura_id=invoice.id,
            cuenta_banco_id=bank_acc.id,
            cuota_numero=0 if condicion_pago in ("credito", "cashea") else None,
            fecha_pago=emision,
            monto=collect_amount,
            metodo=payload.metodo_pago,
            referencia=payload.referencia.strip(),
            banco_nombre=bank_obj.banco_nombre if bank_obj else bank_acc.nombre,
            proveedor_nombre=contraparte_nombre,
            proveedor_rif=contraparte_rif,
            notas=pay_notes,
            asiento_id=pay_entry.id,
            creado_por=actor.id,
        )
        db.add(payment_obj)
        invoice.saldo_pendiente = _q2(invoice.saldo_pendiente - collect_amount)
        invoice.estado_pago = (
            "pagada" if invoice.saldo_pendiente == Decimal("0.00") else "parcial"
        )
        db.flush()

    audit.record_by(
        db,
        actor,
        "tesoreria.venta_pos",
        "factura",
        entidad_id=invoice.id,
        caso_id=invoice.caso_id,
        descripcion=(
            f"Venta POS {invoice.numero_factura} ({condicion_pago}) · "
            f"{contraparte_nombre} · {invoice.total} {invoice.moneda}"
        ),
        detalles={
            "orden_codigo": order.codigo,
            "sucursal": branch_label,
            "almacen": wh_label,
            "condicion_pago": condicion_pago,
            "metodo_pago": payload.metodo_pago,
            "cobrado_en_caja": str(collect_amount),
            "saldo_cxc": str(invoice.saldo_pendiente),
            "items": len(items_data),
        },
    )
    db.commit()
    db.refresh(order)
    db.refresh(invoice)
    if payment_obj is not None:
        db.refresh(payment_obj)
    _dispatch_invoice_email(db, tenant_id, company, invoice)

    return {
        "order": order,
        "invoice": invoice,
        "payment": _serialize_payment(payment_obj) if payment_obj is not None else None,
        "sucursal_id": branch.id if branch else None,
        "sucursal_nombre": branch.nombre if branch else None,
        "almacen_id": warehouse.id if warehouse else None,
        "almacen_nombre": warehouse.nombre if warehouse else None,
        "stock_rebajado": True,
    }


def list_pos_customers(
    db: Session, tenant_id: UUID, *, q: str | None = None, limit: int = 300
) -> list[dict[str, Any]]:
    """Clientes registrados (Casos y expedientes) disponibles para vender desde POS / Caja."""
    stmt = select(Case).where(Case.tenant_id == tenant_id, Case.activa.is_(True))
    term = (q or "").strip()
    if term:
        like = f"%{term}%"
        stmt = stmt.where(or_(Case.nombre.ilike(like), Case.codigo.ilike(like)))
    rows = db.execute(stmt.order_by(Case.nombre.asc()).limit(limit)).unique().scalars().all()
    rif_keys = ("rif", "RIF", "cedula", "identificacion", "documento")
    dir_keys = ("direccion", "direccion_fiscal", "domicilio")
    return [
        {
            "id": c.id,
            "codigo": c.codigo,
            "nombre": c.nombre,
            "rif": _extract_case_str(c.datos, rif_keys),
            "direccion": _extract_case_str(c.datos, dir_keys),
            "definicion_nombre": c.definicion_nombre,
        }
        for c in rows
    ]


def list_pos_payment_accounts(
    db: Session, tenant_id: UUID, *, empresa_id: UUID | None = None
) -> dict[str, list[dict[str, Any]]]:
    """Opciones mínimas de bancos/cajas para el selector de cobro del POS (sin saldos contables)."""
    emp_id = ensure_defaults_for_read(db, tenant_id, empresa_id).id
    bank_rows = (
        db.execute(
            select(BankAccount)
            .where(
                BankAccount.tenant_id == tenant_id,
                BankAccount.empresa_id == emp_id,
                BankAccount.activa.is_(True),
            )
            .order_by(BankAccount.banco_nombre.asc())
        )
        .scalars()
        .all()
    )
    cash_rows = (
        db.execute(
            select(Account)
            .where(
                Account.tenant_id == tenant_id,
                Account.empresa_id == emp_id,
                Account.activa.is_(True),
                or_(
                    Account.es_banco_caja.is_(True),
                    Account.codigo.like("1.1.01%"),
                    Account.codigo.like("1.1.02%"),
                ),
            )
            .order_by(Account.codigo.asc())
        )
        .scalars()
        .all()
    )
    return {
        "banks": [
            {
                "id": b.id,
                "cuenta_contable_id": b.cuenta_contable_id,
                "banco_nombre": b.banco_nombre,
                "numero_cuenta": b.numero_cuenta or "",
                "moneda": b.moneda or "VES",
                "activa": b.activa,
            }
            for b in bank_rows
        ],
        "cash_accounts": [
            {
                "id": a.id,
                "codigo": a.codigo,
                "nombre": a.nombre,
                "es_banco_caja": bool(a.es_banco_caja),
                "activa": a.activa,
            }
            for a in cash_rows
        ],
    }
