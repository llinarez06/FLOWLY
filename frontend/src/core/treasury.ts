/** Tipos y utilidades del módulo Pagos y tesorería (inventario, facturación fiscal y contabilidad). */

export type TreasuryMode = 'compra' | 'venta';
export type PaymentCondition = 'contado' | 'credito' | 'cashea';
export type AccountType = 'activo' | 'pasivo' | 'patrimonio' | 'ingreso' | 'gasto';
export type AccountNature = 'deudora' | 'acreedora';
export type PaymentMethod =
  | 'pago_movil'
  | 'transferencia'
  | 'efectivo'
  | 'binance'
  | 'zelle'
  | 'punto_venta'
  | 'tarjeta'
  | 'cheque'
  | 'cashea';
export type MappingProcess =
  | 'compra'
  | 'pago_proveedor'
  | 'venta'
  | 'costo_venta'
  | 'cobro_cliente'
  | 'ajuste_inventario';

export type TreasurySummary = {
  moneda: string;
  cxp_pendiente: string;
  cxp_facturas_abiertas: number;
  cxc_pendiente: string;
  cxc_facturas_abiertas: number;
  inventario_valor: string;
  inventario_productos: number;
  inventario_stock_bajo: number;
  saldo_bancos_caja: string;
  ordenes_compra_pendientes: number;
  ordenes_venta_pendientes: number;
  asientos_total: number;
  presupuesto_asignado?: string;
  presupuesto_ejecutado?: string;
  presupuesto_disponible?: string;
  bancos_activos?: number;
};

export type Account = {
  id: string;
  codigo: string;
  nombre: string;
  tipo: AccountType;
  naturaleza: AccountNature;
  es_banco_caja: boolean;
  moneda: string;
  activa: boolean;
  debe_total: string;
  haber_total: string;
  saldo: string;
};

export type AccountingMapping = {
  id: string;
  proceso: MappingProcess;
  descripcion: string;
  cuenta_debe_id: string;
  cuenta_debe_codigo: string;
  cuenta_debe_nombre: string;
  cuenta_haber_id: string;
  cuenta_haber_codigo: string;
  cuenta_haber_nombre: string;
  cuenta_impuesto_id: string | null;
  cuenta_impuesto_codigo: string | null;
  cuenta_impuesto_nombre: string | null;
  activo: boolean;
};

export type DynamicInvoiceField = {
  key: string;
  label: string;
  type: 'text' | 'number' | 'date';
  required: boolean;
  default_value: string;
};

export type FiscalConfig = {
  id: string;
  razon_social: string;
  rif: string;
  direccion_fiscal: string;
  telefono: string;
  prefijo_factura: string;
  serie_control: string;
  siguiente_numero: number;
  siguiente_control: number;
  alicuota_iva: string;
  moneda_defecto: string;
  pie_legal: string;
  campos_dinamicos: DynamicInvoiceField[];
};

export type TaxCondition = 'exento' | 'gravable';
export type BranchType = 'sucursal' | 'tienda' | 'punto_venta';

export const BRANCH_TYPE_LABEL: Record<BranchType, string> = {
  sucursal: 'Sucursal',
  tienda: 'Tienda',
  punto_venta: 'Punto de venta',
};

export type Branch = {
  id: string;
  empresa_id: string;
  empresa_nombre: string;
  almacen_id?: string | null;
  almacen_nombre?: string | null;
  almacen_ubicacion?: string | null;
  codigo: string;
  nombre: string;
  tipo: BranchType;
  ubicacion: string;
  telefono: string;
  responsable: string;
  activa: boolean;
  usuarios_count: number;
  created_at: string;
  updated_at: string;
};

export type Warehouse = {
  id: string;
  empresa_id: string;
  empresa_nombre: string;
  codigo: string;
  nombre: string;
  ubicacion: string;
  descripcion: string | null;
  activo: boolean;
  productos_count: number;
  created_at: string;
  updated_at: string;
};

