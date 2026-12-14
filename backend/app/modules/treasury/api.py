"""Endpoints REST del módulo de Pagos y tesorería."""

from __future__ import annotations

from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.deps import CurrentUser, get_db, require_any_permission, require_permission
from app.modules.rbac.service import has_permission
from app.modules.treasury import export_service, service
from app.modules.treasury.models import (
    DeliveryNote,
    FiscalConfig,
    FiscalInvoice,
    Product,
    TreasuryCompany,
    TreasuryOrder,
)
from app.modules.treasury.schemas import (
    AccountCreate,
    AccountingMappingRead,
    AccountingMappingUpsert,
    AccountRead,
    AccountUpdate,
    BankAccountCreate,
    BankAccountRead,
    BankAccountUpdate,
    BankMovementCreate,
    BankMovementRead,
    BranchCreate,
    BranchRead,
    BranchUpdate,
    CompanyCreate,
    CompanyRead,
    CompanyUpdate,
    DeliveryNoteAuthorizeRequest,
    DeliveryNoteCreate,
    DeliveryNoteRead,
    DeliveryNoteUpdate,
    FiscalConfigRead,
    FiscalConfigUpdate,
    InventoryMovementRead,
    InvoiceRead,
    JournalEntryRead,
    ManualJournalCreate,
    OrderCreate,
    OrderInvoiceRequest,
    OrderRead,
    PaymentCreate,
    PaymentRead,
    PosCheckoutRequest,
    PosCheckoutResponse,
    PosCustomerRead,
    PosPaymentAccountsRead,
    ProductCreate,
    ProductRead,
    ProductUpdate,
    StockAdjustCreate,
    SupplierBudgetCreate,
    SupplierBudgetRead,
    SupplierBudgetUpdate,
    TreasurySummary,
    WarehouseCreate,
    WarehouseRead,
    WarehouseUpdate,
)

router = APIRouter(prefix="/treasury", tags=["treasury"])

# Lecturas que necesita el POS / Caja: disponibles con Pagos (leer) o POS (leer).
_POS_OR_PAGOS_READ = require_any_permission(("pagos", "leer"), ("pos", "leer"))


def _resolve_pos_company_scope(
    db: Session,
    current: CurrentUser,
    empresa_id: UUID | None,
    *,
    all_companies: bool = False,
    bypass_modules: tuple[str, ...] = ("pagos",),
) -> tuple[UUID | None, bool, bool]:
    """Restringe consultas POS de un usuario de sucursal a su empresa asignada.

    Devuelve ``(empresa_id_efectivo, all_companies_efectivo, restringido_a_sucursal)``.
    """
    if current.is_super_admin or current.sucursal_empresa_id is None:
        return empresa_id, all_companies, False
    if any(has_permission(db, current.role_ids, mod, "leer") for mod in bypass_modules):
        return empresa_id, all_companies, False
    if all_companies or (empresa_id is not None and empresa_id != current.sucursal_empresa_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Tu perfil de sucursal solo puede consultar la empresa asignada.",
        )
    return current.sucursal_empresa_id, False, True


