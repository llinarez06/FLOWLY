"""Modelos SQLAlchemy de Pagos y tesorería, inventario, facturación fiscal y contabilidad."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.modules.documents.models import Document


class Account(Base):
    __tablename__ = "tesoreria_cuentas"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "empresa_id", "codigo", name="uq_tesoreria_cuentas_emp_codigo"
        ),
    )

    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    tenant_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    empresa_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("tesoreria_empresas.id", ondelete="CASCADE"),
        nullable=False,
    )
    codigo: Mapped[str] = mapped_column(String(32), nullable=False)
    nombre: Mapped[str] = mapped_column(String(160), nullable=False)
    tipo: Mapped[str] = mapped_column(String(20), nullable=False)
    naturaleza: Mapped[str] = mapped_column(String(16), nullable=False)
    es_banco_caja: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    moneda: Mapped[str] = mapped_column(String(8), nullable=False, default="VES")
    activa: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class AccountingMapping(Base):
    __tablename__ = "tesoreria_mapeo_contable"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "empresa_id", "proceso", name="uq_tesoreria_mapeo_emp_proceso"
        ),
    )

    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    tenant_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    empresa_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("tesoreria_empresas.id", ondelete="CASCADE"),
        nullable=False,
    )
    proceso: Mapped[str] = mapped_column(String(40), nullable=False)
    descripcion: Mapped[str] = mapped_column(String(256), nullable=False, default="")
    cuenta_debe_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("tesoreria_cuentas.id", ondelete="RESTRICT"),
        nullable=False,
    )
    cuenta_haber_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("tesoreria_cuentas.id", ondelete="RESTRICT"),
        nullable=False,
    )
    cuenta_impuesto_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("tesoreria_cuentas.id", ondelete="SET NULL"), nullable=True
    )
    activo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    cuenta_debe: Mapped[Account] = relationship(foreign_keys=[cuenta_debe_id], lazy="joined")
    cuenta_haber: Mapped[Account] = relationship(foreign_keys=[cuenta_haber_id], lazy="joined")
    cuenta_impuesto: Mapped[Account | None] = relationship(
        foreign_keys=[cuenta_impuesto_id], lazy="joined"
    )


class FiscalConfig(Base):
    __tablename__ = "tesoreria_config_fiscal"
    __table_args__ = (
        UniqueConstraint("tenant_id", "empresa_id", name="uq_tesoreria_config_fiscal_emp"),
    )

    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    tenant_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    empresa_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("tesoreria_empresas.id", ondelete="CASCADE"),
        nullable=False,
    )
    razon_social: Mapped[str] = mapped_column(
        String(200), nullable=False, default="Mi Empresa C.A."
    )
    rif: Mapped[str] = mapped_column(String(32), nullable=False, default="J-00000000-0")
    direccion_fiscal: Mapped[str] = mapped_column(Text, nullable=False, default="")
    telefono: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    prefijo_factura: Mapped[str] = mapped_column(String(16), nullable=False, default="FAC")
    serie_control: Mapped[str] = mapped_column(String(16), nullable=False, default="00")
    siguiente_numero: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    siguiente_control: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    alicuota_iva: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False, default=Decimal("16.00")
    )
    moneda_defecto: Mapped[str] = mapped_column(String(8), nullable=False, default="VES")
    pie_legal: Mapped[str] = mapped_column(Text, nullable=False, default="")
    campos_dinamicos: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, nullable=False, default=list
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class Warehouse(Base):
    """Almacén físico/lógico por empresa para clasificar el inventario."""

    __tablename__ = "inventario_almacenes"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "empresa_id", "codigo", name="uq_inventario_almacenes_emp_codigo"
        ),
    )

    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    tenant_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    empresa_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("tesoreria_empresas.id", ondelete="CASCADE"),
        nullable=False,
    )
    codigo: Mapped[str] = mapped_column(String(32), nullable=False)
    nombre: Mapped[str] = mapped_column(String(160), nullable=False)
    ubicacion: Mapped[str] = mapped_column(Text, nullable=False, default="")
    descripcion: Mapped[str | None] = mapped_column(Text, nullable=True)
    activo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class Branch(Base):
    """Sucursal, tienda o punto de venta perteneciente a una empresa de la organización."""

    __tablename__ = "tesoreria_sucursales"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "empresa_id", "codigo", name="uq_tesoreria_sucursales_emp_codigo"
        ),
    )

    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    tenant_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    empresa_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("tesoreria_empresas.id", ondelete="CASCADE"),
        nullable=False,
    )
    almacen_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("inventario_almacenes.id", ondelete="SET NULL"),
        nullable=True,
    )
    codigo: Mapped[str] = mapped_column(String(32), nullable=False)
    nombre: Mapped[str] = mapped_column(String(160), nullable=False)
    tipo: Mapped[str] = mapped_column(String(24), nullable=False, default="sucursal")
    ubicacion: Mapped[str] = mapped_column(Text, nullable=False, default="")
    telefono: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    responsable: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    activa: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    empresa: Mapped[TreasuryCompany | None] = relationship(lazy="joined")
    almacen: Mapped[Warehouse | None] = relationship(lazy="joined")


class Product(Base):
    __tablename__ = "inventario_productos"
    __table_args__ = (
        UniqueConstraint("tenant_id", "empresa_id", "sku", name="uq_inventario_productos_emp_sku"),
    )

    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    tenant_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    empresa_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("tesoreria_empresas.id", ondelete="CASCADE"),
        nullable=False,
    )
    almacen_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("inventario_almacenes.id", ondelete="SET NULL"),
        nullable=True,
    )
    sku: Mapped[str] = mapped_column(String(64), nullable=False)
    nombre: Mapped[str] = mapped_column(String(200), nullable=False)
    descripcion: Mapped[str | None] = mapped_column(Text, nullable=True)
    categoria: Mapped[str] = mapped_column(String(80), nullable=False, default="General")
    unidad: Mapped[str] = mapped_column(String(24), nullable=False, default="unidad")
    stock_actual: Mapped[Decimal] = mapped_column(
        Numeric(14, 3), nullable=False, default=Decimal("0")
    )
    stock_minimo: Mapped[Decimal] = mapped_column(
        Numeric(14, 3), nullable=False, default=Decimal("0")
    )
    costo_unitario: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False, default=Decimal("0")
    )
    precio_venta: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False, default=Decimal("0")
    )
    condicion_fiscal: Mapped[str] = mapped_column(
        String(16), nullable=False, default="gravable"
    )  # gravable | exento
    porcentaje_retencion: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False, default=Decimal("0.00")
    )
    aplica_iva: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    activo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    almacen: Mapped[Warehouse | None] = relationship(lazy="joined")

    @property
    def almacen_nombre(self) -> str | None:
        return self.almacen.nombre if self.almacen else None

    @property
    def almacen_ubicacion(self) -> str | None:
        return self.almacen.ubicacion if self.almacen else None


class InventoryMovement(Base):
    __tablename__ = "inventario_movimientos"

    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    tenant_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    empresa_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("tesoreria_empresas.id", ondelete="CASCADE"),
        nullable=False,
    )
    producto_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("inventario_productos.id", ondelete="CASCADE"),
        nullable=False,
    )
    tipo: Mapped[str] = mapped_column(String(24), nullable=False)
    cantidad: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False)
    costo_unitario: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False, default=Decimal("0")
    )
    valor_total: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False, default=Decimal("0")
    )
    stock_resultante: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False)
    referencia_tipo: Mapped[str | None] = mapped_column(String(32), nullable=True)
    referencia_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True), nullable=True)
    referencia_codigo: Mapped[str | None] = mapped_column(String(64), nullable=True)
    notas: Mapped[str | None] = mapped_column(Text, nullable=True)
    creado_por: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    producto: Mapped[Product] = relationship(lazy="joined")


class TreasuryOrder(Base):
    __tablename__ = "tesoreria_ordenes"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "empresa_id", "codigo", name="uq_tesoreria_ordenes_emp_codigo"
        ),
    )

    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    tenant_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    empresa_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("tesoreria_empresas.id", ondelete="CASCADE"),
        nullable=False,
    )
    modo: Mapped[str] = mapped_column(String(16), nullable=False)  # compra | venta
    codigo: Mapped[str] = mapped_column(String(64), nullable=False)
    caso_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("casos.id", ondelete="SET NULL"), nullable=True
    )
    contraparte_nombre: Mapped[str] = mapped_column(String(200), nullable=False)
    contraparte_rif: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    fecha_emision: Mapped[date] = mapped_column(Date, nullable=False)
    fecha_vencimiento: Mapped[date | None] = mapped_column(Date, nullable=True)
    estado: Mapped[str] = mapped_column(String(20), nullable=False, default="pendiente")
    moneda: Mapped[str] = mapped_column(String(8), nullable=False, default="VES")
    subtotal: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=Decimal("0"))
    monto_exento: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False, default=Decimal("0")
    )
    monto_iva: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=Decimal("0"))
    total: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=Decimal("0"))
    condicion_pago: Mapped[str] = mapped_column(String(16), nullable=False, default="contado")
    cantidad_cuotas: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    porcentaje_pago_inicial: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False, default=Decimal("0")
    )
    monto_pago_inicial: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False, default=Decimal("0")
    )
    items: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False, default=list)
    notas: Mapped[str | None] = mapped_column(Text, nullable=True)
    creado_por: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    facturas_rel: Mapped[list[FiscalInvoice]] = relationship(
        foreign_keys="FiscalInvoice.orden_id", viewonly=True, lazy="selectin"
    )
    notas_entrega_rel: Mapped[list[DeliveryNote]] = relationship(
        foreign_keys="DeliveryNote.orden_id", viewonly=True, lazy="selectin"
    )

    def _active_invoice(self) -> FiscalInvoice | None:
        if not self.facturas_rel:
            return None
        for inv in reversed(self.facturas_rel):
            if inv.estado_pago != "anulada":
                return inv
        return self.facturas_rel[-1]

    def _active_delivery_note(self) -> DeliveryNote | None:
        if not self.notas_entrega_rel:
            return None
        for note in reversed(self.notas_entrega_rel):
            if note.estado not in ("anulada", "devuelta"):
                return note
        return self.notas_entrega_rel[-1]

    @property
    def factura_id(self) -> UUID | None:
        inv = self._active_invoice()
        return inv.id if inv else None

    @property
    def numero_factura(self) -> str | None:
        inv = self._active_invoice()
        return inv.numero_factura if inv else None

    @property
    def factura_estado_pago(self) -> str | None:
        inv = self._active_invoice()
        return inv.estado_pago if inv else None

    @property
    def factura_saldo_pendiente(self) -> Decimal | None:
        inv = self._active_invoice()
        return inv.saldo_pendiente if inv else None

    @property
    def nota_entrega_id(self) -> UUID | None:
        note = self._active_delivery_note()
        return note.id if note else None

    @property
    def numero_nota_entrega(self) -> str | None:
        note = self._active_delivery_note()
        return note.numero_nota if note else None

    @property
    def nota_entrega_estado(self) -> str | None:
        note = self._active_delivery_note()
        return note.estado if note else None

    @property
    def nota_entrega_autorizada(self) -> bool | None:
        note = self._active_delivery_note()
        return note.autorizada if note else None


def build_credit_schedule(
    *,
    total: Decimal,
    saldo_pendiente: Decimal,
    estado_pago: str,
    condicion_pago: str,
    porcentaje_pago_inicial: Decimal,
    monto_pago_inicial: Decimal,
    cantidad_cuotas: int,
    fecha_emision: date,
    fecha_vencimiento: date | None,
) -> list[dict[str, Any]]:
    """Cronograma FIFO determinístico de pago inicial y cuotas (crédito o Cashea)."""
    if condicion_pago not in ("credito", "cashea") or cantidad_cuotas <= 0:
        return []

    q2 = Decimal("0.01")
    total_q = total.quantize(q2, rounding=ROUND_HALF_UP)
    saldo_q = saldo_pendiente.quantize(q2, rounding=ROUND_HALF_UP)
    paid_remaining = (
        Decimal("0.00")
        if estado_pago == "anulada"
        else max(Decimal("0.00"), (total_q - saldo_q).quantize(q2, rounding=ROUND_HALF_UP))
    )

    inicial = monto_pago_inicial.quantize(q2, rounding=ROUND_HALF_UP)
    if inicial <= 0 and porcentaje_pago_inicial > 0:
        inicial = (total_q * porcentaje_pago_inicial / Decimal("100")).quantize(
            q2, rounding=ROUND_HALF_UP
        )
    inicial = min(inicial, total_q)
    financed = max(Decimal("0.00"), (total_q - inicial).quantize(q2, rounding=ROUND_HALF_UP))

    tranches: list[tuple[int, str, date, Decimal]] = []
    if inicial > 0:
        pct_norm = porcentaje_pago_inicial.normalize()
        pct_str = "0" if pct_norm == 0 else format(pct_norm, "f")
        tranches.append((0, f"Pago inicial ({pct_str}%)", fecha_emision, inicial))

    base_installment = (financed / Decimal(cantidad_cuotas)).quantize(q2, rounding=ROUND_DOWN)
    total_days = (
        (fecha_vencimiento - fecha_emision).days
        if fecha_vencimiento is not None and fecha_vencimiento > fecha_emision
        else 30 * cantidad_cuotas
    )
    for idx in range(1, cantidad_cuotas + 1):
        if idx < cantidad_cuotas:
            amount = base_installment
        else:
            amount = max(
                Decimal("0.00"),
                (financed - base_installment * Decimal(cantidad_cuotas - 1)).quantize(
                    q2, rounding=ROUND_HALF_UP
                ),
            )
        if fecha_vencimiento is not None and total_days >= cantidad_cuotas:
            offset_days = max(1, round(total_days * idx / cantidad_cuotas))
        else:
            offset_days = 30 * idx
        due = fecha_emision + timedelta(days=offset_days)
        tranches.append((idx, f"Cuota {idx} de {cantidad_cuotas}", due, amount))

    schedule: list[dict[str, Any]] = []
    for num, label, due, amount in tranches:
        covered = min(paid_remaining, amount).quantize(q2, rounding=ROUND_HALF_UP)
        pending = max(Decimal("0.00"), (amount - covered).quantize(q2, rounding=ROUND_HALF_UP))
        paid_remaining = max(
            Decimal("0.00"), (paid_remaining - covered).quantize(q2, rounding=ROUND_HALF_UP)
        )
        if estado_pago == "anulada":
            tranche_status = "pendiente"
        elif pending == Decimal("0.00"):
            tranche_status = "pagada"
        elif covered > Decimal("0.00"):
            tranche_status = "parcial"
        else:
            tranche_status = "pendiente"
        schedule.append(
            {
                "numero": num,
                "etiqueta": label,
                "fecha_vencimiento": due,
                "monto": amount,
                "monto_pagado": covered,
                "saldo_pendiente": pending,
                "estado": tranche_status,
            }
        )
    return schedule


class FiscalInvoice(Base):
    __tablename__ = "tesoreria_facturas"

    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    tenant_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    empresa_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("tesoreria_empresas.id", ondelete="CASCADE"),
        nullable=False,
    )
    modo: Mapped[str] = mapped_column(String(16), nullable=False)  # compra | venta
    orden_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("tesoreria_ordenes.id", ondelete="SET NULL"), nullable=True
    )
    caso_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("casos.id", ondelete="SET NULL"), nullable=True
    )
    numero_factura: Mapped[str] = mapped_column(String(64), nullable=False)
    numero_control: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    fecha_emision: Mapped[date] = mapped_column(Date, nullable=False)
    fecha_vencimiento: Mapped[date | None] = mapped_column(Date, nullable=True)
    emisor_nombre: Mapped[str] = mapped_column(String(200), nullable=False)
    emisor_rif: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    emisor_direccion: Mapped[str] = mapped_column(Text, nullable=False, default="")
    receptor_nombre: Mapped[str] = mapped_column(String(200), nullable=False)
    receptor_rif: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    receptor_direccion: Mapped[str] = mapped_column(Text, nullable=False, default="")
    moneda: Mapped[str] = mapped_column(String(8), nullable=False, default="VES")
    alicuota_iva: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False, default=Decimal("16.00")
    )
    subtotal_gravado: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False, default=Decimal("0")
    )
    subtotal_exento: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False, default=Decimal("0")
    )
    monto_iva: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=Decimal("0"))
    total: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=Decimal("0"))
    saldo_pendiente: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False, default=Decimal("0")
    )
    estado_pago: Mapped[str] = mapped_column(String(20), nullable=False, default="pendiente")
    condicion_pago: Mapped[str] = mapped_column(String(16), nullable=False, default="contado")
    cantidad_cuotas: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    porcentaje_pago_inicial: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False, default=Decimal("0")
    )
    monto_pago_inicial: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False, default=Decimal("0")
    )
    items: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False, default=list)
    campos_dinamicos: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    pie_legal: Mapped[str] = mapped_column(Text, nullable=False, default="")
    documento_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("documentos.id", ondelete="SET NULL"),
        nullable=True,
    )
    creado_por: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    documento: Mapped[Document | None] = relationship(lazy="joined")
    orden: Mapped[TreasuryOrder | None] = relationship(
        foreign_keys=[orden_id], viewonly=True, lazy="joined"
    )
    notas_entrega_rel: Mapped[list[DeliveryNote]] = relationship(
        foreign_keys="DeliveryNote.factura_id", viewonly=True, lazy="selectin"
    )

    @property
    def documento_categoria_nombre(self) -> str | None:
        if self.documento and self.documento.categoria:
            return self.documento.categoria.nombre
        return None

    @property
    def orden_codigo(self) -> str | None:
        return self.orden.codigo if self.orden else None

    @property
    def plan_cuotas(self) -> list[dict[str, Any]]:
        return build_credit_schedule(
            total=self.total,
            saldo_pendiente=self.saldo_pendiente,
            estado_pago=self.estado_pago,
            condicion_pago=self.condicion_pago,
            porcentaje_pago_inicial=self.porcentaje_pago_inicial,
            monto_pago_inicial=self.monto_pago_inicial,
            cantidad_cuotas=self.cantidad_cuotas,
            fecha_emision=self.fecha_emision,
            fecha_vencimiento=self.fecha_vencimiento,
        )

    def _active_delivery_note(self) -> DeliveryNote | None:
        if not self.notas_entrega_rel:
            return None
        for note in reversed(self.notas_entrega_rel):
            if note.estado not in ("anulada", "devuelta"):
                return note
        return self.notas_entrega_rel[-1]

    @property
    def nota_entrega_id(self) -> UUID | None:
        note = self._active_delivery_note()
        return note.id if note else None

    @property
    def nota_entrega_numero(self) -> str | None:
        note = self._active_delivery_note()
        return note.numero_nota if note else None

    @property
    def nota_entrega_estado(self) -> str | None:
        note = self._active_delivery_note()
        return note.estado if note else None

    @property
    def nota_entrega_autorizada(self) -> bool | None:
        note = self._active_delivery_note()
        return note.autorizada if note else None


class JournalEntry(Base):
    __tablename__ = "tesoreria_asientos"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "empresa_id", "numero", name="uq_tesoreria_asientos_emp_numero"
        ),
    )

    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    tenant_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    empresa_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("tesoreria_empresas.id", ondelete="CASCADE"),
        nullable=False,
    )
    numero: Mapped[int] = mapped_column(Integer, nullable=False)
    fecha: Mapped[date] = mapped_column(Date, nullable=False)
    proceso: Mapped[str] = mapped_column(String(40), nullable=False)
    descripcion: Mapped[str] = mapped_column(String(256), nullable=False)
    referencia_tipo: Mapped[str | None] = mapped_column(String(32), nullable=True)
    referencia_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True), nullable=True)
    referencia_codigo: Mapped[str | None] = mapped_column(String(64), nullable=True)
    total_debe: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False, default=Decimal("0")
    )
    total_haber: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False, default=Decimal("0")
    )
    creado_por: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    lineas: Mapped[list[JournalLine]] = relationship(
        back_populates="asiento", cascade="all, delete-orphan", lazy="selectin"
    )


class JournalLine(Base):
    __tablename__ = "tesoreria_asiento_lineas"

    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    tenant_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    empresa_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("tesoreria_empresas.id", ondelete="CASCADE"),
        nullable=False,
    )
    asiento_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("tesoreria_asientos.id", ondelete="CASCADE"),
        nullable=False,
    )
    cuenta_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("tesoreria_cuentas.id", ondelete="RESTRICT"),
        nullable=False,
    )
    descripcion: Mapped[str] = mapped_column(String(256), nullable=False, default="")
    debe: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=Decimal("0"))
    haber: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=Decimal("0"))

    asiento: Mapped[JournalEntry] = relationship(back_populates="lineas")
    cuenta: Mapped[Account] = relationship(lazy="joined")


class PaymentRecord(Base):
    __tablename__ = "tesoreria_pagos"

    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    tenant_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    empresa_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("tesoreria_empresas.id", ondelete="CASCADE"),
        nullable=False,
    )
    tipo: Mapped[str] = mapped_column(String(24), nullable=False)  # pago_proveedor | cobro_cliente
    factura_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("tesoreria_facturas.id", ondelete="RESTRICT"),
        nullable=False,
    )
    cuenta_banco_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("tesoreria_cuentas.id", ondelete="RESTRICT"),
        nullable=False,
    )
    fecha_pago: Mapped[date] = mapped_column(Date, nullable=False)
    monto: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    metodo: Mapped[str] = mapped_column(String(32), nullable=False, default="transferencia")
    referencia: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    banco_nombre: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    proveedor_nombre: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    proveedor_rif: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    proveedor_datos: Mapped[str | None] = mapped_column(Text, nullable=True)
    comprobante_file_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    comprobante_mime_type: Mapped[str | None] = mapped_column(String(120), nullable=True)
    comprobante_size_bytes: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    comprobante_storage_key: Mapped[str | None] = mapped_column(String(512), nullable=True)
    notas: Mapped[str | None] = mapped_column(Text, nullable=True)
    asiento_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("tesoreria_asientos.id", ondelete="SET NULL"),
        nullable=True,
    )
    presupuesto_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("tesoreria_presupuestos.id", ondelete="SET NULL"),
        nullable=True,
    )
    cuota_numero: Mapped[int | None] = mapped_column(Integer, nullable=True)
    creado_por: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    factura: Mapped[FiscalInvoice] = relationship(lazy="joined")
    cuenta_banco: Mapped[Account] = relationship(lazy="joined")
    presupuesto: Mapped[SupplierBudget | None] = relationship(lazy="joined")


class TreasuryCompany(Base):
    __tablename__ = "tesoreria_empresas"
    __table_args__ = (
        UniqueConstraint("tenant_id", "nombre", name="uq_tesoreria_empresas_tenant_nombre"),
    )

    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    tenant_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    nombre: Mapped[str] = mapped_column(String(200), nullable=False)
    rif: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    direccion_fiscal: Mapped[str] = mapped_column(Text, nullable=False, default="")
    telefono: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    correo: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    moneda: Mapped[str] = mapped_column(String(8), nullable=False, default="VES")
    activa: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class BankAccount(Base):
    __tablename__ = "tesoreria_bancos"

    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    tenant_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    empresa_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("tesoreria_empresas.id", ondelete="SET NULL"),
        nullable=True,
    )
    cuenta_contable_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("tesoreria_cuentas.id", ondelete="RESTRICT"),
        nullable=False,
    )
    banco_nombre: Mapped[str] = mapped_column(String(160), nullable=False)
    numero_cuenta: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    tipo_cuenta: Mapped[str] = mapped_column(String(24), nullable=False, default="corriente")
    titular: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    moneda: Mapped[str] = mapped_column(String(8), nullable=False, default="VES")
    saldo_inicial: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False, default=Decimal("0")
    )
    activa: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    empresa: Mapped[TreasuryCompany | None] = relationship(lazy="joined")
    cuenta_contable: Mapped[Account] = relationship(lazy="joined")


class BankMovement(Base):
    __tablename__ = "tesoreria_movimientos_bancarios"

    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    tenant_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    empresa_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("tesoreria_empresas.id", ondelete="CASCADE"),
        nullable=False,
    )
    banco_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("tesoreria_bancos.id", ondelete="RESTRICT"),
        nullable=False,
    )
    banco_destino_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("tesoreria_bancos.id", ondelete="RESTRICT"),
        nullable=True,
    )
    tipo: Mapped[str] = mapped_column(String(24), nullable=False)  # deposito|retiro|transferencia
    fecha: Mapped[date] = mapped_column(Date, nullable=False)
    monto: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    referencia: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    descripcion: Mapped[str] = mapped_column(String(256), nullable=False, default="")
    cuenta_contrapartida_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("tesoreria_cuentas.id", ondelete="SET NULL"), nullable=True
    )
    asiento_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("tesoreria_asientos.id", ondelete="SET NULL"),
        nullable=True,
    )
    creado_por: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    banco: Mapped[BankAccount] = relationship(foreign_keys=[banco_id], lazy="joined")
    banco_destino: Mapped[BankAccount | None] = relationship(
        foreign_keys=[banco_destino_id], lazy="joined"
    )


class SupplierBudget(Base):
    __tablename__ = "tesoreria_presupuestos"

    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    tenant_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    empresa_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("tesoreria_empresas.id", ondelete="CASCADE"),
        nullable=False,
    )
    nombre: Mapped[str] = mapped_column(String(200), nullable=False)
    periodo: Mapped[str] = mapped_column(String(40), nullable=False)
    categoria: Mapped[str] = mapped_column(String(80), nullable=False, default="Proveedores")
    moneda: Mapped[str] = mapped_column(String(8), nullable=False, default="VES")
    monto_asignado: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False, default=Decimal("0")
    )
    monto_ejecutado: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False, default=Decimal("0")
    )
    fecha_inicio: Mapped[date] = mapped_column(Date, nullable=False)
    fecha_fin: Mapped[date | None] = mapped_column(Date, nullable=True)
    estado: Mapped[str] = mapped_column(String(20), nullable=False, default="activo")
    notas: Mapped[str | None] = mapped_column(Text, nullable=True)
    creado_por: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    empresa: Mapped[TreasuryCompany] = relationship(lazy="joined")


class DeliveryNote(Base):
    __tablename__ = "tesoreria_notas_entrega"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "empresa_id", "numero_nota", name="uq_tesoreria_notas_emp_numero"
        ),
    )

    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    tenant_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    empresa_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("tesoreria_empresas.id", ondelete="CASCADE"),
        nullable=False,
    )
    modo: Mapped[str] = mapped_column(String(16), nullable=False)  # compra | venta
    numero_nota: Mapped[str] = mapped_column(String(64), nullable=False)
    orden_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("tesoreria_ordenes.id", ondelete="SET NULL"), nullable=True
    )
    factura_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("tesoreria_facturas.id", ondelete="SET NULL"),
        nullable=True,
    )
    caso_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("casos.id", ondelete="SET NULL"), nullable=True
    )
    contraparte_nombre: Mapped[str] = mapped_column(String(200), nullable=False)
    contraparte_rif: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    direccion_entrega: Mapped[str] = mapped_column(Text, nullable=False, default="")
    transportista: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    recibido_por: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    fecha_emision: Mapped[date] = mapped_column(Date, nullable=False)
    fecha_entrega: Mapped[date | None] = mapped_column(Date, nullable=True)
    estado: Mapped[str] = mapped_column(String(20), nullable=False, default="pendiente")
    afecta_inventario: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    requiere_autorizacion: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    autorizada: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    autorizado_por: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    autorizado_por_nombre: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    autorizado_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    items: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False, default=list)
    observaciones: Mapped[str | None] = mapped_column(Text, nullable=True)
    documento_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("documentos.id", ondelete="SET NULL"), nullable=True
    )
    creado_por: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    documento: Mapped[Document | None] = relationship(lazy="joined")
    orden_rel: Mapped[TreasuryOrder | None] = relationship(
        foreign_keys=[orden_id], viewonly=True, lazy="joined"
    )
    factura_rel: Mapped[FiscalInvoice | None] = relationship(
        foreign_keys=[factura_id], viewonly=True, lazy="joined"
    )

    @property
    def documento_categoria_nombre(self) -> str | None:
        if self.documento and self.documento.categoria:
            return self.documento.categoria.nombre
        return None

    @property
    def orden_codigo(self) -> str | None:
        return self.orden_rel.codigo if self.orden_rel else None

    @property
    def numero_factura(self) -> str | None:
        return self.factura_rel.numero_factura if self.factura_rel else None