export type Product = {
  id: string;
  sku: string;
  nombre: string;
  descripcion: string | null;
  categoria: string;
  unidad: string;
  almacen_id: string | null;
  almacen_nombre: string | null;
  almacen_ubicacion: string | null;
  stock_actual: string;
  stock_minimo: string;
  costo_unitario: string;
  precio_venta: string;
  condicion_fiscal: TaxCondition;
  porcentaje_retencion: string;
  aplica_iva: boolean;
  activo: boolean;
  created_at: string;
  updated_at: string;
};

export type InventoryMovement = {
  id: string;
  producto_id: string;
  producto_sku: string;
  producto_nombre: string;
  tipo:
    | 'entrada_compra'
    | 'salida_venta'
    | 'ajuste_entrada'
    | 'ajuste_salida'
    | 'devolucion_entrada'
    | 'devolucion_salida';
  cantidad: string;
  costo_unitario: string;
  valor_total: string;
  stock_resultante: string;
  referencia_tipo: string | null;
  referencia_codigo: string | null;
  notas: string | null;
  created_at: string;
};

export type OrderItemLine = {
  producto_id: string;
  sku: string;
  nombre: string;
  unidad: string;
  cantidad: string;
  precio_unitario: string;
  costo_unitario: string;
  aplica_iva: boolean;
  subtotal: string;
  iva: string;
  total: string;
};

export type CreditInstallment = {
  numero: number;
  etiqueta: string;
  fecha_vencimiento: string;
  monto: string;
  monto_pagado: string;
  saldo_pendiente: string;
  estado: 'pendiente' | 'parcial' | 'pagada';
};

export type TreasuryOrder = {
  id: string;
  modo: TreasuryMode;
  codigo: string;
  caso_id: string | null;
  contraparte_nombre: string;
  contraparte_rif: string;
  fecha_emision: string;
  fecha_vencimiento: string | null;
  estado: 'pendiente' | 'facturada' | 'anulada';
  moneda: string;
  subtotal: string;
  monto_exento: string;
  monto_iva: string;
  total: string;
  condicion_pago?: PaymentCondition;
  cantidad_cuotas?: number;
  porcentaje_pago_inicial?: string;
  monto_pago_inicial?: string;
  factura_id?: string | null;
  numero_factura?: string | null;
  factura_estado_pago?: 'pendiente' | 'parcial' | 'pagada' | 'anulada' | null;
  factura_saldo_pendiente?: string | null;
  nota_entrega_id?: string | null;
  numero_nota_entrega?: string | null;
  nota_entrega_estado?: DeliveryNoteStatus | null;
  nota_entrega_autorizada?: boolean | null;
  items: OrderItemLine[];
  notas: string | null;
  created_at: string;
  updated_at: string;
};

export type FiscalInvoice = {
  id: string;
  modo: TreasuryMode;
  orden_id: string | null;
  orden_codigo?: string | null;
  caso_id: string | null;
  numero_factura: string;
  numero_control: string;
  fecha_emision: string;
  fecha_vencimiento: string | null;
  emisor_nombre: string;
  emisor_rif: string;
  emisor_direccion: string;
  receptor_nombre: string;
  receptor_rif: string;
  receptor_direccion: string;
  moneda: string;
  alicuota_iva: string;
  subtotal_gravado: string;
  subtotal_exento: string;
  monto_iva: string;
  total: string;
  saldo_pendiente: string;
  estado_pago: 'pendiente' | 'parcial' | 'pagada' | 'anulada';
  condicion_pago?: PaymentCondition;
  cantidad_cuotas?: number;
  porcentaje_pago_inicial?: string;
  monto_pago_inicial?: string;
  plan_cuotas?: CreditInstallment[];
  nota_entrega_id?: string | null;
  nota_entrega_numero?: string | null;
  nota_entrega_estado?: DeliveryNoteStatus | null;
  nota_entrega_autorizada?: boolean | null;
  items: OrderItemLine[];
  campos_dinamicos: Record<string, string | number>;
  pie_legal: string;
  documento_id?: string | null;
  documento_categoria_nombre?: string | null;
  created_at: string;
};