# --- Resumen KPI -------------------------------------------------------------
@router.get("/summary", response_model=TreasurySummary)
def summary(
    empresa_id: UUID | None = Query(default=None),
    current: CurrentUser = Depends(require_permission("pagos", "leer")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return service.get_summary(db, current.tenant_id, empresa_id=empresa_id)


@router.get("/export")
def export_treasury_data(
    section: export_service.ExportSection = Query(default="resumen"),
    fmt: Literal["xlsx", "pdf"] = Query(default="xlsx", alias="format"),
    empresa_id: UUID | None = Query(default=None),
    modo: Literal["compra", "venta"] | None = Query(default=None),
    current: CurrentUser = Depends(require_permission("pagos", "leer")),
    db: Session = Depends(get_db),
) -> Response:
    data, mime, filename = export_service.export_treasury(
        db,
        current.tenant_id,
        current,
        section=section,
        fmt=fmt,
        empresa_id=empresa_id,
        modo=modo,
    )
    return Response(
        content=data,
        media_type=mime,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# --- Plan de cuentas ---------------------------------------------------------
@router.get("/accounts", response_model=list[AccountRead])
def list_accounts(
    empresa_id: UUID | None = Query(default=None),
    current: CurrentUser = Depends(require_permission("pagos", "leer")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    return service.list_accounts_with_balances(db, current.tenant_id, empresa_id=empresa_id)


@router.post("/accounts", response_model=AccountRead, status_code=status.HTTP_201_CREATED)
def create_account(
    payload: AccountCreate,
    empresa_id: UUID | None = Query(default=None),
    current: CurrentUser = Depends(require_permission("pagos", "crear")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return service.create_account(db, current.tenant_id, payload, current, empresa_id=empresa_id)


@router.patch("/accounts/{account_id}", response_model=AccountRead)
def update_account(
    account_id: UUID,
    payload: AccountUpdate,
    current: CurrentUser = Depends(require_permission("pagos", "editar")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return service.update_account(db, current.tenant_id, account_id, payload, current)


# --- Mapeo contable ----------------------------------------------------------
@router.get("/mappings", response_model=list[AccountingMappingRead])
def list_mappings(
    empresa_id: UUID | None = Query(default=None),
    current: CurrentUser = Depends(require_permission("pagos", "leer")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    return service.list_mappings(db, current.tenant_id, empresa_id=empresa_id)


@router.put("/mappings", response_model=AccountingMappingRead)
def upsert_mapping(
    payload: AccountingMappingUpsert,
    empresa_id: UUID | None = Query(default=None),
    current: CurrentUser = Depends(require_permission("pagos", "editar")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return service.upsert_mapping(db, current.tenant_id, payload, current, empresa_id=empresa_id)


# --- Configuración fiscal dinámica -------------------------------------------
@router.get("/fiscal-config", response_model=FiscalConfigRead)
def get_fiscal_config(
    empresa_id: UUID | None = Query(default=None),
    current: CurrentUser = Depends(_POS_OR_PAGOS_READ),
    db: Session = Depends(get_db),
) -> FiscalConfig:
    eff_empresa, _, _ = _resolve_pos_company_scope(db, current, empresa_id)
    return service.get_fiscal_config(db, current.tenant_id, empresa_id=eff_empresa)


@router.put("/fiscal-config", response_model=FiscalConfigRead)
def update_fiscal_config(
    payload: FiscalConfigUpdate,
    empresa_id: UUID | None = Query(default=None),
    current: CurrentUser = Depends(require_permission("pagos", "editar")),
    db: Session = Depends(get_db),
) -> FiscalConfig:
    return service.update_fiscal_config(
        db, current.tenant_id, payload, current, empresa_id=empresa_id
    )


# --- Almacenes ---------------------------------------------------------------
@router.get("/warehouses", response_model=list[WarehouseRead])
def list_warehouses(
    empresa_id: UUID | None = Query(default=None),
    all_companies: bool = Query(default=False),
    current: CurrentUser = Depends(
        require_any_permission(("pagos", "leer"), ("sucursales", "leer"), ("pos", "leer"))
    ),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    eff_empresa, eff_all, _ = _resolve_pos_company_scope(
        db,
        current,
        empresa_id,
        all_companies=all_companies,
        bypass_modules=("pagos", "sucursales"),
    )
    return service.list_warehouses(
        db, current.tenant_id, empresa_id=eff_empresa, all_companies=eff_all
    )


@router.post("/warehouses", response_model=WarehouseRead, status_code=status.HTTP_201_CREATED)
def create_warehouse(
    payload: WarehouseCreate,
    empresa_id: UUID | None = Query(default=None),
    current: CurrentUser = Depends(require_permission("pagos", "crear")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return service.create_warehouse(db, current.tenant_id, payload, current, empresa_id=empresa_id)


@router.patch("/warehouses/{warehouse_id}", response_model=WarehouseRead)
def update_warehouse(
    warehouse_id: UUID,
    payload: WarehouseUpdate,
    current: CurrentUser = Depends(require_permission("pagos", "editar")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return service.update_warehouse(db, current.tenant_id, warehouse_id, payload, current)


# --- Sucursales y tiendas ----------------------------------------------------
@router.get("/branches", response_model=list[BranchRead])
def list_branches(
    empresa_id: UUID | None = Query(default=None),
    all_companies: bool = Query(default=False),
    current: CurrentUser = Depends(
        require_any_permission(
            ("sucursales", "leer"), ("usuarios", "leer"), ("pagos", "leer"), ("pos", "leer")
        )
    ),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    eff_empresa, eff_all, restricted = _resolve_pos_company_scope(
        db,
        current,
        empresa_id,
        all_companies=all_companies,
        bypass_modules=("pagos", "sucursales", "usuarios"),
    )
    rows = service.list_branches(
        db, current.tenant_id, empresa_id=eff_empresa, all_companies=eff_all
    )
    if restricted and current.sucursal_id is not None:
        return [b for b in rows if b["id"] == current.sucursal_id]
    return rows


@router.post("/branches", response_model=BranchRead, status_code=status.HTTP_201_CREATED)
def create_branch(
    payload: BranchCreate,
    empresa_id: UUID | None = Query(default=None),
    current: CurrentUser = Depends(
        require_any_permission(("sucursales", "crear"), ("pagos", "crear"))
    ),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return service.create_branch(db, current.tenant_id, payload, current, empresa_id=empresa_id)


@router.patch("/branches/{branch_id}", response_model=BranchRead)
def update_branch(
    branch_id: UUID,
    payload: BranchUpdate,
    current: CurrentUser = Depends(
        require_any_permission(("sucursales", "editar"), ("pagos", "editar"))
    ),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return service.update_branch(db, current.tenant_id, branch_id, payload, current)


# --- Inventario --------------------------------------------------------------
@router.get("/products", response_model=list[ProductRead])
def list_products(
    empresa_id: UUID | None = Query(default=None),
    q: str | None = Query(default=None),
    almacen_id: UUID | None = Query(default=None),
    sin_almacen: bool = Query(default=False),
    categoria: str | None = Query(default=None),
    limit: int = Query(default=200, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    current: CurrentUser = Depends(_POS_OR_PAGOS_READ),
    db: Session = Depends(get_db),
) -> list[Product]:
    eff_empresa, _, _ = _resolve_pos_company_scope(db, current, empresa_id)
    return list(
        service.list_products(
            db,
            current.tenant_id,
            empresa_id=eff_empresa,
            q=q,
            almacen_id=almacen_id,
            sin_almacen=sin_almacen,
            categoria=categoria,
            limit=limit,
            offset=offset,
        )
    )


@router.post("/products", response_model=ProductRead, status_code=status.HTTP_201_CREATED)
def create_product(
    payload: ProductCreate,
    empresa_id: UUID | None = Query(default=None),
    current: CurrentUser = Depends(require_permission("pagos", "crear")),
    db: Session = Depends(get_db),
) -> Product:
    return service.create_product(db, current.tenant_id, payload, current, empresa_id=empresa_id)


@router.patch("/products/{product_id}", response_model=ProductRead)
def update_product(
    product_id: UUID,
    payload: ProductUpdate,
    current: CurrentUser = Depends(require_permission("pagos", "editar")),
    db: Session = Depends(get_db),
) -> Product:
    return service.update_product(db, current.tenant_id, product_id, payload, current)


@router.post("/products/{product_id}/adjust", response_model=ProductRead)
def adjust_stock(
    product_id: UUID,
    payload: StockAdjustCreate,
    current: CurrentUser = Depends(require_permission("pagos", "editar")),
    db: Session = Depends(get_db),
) -> Product:
    return service.adjust_stock(db, current.tenant_id, product_id, payload, current)


@router.get("/inventory/movements", response_model=list[InventoryMovementRead])
def list_movements(
    empresa_id: UUID | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    current: CurrentUser = Depends(require_permission("pagos", "leer")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    return service.list_inventory_movements(
        db, current.tenant_id, empresa_id=empresa_id, limit=limit
    )


# --- Órdenes (compra / venta) ------------------------------------------------
@router.get("/orders", response_model=list[OrderRead])
def list_orders(
    empresa_id: UUID | None = Query(default=None),
    modo: str | None = Query(default=None),
    limit: int = Query(default=200, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    current: CurrentUser = Depends(require_permission("pagos", "leer")),
    db: Session = Depends(get_db),
) -> list[TreasuryOrder]:
    return list(
        service.list_orders(
            db, current.tenant_id, empresa_id=empresa_id, modo=modo, limit=limit, offset=offset
        )
    )


@router.post("/orders", response_model=OrderRead, status_code=status.HTTP_201_CREATED)
def create_order(
    payload: OrderCreate,
    empresa_id: UUID | None = Query(default=None),
    current: CurrentUser = Depends(require_permission("pagos", "crear")),
    db: Session = Depends(get_db),
) -> TreasuryOrder:
    return service.create_order(db, current.tenant_id, payload, current, empresa_id=empresa_id)


@router.post("/orders/{order_id}/invoice", response_model=InvoiceRead)
def invoice_order(
    order_id: UUID,
    payload: OrderInvoiceRequest,
    current: CurrentUser = Depends(require_permission("pagos", "aprobar")),
    db: Session = Depends(get_db),
) -> FiscalInvoice:
    return service.invoice_order(db, current.tenant_id, order_id, payload, current)


# --- Facturas fiscales + CxP / CxC -------------------------------------------
@router.get("/invoices", response_model=list[InvoiceRead])
def list_invoices(
    empresa_id: UUID | None = Query(default=None),
    modo: str | None = Query(default=None),
    estado_pago: str | None = Query(default=None),
    limit: int = Query(default=200, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    current: CurrentUser = Depends(require_permission("pagos", "leer")),
    db: Session = Depends(get_db),
) -> list[FiscalInvoice]:
    return list(
        service.list_invoices(
            db,
            current.tenant_id,
            empresa_id=empresa_id,
            modo=modo,
            estado_pago=estado_pago,
            limit=limit,
            offset=offset,
        )
    )


# --- Pagos a proveedores y cobros a clientes ---------------------------------
@router.get("/payments", response_model=list[PaymentRead])
def list_payments(
    empresa_id: UUID | None = Query(default=None),
    tipo: str | None = Query(default=None),
    limit: int = Query(default=200, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    current: CurrentUser = Depends(require_permission("pagos", "leer")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    return service.list_payments(
        db, current.tenant_id, empresa_id=empresa_id, tipo=tipo, limit=limit, offset=offset
    )


@router.post("/payments", response_model=PaymentRead, status_code=status.HTTP_201_CREATED)
def register_payment(
    payload: PaymentCreate,
    current: CurrentUser = Depends(require_permission("pagos", "crear")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return service.register_payment(db, current.tenant_id, payload, current)


@router.post("/payments/{payment_id}/voucher", response_model=PaymentRead)
def upload_payment_voucher(
    payment_id: UUID,
    file: UploadFile = File(...),
    current: CurrentUser = Depends(require_permission("pagos", "crear")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return service.upload_payment_voucher(
        db,
        current.tenant_id,
        payment_id,
        filename=file.filename or "comprobante.pdf",
        stream=file.file,
        actor=current,
    )


@router.get("/payments/{payment_id}/voucher")
def download_payment_voucher(
    payment_id: UUID,
    current: CurrentUser = Depends(require_permission("pagos", "leer")),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    chunks, mime, fname = service.get_payment_voucher(db, current.tenant_id, payment_id)
    safe_name = "".join(ch for ch in fname if ch.isalnum() or ch in "._- ").strip() or "comprobante"
    return StreamingResponse(
        chunks,
        media_type=mime,
        headers={"Content-Disposition": f'inline; filename="{safe_name}"'},
    )


# --- Libro diario (Asientos contables) ---------------------------------------
@router.get("/journal", response_model=list[JournalEntryRead])
def list_journal(
    empresa_id: UUID | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    current: CurrentUser = Depends(require_permission("pagos", "leer")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    return service.list_journal_entries(db, current.tenant_id, empresa_id=empresa_id, limit=limit)


@router.post("/journal", response_model=JournalEntryRead, status_code=status.HTTP_201_CREATED)
def create_journal(
    payload: ManualJournalCreate,
    empresa_id: UUID | None = Query(default=None),
    current: CurrentUser = Depends(require_permission("pagos", "crear")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return service.create_manual_entry(
        db, current.tenant_id, payload, current, empresa_id=empresa_id
    )


# --- Empresas (multi-empresa para todo Pagos y tesorería) --------------------
@router.get("/companies", response_model=list[CompanyRead])
def list_companies(
    current: CurrentUser = Depends(_POS_OR_PAGOS_READ),
    db: Session = Depends(get_db),
) -> list[TreasuryCompany]:
    eff_empresa, _, restricted = _resolve_pos_company_scope(db, current, None)
    companies = list(service.list_companies(db, current.tenant_id))
    if restricted and eff_empresa is not None:
        return [c for c in companies if c.id == eff_empresa]
    return companies


@router.post("/companies", response_model=CompanyRead, status_code=status.HTTP_201_CREATED)
def create_company(
    payload: CompanyCreate,
    current: CurrentUser = Depends(require_permission("pagos", "crear")),
    db: Session = Depends(get_db),
) -> TreasuryCompany:
    return service.create_company(db, current.tenant_id, payload, current)


@router.patch("/companies/{company_id}", response_model=CompanyRead)
def update_company(
    company_id: UUID,
    payload: CompanyUpdate,
    current: CurrentUser = Depends(require_permission("pagos", "editar")),
    db: Session = Depends(get_db),
) -> TreasuryCompany:
    return service.update_company(db, current.tenant_id, company_id, payload, current)


# --- Manejo de bancos --------------------------------------------------------
@router.get("/banks", response_model=list[BankAccountRead])
def list_banks(
    empresa_id: UUID | None = Query(default=None),
    current: CurrentUser = Depends(require_permission("pagos", "leer")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    return service.list_bank_accounts(db, current.tenant_id, empresa_id=empresa_id)


@router.post("/banks", response_model=BankAccountRead, status_code=status.HTTP_201_CREATED)
def create_bank(
    payload: BankAccountCreate,
    empresa_id: UUID | None = Query(default=None),
    current: CurrentUser = Depends(require_permission("pagos", "crear")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return service.create_bank_account(
        db, current.tenant_id, payload, current, empresa_id=empresa_id
    )


@router.patch("/banks/{bank_id}", response_model=BankAccountRead)
def update_bank(
    bank_id: UUID,
    payload: BankAccountUpdate,
    current: CurrentUser = Depends(require_permission("pagos", "editar")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return service.update_bank_account(db, current.tenant_id, bank_id, payload, current)


@router.get("/bank-movements", response_model=list[BankMovementRead])
def list_bank_movements(
    empresa_id: UUID | None = Query(default=None),
    limit: int = Query(default=120, ge=1, le=500),
    current: CurrentUser = Depends(require_permission("pagos", "leer")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    return service.list_bank_movements(db, current.tenant_id, empresa_id=empresa_id, limit=limit)


@router.post(
    "/bank-movements", response_model=BankMovementRead, status_code=status.HTTP_201_CREATED
)
def create_bank_movement(
    payload: BankMovementCreate,
    current: CurrentUser = Depends(require_permission("pagos", "crear")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return service.create_bank_movement(db, current.tenant_id, payload, current)


# --- Presupuestos de empresas para pago a proveedores ------------------------
@router.get("/budgets", response_model=list[SupplierBudgetRead])
def list_budgets(
    empresa_id: UUID | None = Query(default=None),
    limit: int = Query(default=200, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    current: CurrentUser = Depends(require_permission("pagos", "leer")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    return service.list_budgets(
        db, current.tenant_id, empresa_id=empresa_id, limit=limit, offset=offset
    )


@router.post("/budgets", response_model=SupplierBudgetRead, status_code=status.HTTP_201_CREATED)
def create_budget(
    payload: SupplierBudgetCreate,
    current: CurrentUser = Depends(require_permission("pagos", "crear")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return service.create_budget(db, current.tenant_id, payload, current)


@router.patch("/budgets/{budget_id}", response_model=SupplierBudgetRead)
def update_budget(
    budget_id: UUID,
    payload: SupplierBudgetUpdate,
    current: CurrentUser = Depends(require_permission("pagos", "editar")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return service.update_budget(db, current.tenant_id, budget_id, payload, current)


# --- Notas de entrega --------------------------------------------------------
@router.get("/delivery-notes", response_model=list[DeliveryNoteRead])
def list_delivery_notes(
    empresa_id: UUID | None = Query(default=None),
    modo: str | None = Query(default=None),
    limit: int = Query(default=200, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    current: CurrentUser = Depends(require_permission("pagos", "leer")),
    db: Session = Depends(get_db),
) -> list[DeliveryNote]:
    return list(
        service.list_delivery_notes(
            db, current.tenant_id, empresa_id=empresa_id, modo=modo, limit=limit, offset=offset
        )
    )


@router.post(
    "/delivery-notes", response_model=DeliveryNoteRead, status_code=status.HTTP_201_CREATED
)
def create_delivery_note(
    payload: DeliveryNoteCreate,
    empresa_id: UUID | None = Query(default=None),
    current: CurrentUser = Depends(require_permission("pagos", "crear")),
    db: Session = Depends(get_db),
) -> DeliveryNote:
    return service.create_delivery_note(
        db, current.tenant_id, payload, current, empresa_id=empresa_id
    )


@router.post("/delivery-notes/{note_id}/authorize", response_model=DeliveryNoteRead)
def authorize_delivery_note(
    note_id: UUID,
    payload: DeliveryNoteAuthorizeRequest | None = None,
    current: CurrentUser = Depends(require_permission("pagos", "autorizar_entrega")),
    db: Session = Depends(get_db),
) -> DeliveryNote:
    return service.authorize_delivery_note(
        db,
        current.tenant_id,
        note_id,
        payload or DeliveryNoteAuthorizeRequest(),
        current,
    )


@router.patch("/delivery-notes/{note_id}", response_model=DeliveryNoteRead)
def update_delivery_note(
    note_id: UUID,
    payload: DeliveryNoteUpdate,
    current: CurrentUser = Depends(require_permission("pagos", "editar")),
    db: Session = Depends(get_db),
) -> DeliveryNote:
    return service.update_delivery_note(db, current.tenant_id, note_id, payload, current)


# --- Punto de Venta (POS / Caja para Sucursales y Tiendas) -------------------
@router.post(
    "/pos/checkout", response_model=PosCheckoutResponse, status_code=status.HTTP_201_CREATED
)
def pos_checkout(
    payload: PosCheckoutRequest,
    empresa_id: UUID | None = Query(default=None),
    current: CurrentUser = Depends(
        require_any_permission(("pos", "vender"), ("pagos", "crear"))
    ),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return service.create_pos_sale(
        db, current.tenant_id, payload, current, empresa_id=empresa_id
    )


@router.get("/pos/customers", response_model=list[PosCustomerRead])
def pos_customers(
    q: str | None = Query(default=None, max_length=120),
    limit: int = Query(default=300, ge=1, le=1000),
    current: CurrentUser = Depends(_POS_OR_PAGOS_READ),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    return service.list_pos_customers(db, current.tenant_id, q=q, limit=limit)


@router.get("/pos/payment-accounts", response_model=PosPaymentAccountsRead)
def pos_payment_accounts(
    empresa_id: UUID | None = Query(default=None),
    current: CurrentUser = Depends(_POS_OR_PAGOS_READ),
    db: Session = Depends(get_db),
) -> dict[str, list[dict[str, Any]]]:
    eff_empresa, _, _ = _resolve_pos_company_scope(db, current, empresa_id)
    return service.list_pos_payment_accounts(db, current.tenant_id, empresa_id=eff_empresa)
