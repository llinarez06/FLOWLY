"""Esquemas Pydantic del módulo de Pagos y tesorería."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

AccountType = Literal["activo", "pasivo", "patrimonio", "ingreso", "gasto"]
AccountNature = Literal["deudora", "acreedora"]
TreasuryMode = Literal["compra", "venta"]
PaymentMethod = Literal[
    "transferencia",
    "pago_movil",
    "efectivo",
    "binance",
    "zelle",
    "punto_venta",
    "cheque",
    "tarjeta",
    "cashea",
]
MappingProcess = Literal[
    "compra",
    "pago_proveedor",
    "venta",
    "costo_venta",
    "cobro_cliente",
    "ajuste_inventario",
]


# --- Plan de cuentas ---------------------------------------------------------
class AccountCreate(BaseModel):
    codigo: str = Field(min_length=1, max_length=32)
    nombre: str = Field(min_length=2, max_length=160)
    tipo: AccountType
    naturaleza: AccountNature | None = None
    es_banco_caja: bool = False
    moneda: str = Field(default="VES", min_length=2, max_length=8)


class AccountUpdate(BaseModel):
    nombre: str | None = Field(default=None, min_length=2, max_length=160)
    tipo: AccountType | None = None
    naturaleza: AccountNature | None = None
    es_banco_caja: bool | None = None
    moneda: str | None = Field(default=None, min_length=2, max_length=8)
    activa: bool | None = None


class AccountRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    codigo: str
    nombre: str
    tipo: str
    naturaleza: str
    es_banco_caja: bool
    moneda: str
    activa: bool
    debe_total: Decimal = Decimal("0.00")
    haber_total: Decimal = Decimal("0.00")
    saldo: Decimal = Decimal("0.00")


# --- Mapeo contable ----------------------------------------------------------
class AccountingMappingUpsert(BaseModel):
    proceso: MappingProcess
    descripcion: str = Field(default="", max_length=256)
    cuenta_debe_id: UUID
    cuenta_haber_id: UUID
    cuenta_impuesto_id: UUID | None = None
    activo: bool = True


class AccountingMappingRead(BaseModel):
    id: UUID
    proceso: str
    descripcion: str
    cuenta_debe_id: UUID
    cuenta_debe_codigo: str
    cuenta_debe_nombre: str
    cuenta_haber_id: UUID
    cuenta_haber_codigo: str
    cuenta_haber_nombre: str
    cuenta_impuesto_id: UUID | None = None
    cuenta_impuesto_codigo: str | None = None
    cuenta_impuesto_nombre: str | None = None
    activo: bool


# --- Configuración fiscal dinámica -------------------------------------------
class DynamicInvoiceField(BaseModel):
    key: str = Field(min_length=1, max_length=64)
    label: str = Field(min_length=1, max_length=120)
    type: Literal["text", "number", "date"] = "text"
    required: bool = False
    default_value: str = ""


class FiscalConfigUpdate(BaseModel):
    razon_social: str = Field(min_length=2, max_length=200)
    rif: str = Field(min_length=3, max_length=32)
    direccion_fiscal: str = ""
    telefono: str = Field(default="", max_length=64)
    prefijo_factura: str = Field(default="FAC", min_length=1, max_length=16)
    serie_control: str = Field(default="00", min_length=1, max_length=16)
    alicuota_iva: Decimal = Field(default=Decimal("16.00"), ge=Decimal("0"), le=Decimal("100"))
    moneda_defecto: str = Field(default="VES", min_length=2, max_length=8)
    pie_legal: str = ""
    campos_dinamicos: list[DynamicInvoiceField] = Field(default_factory=list)


class FiscalConfigRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    razon_social: str
    rif: str
    direccion_fiscal: str
    telefono: str
    prefijo_factura: str
    serie_control: str
    siguiente_numero: int
    siguiente_control: int
    alicuota_iva: Decimal
    moneda_defecto: str
    pie_legal: str
    campos_dinamicos: list[dict[str, Any]]


# --- Almacenes ---------------------------------------------------------------
class WarehouseCreate(BaseModel):
    codigo: str = Field(min_length=1, max_length=32)
    nombre: str = Field(min_length=2, max_length=160)
    ubicacion: str = Field(min_length=2, max_length=500)
    descripcion: str | None = None
    activo: bool = True


class WarehouseUpdate(BaseModel):
    nombre: str | None = Field(default=None, min_length=2, max_length=160)
    ubicacion: str | None = Field(default=None, min_length=2, max_length=500)
    descripcion: str | None = None
    activo: bool | None = None


class WarehouseRead(BaseModel):
    id: UUID
    empresa_id: UUID
    empresa_nombre: str
    codigo: str
    nombre: str
    ubicacion: str
    descripcion: str | None
    activo: bool
    productos_count: int = 0
    created_at: datetime
    updated_at: datetime


# --- Sucursales y tiendas ----------------------------------------------------
BranchType = Literal["sucursal", "tienda", "punto_venta"]


class BranchCreate(BaseModel):
    codigo: str = Field(min_length=1, max_length=32)
    nombre: str = Field(min_length=2, max_length=160)
    tipo: BranchType = "sucursal"
    ubicacion: str = Field(min_length=2, max_length=500)
    telefono: str = Field(default="", max_length=64)
    responsable: str = Field(default="", max_length=160)
    almacen_id: UUID | None = None
    activa: bool = True


class BranchUpdate(BaseModel):
    nombre: str | None = Field(default=None, min_length=2, max_length=160)
    tipo: BranchType | None = None
    ubicacion: str | None = Field(default=None, min_length=2, max_length=500)
    telefono: str | None = Field(default=None, max_length=64)
    responsable: str | None = Field(default=None, max_length=160)
    almacen_id: UUID | None = None
    activa: bool | None = None


class BranchRead(BaseModel):
    id: UUID
    empresa_id: UUID
    empresa_nombre: str
    almacen_id: UUID | None = None
    almacen_nombre: str | None = None
    almacen_ubicacion: str | None = None
    codigo: str
    nombre: str
    tipo: str
    ubicacion: str
    telefono: str
    responsable: str
    activa: bool
    usuarios_count: int = 0
    created_at: datetime
    updated_at: datetime


# --- Inventario --------------------------------------------------------------
class ProductCreate(BaseModel):
    sku: str = Field(min_length=1, max_length=64)
    nombre: str = Field(min_length=2, max_length=200)
    descripcion: str | None = None
    categoria: str = Field(default="General", max_length=80)
    unidad: str = Field(default="unidad", max_length=24)
    almacen_id: UUID | None = None
    stock_actual: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    stock_minimo: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    costo_unitario: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    precio_venta: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    condicion_fiscal: Literal["exento", "gravable"] | None = None
    porcentaje_retencion: Decimal = Field(default=Decimal("0"), ge=Decimal("0"), le=Decimal("100"))
    aplica_iva: bool = True


class ProductUpdate(BaseModel):
    nombre: str | None = Field(default=None, min_length=2, max_length=200)
    descripcion: str | None = None
    categoria: str | None = Field(default=None, max_length=80)
    unidad: str | None = Field(default=None, max_length=24)
    almacen_id: UUID | None = None
    stock_minimo: Decimal | None = Field(default=None, ge=Decimal("0"))
    costo_unitario: Decimal | None = Field(default=None, ge=Decimal("0"))
    precio_venta: Decimal | None = Field(default=None, ge=Decimal("0"))
    condicion_fiscal: Literal["exento", "gravable"] | None = None
    porcentaje_retencion: Decimal | None = Field(default=None, ge=Decimal("0"), le=Decimal("100"))
    aplica_iva: bool | None = None
    activo: bool | None = None


class ProductRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    sku: str
    nombre: str
    descripcion: str | None
    categoria: str
    unidad: str
    almacen_id: UUID | None
    almacen_nombre: str | None = None
    almacen_ubicacion: str | None = None
    stock_actual: Decimal
    stock_minimo: Decimal
    costo_unitario: Decimal
    precio_venta: Decimal
    condicion_fiscal: str
    porcentaje_retencion: Decimal
    aplica_iva: bool
    activo: bool
    created_at: datetime
    updated_at: datetime


class StockAdjustCreate(BaseModel):
    tipo: Literal["ajuste_entrada", "ajuste_salida"]
    cantidad: Decimal = Field(gt=Decimal("0"))
    costo_unitario: Decimal | None = Field(default=None, ge=Decimal("0"))
    notas: str | None = None


class InventoryMovementRead(BaseModel):
    id: UUID
    producto_id: UUID
    producto_sku: str
    producto_nombre: str
    tipo: str
    cantidad: Decimal
    costo_unitario: Decimal
    valor_total: Decimal
    stock_resultante: Decimal
    referencia_tipo: str | None
    referencia_codigo: str | None
    notas: str | None
    created_at: datetime


# --- Órdenes (Compra / Venta) ------------------------------------------------
class OrderItemInput(BaseModel):
    producto_id: UUID
    cantidad: Decimal = Field(gt=Decimal("0"))
    precio_unitario: Decimal | None = Field(default=None, ge=Decimal("0"))
    aplica_iva: bool | None = None


PaymentCondition = Literal["contado", "credito", "cashea"]


class OrderCreate(BaseModel):
    modo: TreasuryMode
    caso_id: UUID | None = None
    contraparte_nombre: str = Field(min_length=2, max_length=200)
    contraparte_rif: str = Field(default="", max_length=32)
    fecha_emision: date | None = None
    fecha_vencimiento: date | None = None
    moneda: str | None = Field(default=None, min_length=2, max_length=8)
    items: list[OrderItemInput] = Field(min_length=1)
    notas: str | None = None
    facturar_inmediato: bool = False
    condicion_pago: PaymentCondition = "contado"
    cantidad_cuotas: int = Field(default=0, ge=0, le=60)
    porcentaje_pago_inicial: Decimal = Field(
        default=Decimal("0"), ge=Decimal("0"), lt=Decimal("100")
    )
    direccion_entrega: str = ""
    numero_factura_proveedor: str | None = Field(default=None, max_length=64)
    numero_control_proveedor: str | None = Field(default=None, max_length=64)
    campos_dinamicos: dict[str, Any] = Field(default_factory=dict)


class OrderInvoiceRequest(BaseModel):
    fecha_emision: date | None = None
    fecha_vencimiento: date | None = None
    numero_factura_proveedor: str | None = Field(default=None, max_length=64)
    numero_control_proveedor: str | None = Field(default=None, max_length=64)
    receptor_direccion: str = ""
    campos_dinamicos: dict[str, Any] = Field(default_factory=dict)


class OrderRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    modo: str
    codigo: str
    caso_id: UUID | None
    contraparte_nombre: str
    contraparte_rif: str
    fecha_emision: date
    fecha_vencimiento: date | None
    estado: str
    moneda: str
    subtotal: Decimal
    monto_exento: Decimal
    monto_iva: Decimal
    total: Decimal
    condicion_pago: str = "contado"
    cantidad_cuotas: int = 0
    porcentaje_pago_inicial: Decimal = Decimal("0.00")
    monto_pago_inicial: Decimal = Decimal("0.00")
    factura_id: UUID | None = None
    numero_factura: str | None = None
    factura_estado_pago: str | None = None
    factura_saldo_pendiente: Decimal | None = None
    nota_entrega_id: UUID | None = None
    numero_nota_entrega: str | None = None
    nota_entrega_estado: str | None = None
    nota_entrega_autorizada: bool | None = None
    items: list[dict[str, Any]]
    notas: str | None
    created_at: datetime
    updated_at: datetime


# --- Facturación fiscal & CxP/CxC --------------------------------------------
class CreditInstallmentRead(BaseModel):
    numero: int
    etiqueta: str
    fecha_vencimiento: date
    monto: Decimal
    monto_pagado: Decimal
    saldo_pendiente: Decimal
    estado: Literal["pendiente", "parcial", "pagada"]


class InvoiceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    modo: str
    orden_id: UUID | None
    orden_codigo: str | None = None
    caso_id: UUID | None
    numero_factura: str
    numero_control: str
    fecha_emision: date
    fecha_vencimiento: date | None
    emisor_nombre: str
    emisor_rif: str
    emisor_direccion: str
    receptor_nombre: str
    receptor_rif: str
    receptor_direccion: str
    moneda: str
    alicuota_iva: Decimal
    subtotal_gravado: Decimal
    subtotal_exento: Decimal
    monto_iva: Decimal
    total: Decimal
    saldo_pendiente: Decimal
    estado_pago: str
    condicion_pago: str = "contado"
    cantidad_cuotas: int = 0
    porcentaje_pago_inicial: Decimal = Decimal("0.00")
    monto_pago_inicial: Decimal = Decimal("0.00")
    plan_cuotas: list[CreditInstallmentRead] = Field(default_factory=list)
    nota_entrega_id: UUID | None = None
    nota_entrega_numero: str | None = None
    nota_entrega_estado: str | None = None
    nota_entrega_autorizada: bool | None = None
    items: list[dict[str, Any]]
    campos_dinamicos: dict[str, Any]
    pie_legal: str
    documento_id: UUID | None = None
    documento_categoria_nombre: str | None = None
    created_at: datetime


# --- Pagos y cobros ----------------------------------------------------------
class PaymentCreate(BaseModel):
    factura_id: UUID
    cuenta_banco_id: UUID
    presupuesto_id: UUID | None = None
    cuota_numero: int | None = Field(default=None, ge=0)
    fecha_pago: date | None = None
    monto: Decimal = Field(gt=Decimal("0"))
    metodo: PaymentMethod = "transferencia"
    referencia: str = Field(default="", max_length=128)
    banco_nombre: str = Field(default="", max_length=160)
    proveedor_nombre: str = Field(default="", max_length=200)
    proveedor_rif: str = Field(default="", max_length=32)
    proveedor_datos: str | None = Field(default=None, max_length=1000)
    notas: str | None = None


class PaymentRead(BaseModel):
    id: UUID
    tipo: str
    factura_id: UUID
    orden_id: UUID | None = None
    orden_codigo: str | None = None
    numero_factura: str
    contraparte_nombre: str
    cuenta_banco_id: UUID
    cuenta_banco_codigo: str
    cuenta_banco_nombre: str
    presupuesto_id: UUID | None = None
    presupuesto_nombre: str | None = None
    cuota_numero: int | None = None
    etiqueta_cuota: str | None = None
    fecha_pago: date
    monto: Decimal
    metodo: str
    referencia: str
    banco_nombre: str = ""
    proveedor_nombre: str = ""
    proveedor_rif: str = ""
    proveedor_datos: str | None = None
    comprobante_file_name: str | None = None
    comprobante_mime_type: str | None = None
    comprobante_size_bytes: int | None = None
    tiene_comprobante: bool = False
    notas: str | None
    asiento_id: UUID | None
    created_at: datetime


# --- Empresas (multi-empresa para presupuestos y bancos) ---------------------
class CompanyCreate(BaseModel):
    nombre: str = Field(min_length=2, max_length=200)
    rif: str = Field(default="", max_length=32)
    direccion_fiscal: str = ""
    telefono: str = Field(default="", max_length=64)
    correo: str = Field(default="", max_length=160)
    moneda: str = Field(default="VES", min_length=2, max_length=8)


class CompanyUpdate(BaseModel):
    nombre: str | None = Field(default=None, min_length=2, max_length=200)
    rif: str | None = Field(default=None, max_length=32)
    direccion_fiscal: str | None = None
    telefono: str | None = Field(default=None, max_length=64)
    correo: str | None = Field(default=None, max_length=160)
    moneda: str | None = Field(default=None, min_length=2, max_length=8)
    activa: bool | None = None


class CompanyRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    nombre: str
    rif: str
    direccion_fiscal: str = ""
    telefono: str = ""
    correo: str = ""
    moneda: str
    activa: bool
    created_at: datetime


# --- Manejo de bancos --------------------------------------------------------
BankAccountType = Literal["corriente", "ahorro", "caja", "divisas"]
BankMovementType = Literal["deposito", "retiro", "transferencia"]


class BankAccountCreate(BaseModel):
    empresa_id: UUID | None = None
    cuenta_contable_id: UUID | None = None
    banco_nombre: str = Field(min_length=2, max_length=160)
    numero_cuenta: str = Field(default="", max_length=64)
    tipo_cuenta: BankAccountType = "corriente"
    titular: str = Field(default="", max_length=200)
    moneda: str = Field(default="VES", min_length=2, max_length=8)
    saldo_inicial: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))


class BankAccountUpdate(BaseModel):
    empresa_id: UUID | None = None
    banco_nombre: str | None = Field(default=None, min_length=2, max_length=160)
    numero_cuenta: str | None = Field(default=None, max_length=64)
    tipo_cuenta: BankAccountType | None = None
    titular: str | None = Field(default=None, max_length=200)
    activa: bool | None = None


class BankAccountRead(BaseModel):
    id: UUID
    empresa_id: UUID | None
    empresa_nombre: str | None
    cuenta_contable_id: UUID
    cuenta_contable_codigo: str
    cuenta_contable_nombre: str
    banco_nombre: str
    numero_cuenta: str
    tipo_cuenta: str
    titular: str
    moneda: str
    saldo_inicial: Decimal
    saldo_actual: Decimal
    activa: bool
    created_at: datetime


class BankMovementCreate(BaseModel):
    banco_id: UUID
    banco_destino_id: UUID | None = None
    tipo: BankMovementType
    fecha: date | None = None
    monto: Decimal = Field(gt=Decimal("0"))
    referencia: str = Field(default="", max_length=128)
    descripcion: str = Field(min_length=2, max_length=256)
    cuenta_contrapartida_id: UUID | None = None


class BankMovementRead(BaseModel):
    id: UUID
    banco_id: UUID
    banco_nombre: str
    banco_destino_id: UUID | None
    banco_destino_nombre: str | None
    tipo: str
    fecha: date
    monto: Decimal
    referencia: str
    descripcion: str
    asiento_id: UUID | None
    created_at: datetime


# --- Presupuestos de empresas para pago a proveedores ------------------------
class SupplierBudgetCreate(BaseModel):
    empresa_id: UUID
    nombre: str = Field(min_length=2, max_length=200)
    periodo: str = Field(min_length=2, max_length=40)
    categoria: str = Field(default="Proveedores", max_length=80)
    moneda: str = Field(default="VES", min_length=2, max_length=8)
    monto_asignado: Decimal = Field(gt=Decimal("0"))
    fecha_inicio: date | None = None
    fecha_fin: date | None = None
    notas: str | None = None


class SupplierBudgetUpdate(BaseModel):
    nombre: str | None = Field(default=None, min_length=2, max_length=200)
    periodo: str | None = Field(default=None, min_length=2, max_length=40)
    categoria: str | None = Field(default=None, max_length=80)
    monto_asignado: Decimal | None = Field(default=None, gt=Decimal("0"))
    fecha_fin: date | None = None
    estado: Literal["activo", "cerrado"] | None = None
    notas: str | None = None


class SupplierBudgetRead(BaseModel):
    id: UUID
    empresa_id: UUID
    empresa_nombre: str
    empresa_rif: str
    nombre: str
    periodo: str
    categoria: str
    moneda: str
    monto_asignado: Decimal
    monto_ejecutado: Decimal
    monto_disponible: Decimal
    porcentaje_ejecutado: float
    fecha_inicio: date
    fecha_fin: date | None
    estado: str
    notas: str | None
    created_at: datetime


# --- Asientos contables ------------------------------------------------------
class ManualJournalLineInput(BaseModel):
    cuenta_id: UUID
    descripcion: str = Field(default="", max_length=256)
    debe: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    haber: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))


class ManualJournalCreate(BaseModel):
    fecha: date | None = None
    descripcion: str = Field(min_length=3, max_length=256)
    referencia_codigo: str | None = Field(default=None, max_length=64)
    lineas: list[ManualJournalLineInput] = Field(min_length=2)


class JournalLineRead(BaseModel):
    id: UUID
    cuenta_id: UUID
    cuenta_codigo: str
    cuenta_nombre: str
    descripcion: str
    debe: Decimal
    haber: Decimal


class JournalEntryRead(BaseModel):
    id: UUID
    numero: int
    fecha: date
    proceso: str
    descripcion: str
    referencia_tipo: str | None
    referencia_codigo: str | None
    total_debe: Decimal
    total_haber: Decimal
    created_at: datetime
    lineas: list[JournalLineRead]


# --- Resumen KPI -------------------------------------------------------------
class TreasurySummary(BaseModel):
    moneda: str
    cxp_pendiente: Decimal
    cxp_facturas_abiertas: int
    cxc_pendiente: Decimal
    cxc_facturas_abiertas: int
    inventario_valor: Decimal
    inventario_productos: int
    inventario_stock_bajo: int
    saldo_bancos_caja: Decimal
    ordenes_compra_pendientes: int
    ordenes_venta_pendientes: int
    asientos_total: int
    presupuesto_asignado: Decimal = Decimal("0.00")
    presupuesto_ejecutado: Decimal = Decimal("0.00")
    presupuesto_disponible: Decimal = Decimal("0.00")
    bancos_activos: int = 0


# --- Notas de entrega --------------------------------------------------------
DeliveryNoteStatus = Literal["pendiente", "en_transito", "entregada", "devuelta", "anulada"]


class DeliveryNoteItemInput(BaseModel):
    producto_id: UUID | None = None
    sku: str = Field(default="", max_length=64)
    nombre: str = Field(default="", max_length=200)
    unidad: str = Field(default="unidad", max_length=24)
    cantidad: Decimal = Field(gt=Decimal("0"))
    observacion: str = Field(default="", max_length=200)


class DeliveryNoteCreate(BaseModel):
    modo: TreasuryMode = "venta"
    orden_id: UUID | None = None
    factura_id: UUID | None = None
    caso_id: UUID | None = None
    contraparte_nombre: str = Field(min_length=2, max_length=200)
    contraparte_rif: str = Field(default="", max_length=32)
    direccion_entrega: str = ""
    transportista: str = Field(default="", max_length=160)
    recibido_por: str = Field(default="", max_length=160)
    fecha_emision: date | None = None
    fecha_entrega: date | None = None
    estado: DeliveryNoteStatus = "pendiente"
    afecta_inventario: bool = True
    items: list[DeliveryNoteItemInput] = Field(min_length=1)
    observaciones: str | None = None


class DeliveryNoteUpdate(BaseModel):
    estado: DeliveryNoteStatus | None = None
    direccion_entrega: str | None = None
    transportista: str | None = Field(default=None, max_length=160)
    recibido_por: str | None = Field(default=None, max_length=160)
    fecha_entrega: date | None = None
    observaciones: str | None = None
    cuenta_banco_id: UUID | None = None
    monto_devolucion: Decimal | None = Field(default=None, ge=Decimal("0"))
    motivo_devolucion: str | None = Field(default=None, max_length=500)


class DeliveryNoteAuthorizeRequest(BaseModel):
    transportista: str | None = Field(default=None, max_length=160)
    observaciones: str | None = None


class DeliveryNoteRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    modo: str
    numero_nota: str
    orden_id: UUID | None
    orden_codigo: str | None = None
    factura_id: UUID | None
    numero_factura: str | None = None
    caso_id: UUID | None
    contraparte_nombre: str
    contraparte_rif: str
    direccion_entrega: str
    transportista: str
    recibido_por: str
    fecha_emision: date
    fecha_entrega: date | None
    estado: str
    afecta_inventario: bool
    requiere_autorizacion: bool = False
    autorizada: bool = True
    autorizado_por: UUID | None = None
    autorizado_por_nombre: str = ""
    autorizado_at: datetime | None = None
    items: list[dict[str, Any]]
    observaciones: str | None
    documento_id: UUID | None = None
    documento_categoria_nombre: str | None = None
    created_at: datetime
    updated_at: datetime


# --- Punto de Venta (POS / Caja para Sucursales y Tiendas) -------------------
class PosCartItemInput(BaseModel):
    producto_id: UUID
    cantidad: Decimal = Field(gt=Decimal("0"))
    precio_unitario: Decimal | None = Field(default=None, ge=Decimal("0"))
    aplica_iva: bool | None = None


class PosCheckoutRequest(BaseModel):
    sucursal_id: UUID | None = None
    almacen_id: UUID | None = None
    caso_id: UUID | None = None
    contraparte_nombre: str | None = Field(default=None, max_length=200)
    contraparte_rif: str = Field(default="", max_length=32)
    direccion_entrega: str = ""
    items: list[PosCartItemInput] = Field(min_length=1)
    condicion_pago: PaymentCondition = "contado"
    metodo_pago: PaymentMethod = "efectivo"
    cuenta_banco_id: UUID | None = None
    referencia: str = Field(default="", max_length=128)
    porcentaje_pago_inicial: Decimal = Field(
        default=Decimal("0"), ge=Decimal("0"), lt=Decimal("100")
    )
    cantidad_cuotas: int = Field(default=0, ge=0, le=60)
    cobrar_inicial_ahora: bool = True
    fecha_emision: date | None = None
    fecha_vencimiento: date | None = None
    notas: str | None = Field(default=None, max_length=1000)


class PosCustomerRead(BaseModel):
    id: UUID
    codigo: str
    nombre: str
    rif: str = ""
    direccion: str = ""
    definicion_nombre: str = ""


class PosPaymentBankOption(BaseModel):
    id: UUID
    cuenta_contable_id: UUID
    banco_nombre: str
    numero_cuenta: str = ""
    moneda: str = "VES"
    activa: bool = True


class PosPaymentCashOption(BaseModel):
    id: UUID
    codigo: str
    nombre: str
    es_banco_caja: bool = True
    activa: bool = True


class PosPaymentAccountsRead(BaseModel):
    banks: list[PosPaymentBankOption] = Field(default_factory=list)
    cash_accounts: list[PosPaymentCashOption] = Field(default_factory=list)


class PosCheckoutResponse(BaseModel):
    order: OrderRead
    invoice: InvoiceRead
    payment: PaymentRead | None = None
    sucursal_id: UUID | None = None
    sucursal_nombre: str | None = None
    almacen_id: UUID | None = None
    almacen_nombre: str | None = None
    stock_rebajado: bool = True