export type PaymentRecord = {
  id: string;
  tipo: 'pago_proveedor' | 'cobro_cliente';
  factura_id: string;
  orden_id?: string | null;
  orden_codigo?: string | null;
  numero_factura: string;
  contraparte_nombre: string;
  cuenta_banco_id: string;
  cuenta_banco_codigo: string;
  cuenta_banco_nombre: string;
  presupuesto_id?: string | null;
  presupuesto_nombre?: string | null;
  cuota_numero?: number | null;
  etiqueta_cuota?: string | null;
  fecha_pago: string;
  monto: string;
  metodo: PaymentMethod;
  referencia: string;
  banco_nombre?: string;
  proveedor_nombre?: string;
  proveedor_rif?: string;
  proveedor_datos?: string | null;
  comprobante_file_name?: string | null;
  comprobante_mime_type?: string | null;
  comprobante_size_bytes?: number | null;
  tiene_comprobante?: boolean;
  notas: string | null;
  asiento_id: string | null;
  created_at: string;
};

export type TreasuryCompany = {
  id: string;
  nombre: string;
  rif: string;
  direccion_fiscal: string;
  telefono: string;
  correo: string;
  moneda: string;
  activa: boolean;
  created_at: string;
};

export type BankAccountType = 'corriente' | 'ahorro' | 'caja' | 'divisas';
export type BankMovementType = 'deposito' | 'retiro' | 'transferencia';

export type BankAccount = {
  id: string;
  empresa_id: string | null;
  empresa_nombre: string | null;
  cuenta_contable_id: string;
  cuenta_contable_codigo: string;
  cuenta_contable_nombre: string;
  banco_nombre: string;
  numero_cuenta: string;
  tipo_cuenta: BankAccountType;
  titular: string;
  moneda: string;
  saldo_inicial: string;
  saldo_actual: string;
  activa: boolean;
  created_at: string;
};

export type BankMovement = {
  id: string;
  banco_id: string;
  banco_nombre: string;
  banco_destino_id: string | null;
  banco_destino_nombre: string | null;
  tipo: BankMovementType;
  fecha: string;
  monto: string;
  referencia: string;
  descripcion: string;
  asiento_id: string | null;
  created_at: string;
};

export type SupplierBudget = {
  id: string;
  empresa_id: string;
  empresa_nombre: string;
  empresa_rif: string;
  nombre: string;
  periodo: string;
  categoria: string;
  moneda: string;
  monto_asignado: string;
  monto_ejecutado: string;
  monto_disponible: string;
  porcentaje_ejecutado: number;
  fecha_inicio: string;
  fecha_fin: string | null;
  estado: 'activo' | 'cerrado';
  notas: string | null;
  created_at: string;
};

export const BANK_ACCOUNT_TYPE_LABEL: Record<BankAccountType, string> = {
  corriente: 'Cuenta corriente',
  ahorro: 'Cuenta de ahorro',
  caja: 'Caja / Efectivo',
  divisas: 'Cuenta en divisas',
};

export const BANK_MOVEMENT_LABEL: Record<
  BankMovementType,
  { label: string; pill: string; sign: string }
> = {
  deposito: { label: 'Depósito / Ingreso', pill: 'ok', sign: '+' },
  retiro: { label: 'Retiro / Egreso', pill: 'alert', sign: '-' },
  transferencia: { label: 'Transferencia entre bancos', pill: 'progress', sign: '⇄' },
};

export type DeliveryNoteStatus =
  | 'pendiente'
  | 'en_transito'
  | 'entregada'
  | 'devuelta'
  | 'anulada';

export type DeliveryNoteItem = {
  producto_id: string | null;
  sku: string;
  nombre: string;
  unidad: string;
  cantidad: string;
  observacion: string;
};

export type DeliveryNote = {
  id: string;
  modo: TreasuryMode;
  numero_nota: string;
  orden_id: string | null;
  orden_codigo?: string | null;
  factura_id: string | null;
  numero_factura?: string | null;
  caso_id: string | null;
  contraparte_nombre: string;
  contraparte_rif: string;
  direccion_entrega: string;
  transportista: string;
  recibido_por: string;
  fecha_emision: string;
  fecha_entrega: string | null;
  estado: DeliveryNoteStatus;
  afecta_inventario: boolean;
  requiere_autorizacion?: boolean;
  autorizada?: boolean;
  autorizado_por?: string | null;
  autorizado_por_nombre?: string;
  autorizado_at?: string | null;
  items: DeliveryNoteItem[];
  observaciones: string | null;
  documento_id?: string | null;
  documento_categoria_nombre?: string | null;
  created_at: string;
  updated_at: string;
};

export const DELIVERY_STATUS_META: Record<DeliveryNoteStatus, { label: string; pill: string }> = {
  pendiente: { label: 'Pendiente', pill: 'alert' },
  en_transito: { label: 'En tránsito', pill: 'progress' },
  entregada: { label: 'Entregada', pill: 'ok' },
  devuelta: { label: 'Devuelta', pill: 'reject' },
  anulada: { label: 'Anulada', pill: 'reject' },
};

export type JournalLine = {
  id: string;
  cuenta_id: string;
  cuenta_codigo: string;
  cuenta_nombre: string;
  descripcion: string;
  debe: string;
  haber: string;
};

export type JournalEntry = {
  id: string;
  numero: number;
  fecha: string;
  proceso: string;
  descripcion: string;
  referencia_tipo: string | null;
  referencia_codigo: string | null;
  total_debe: string;
  total_haber: string;
  created_at: string;
  lineas: JournalLine[];
};

export const ACCOUNT_TYPE_LABEL: Record<AccountType, string> = {
  activo: 'Activo',
  pasivo: 'Pasivo',
  patrimonio: 'Patrimonio',
  ingreso: 'Ingreso',
  gasto: 'Gasto / Costo',
};

export const PROCESS_LABEL: Record<MappingProcess, string> = {
  compra: 'Compra a proveedor (inventario + CxP)',
  pago_proveedor: 'Pago a proveedor (CxP → Banco/Caja)',
  venta: 'Venta como proveedor (CxC + Ingresos)',
  costo_venta: 'Costo de ventas (rebaja inventario)',
  cobro_cliente: 'Cobro de cliente (Banco/Caja → CxC)',
  ajuste_inventario: 'Ajuste manual de inventario',
};

export const METHOD_LABEL: Record<PaymentMethod, string> = {
  pago_movil: 'Pago Móvil',
  transferencia: 'Transferencia bancaria',
  efectivo: 'Efectivo',
  binance: 'Binance',
  zelle: 'Zelle',
  punto_venta: 'Punto de venta',
  tarjeta: 'Tarjeta',
  cheque: 'Cheque',
  cashea: 'Cashea',
};

export type PosCheckoutResponse = {
  order: TreasuryOrder;
  invoice: FiscalInvoice;
  payment: PaymentRecord | null;
  sucursal_id: string | null;
  sucursal_nombre: string | null;
  almacen_id: string | null;
  almacen_nombre: string | null;
  stock_rebajado: boolean;
};

export const MOVEMENT_LABEL: Record<
  InventoryMovement['tipo'],
  { label: string; pill: string; sign: string }
> = {
  entrada_compra: { label: 'Entrada por compra', pill: 'ok', sign: '+' },
  salida_venta: { label: 'Salida por venta', pill: 'progress', sign: '-' },
  ajuste_entrada: { label: 'Ajuste entrada', pill: 'ok', sign: '+' },
  ajuste_salida: { label: 'Ajuste salida', pill: 'alert', sign: '-' },
  devolucion_entrada: { label: 'Devolución (reingreso)', pill: 'ok', sign: '+' },
  devolucion_salida: { label: 'Devolución a proveedor', pill: 'alert', sign: '-' },
};

export function toNum(value: string | number | null | undefined): number {
  const n = Number(value ?? 0);
  return Number.isFinite(n) ? n : 0;
}

export function fmtMoney(value: string | number | null | undefined, currency = 'VES'): string {
  const n = toNum(value);
  const formatted = n.toLocaleString('es-VE', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
  return currency === 'VES' ? `Bs ${formatted}` : `${currency} ${formatted}`;
}

export function fmtQty(value: string | number | null | undefined): string {
  const n = toNum(value);
  return n.toLocaleString('es-VE', {
    minimumFractionDigits: Number.isInteger(n) ? 0 : 2,
    maximumFractionDigits: 3,
  });
}
