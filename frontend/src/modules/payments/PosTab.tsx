import { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { ApiError, apiPost } from '../../core/api';
import { toast } from '../../core/toast';
import { isoDayFromToday } from '../../core/ops';
import type { Case } from '../../core/taxonomy';
import {
  BRANCH_TYPE_LABEL,
  METHOD_LABEL,
  fmtMoney,
  fmtQty,
  toNum,
  type Account,
  type BankAccount,
  type Branch,
  type FiscalConfig,
  type FiscalInvoice,
  type PaymentCondition,
  type PaymentMethod,
  type PosCheckoutResponse,
  type Product,
  type Warehouse,
} from '../../core/treasury';
import { Icon } from '../../components/Icon';

type Props = {
  companyId: string;
  companyName: string;
  currency: string;
  userBranchId?: string | null;
  branches: Branch[];
  warehouses: Warehouse[];
  products: Product[];
  cases: Case[];
  banks: BankAccount[];
  accounts: Account[];
  fiscalConfig: FiscalConfig | null;
  canSell?: boolean;
  onRefresh: () => Promise<void>;
  onNotice: (msg: string) => void;
  onOpenInvoice: (inv: FiscalInvoice) => void;
  onGoToCxc: () => void;
};

type CartItem = {
  producto_id: string;
  cantidad: number;
};

function extractCaseRif(item: Case): string {
  const d = item.datos ?? {};
  for (const key of ['rif', 'RIF', 'cedula', 'identificacion', 'documento']) {
    const v = d[key];
    if (typeof v === 'string' && v.trim()) return v.trim();
  }
  return '';
}

const POS_METHODS: PaymentMethod[] = [
  'efectivo',
  'pago_movil',
  'punto_venta',
  'cashea',
  'zelle',
  'binance',
  'transferencia',
  'tarjeta',
  'cheque',
];

export function PosTab({
  companyId,
  companyName,
  currency,
  userBranchId,
  branches,
  warehouses,
  products,
  cases,
  banks,
  accounts,
  fiscalConfig,
  canSell = true,
  onRefresh,
  onNotice,
  onOpenInvoice,
  onGoToCxc,
}: Props) {
  const activeBranches = useMemo(() => branches.filter((b) => b.activa), [branches]);
  const activeWarehouses = useMemo(() => warehouses.filter((w) => w.activo), [warehouses]);
  const lockedBranch = useMemo(
    () => (userBranchId ? activeBranches.find((b) => b.id === userBranchId) ?? null : null),
    [activeBranches, userBranchId],
  );

  const [selectedBranchId, setSelectedBranchId] = useState<string>(() => userBranchId ?? '');
  const [selectedWarehouseId, setSelectedWarehouseId] = useState<string>('');
  const [search, setSearch] = useState('');
  const [categoryFilter, setCategoryFilter] = useState('');
  const [onlyInStock, setOnlyInStock] = useState(true);

  const [cart, setCart] = useState<CartItem[]>([]);
  const [customerSearch, setCustomerSearch] = useState('');
  const [selectedCaseId, setSelectedCaseId] = useState('');
  const [manualCustomer, setManualCustomer] = useState(false);
  const [manualName, setManualName] = useState('');
  const [manualRif, setManualRif] = useState('');

  const [condition, setCondition] = useState<PaymentCondition>('contado');
  const [initialPct, setInitialPct] = useState('40');
  const [installments, setInstallments] = useState('3');
  const [dueDate, setDueDate] = useState(() => isoDayFromToday(30));
  const [collectInitialNow, setCollectInitialNow] = useState(true);
  const [method, setMethod] = useState<PaymentMethod>('efectivo');
  const [bankId, setBankId] = useState('');
  const [reference, setReference] = useState('');
  const [notes, setNotes] = useState('');

  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [lastSale, setLastSale] = useState<PosCheckoutResponse | null>(null);

  // Sincroniza sucursal / almacén activo
  useEffect(() => {
    if (lockedBranch) {
      setSelectedBranchId(lockedBranch.id);
      if (lockedBranch.almacen_id) {
        setSelectedWarehouseId(lockedBranch.almacen_id);
      }
      return;
    }
    if (selectedBranchId && !activeBranches.some((b) => b.id === selectedBranchId)) {
      setSelectedBranchId(activeBranches[0]?.id ?? '');
    } else if (!selectedBranchId && activeBranches.length > 0) {
      setSelectedBranchId(activeBranches[0]!.id);
    }
  }, [lockedBranch, activeBranches, selectedBranchId]);

  const activeBranch = useMemo(
    () => lockedBranch ?? activeBranches.find((b) => b.id === selectedBranchId) ?? null,
    [lockedBranch, activeBranches, selectedBranchId],
  );

  const lockedWarehouseId = lockedBranch?.almacen_id ?? null;

  useEffect(() => {
    if (lockedWarehouseId) {
      setSelectedWarehouseId(lockedWarehouseId);
      return;
    }
    if (activeBranch?.almacen_id) {
      setSelectedWarehouseId(activeBranch.almacen_id);
    } else if (
      selectedWarehouseId &&
      !activeWarehouses.some((w) => w.id === selectedWarehouseId)
    ) {
      setSelectedWarehouseId('');
    }
  }, [lockedWarehouseId, activeBranch, activeWarehouses, selectedWarehouseId]);

  const effectiveWarehouseId = lockedWarehouseId ?? (selectedWarehouseId || null);

  // Limpia ítems del carrito si el usuario cambia a otro almacén que no tiene ese producto
  useEffect(() => {
    if (!effectiveWarehouseId) return;
    const allowedIds = new Set(
      products
        .filter((p) => p.activo && p.almacen_id === effectiveWarehouseId)
        .map((p) => p.id),
    );
    setCart((prev) => {
      const next = prev.filter((it) => allowedIds.has(it.producto_id));
      return next.length === prev.length ? prev : next;
    });
  }, [effectiveWarehouseId, products]);

  const bankOptions = useMemo(() => {
    const activeBanks = banks.filter((b) => b.activa);
    if (activeBanks.length > 0) {
      return activeBanks.map((b) => ({
        id: b.cuenta_contable_id,
        label: `${b.banco_nombre} (${b.numero_cuenta || b.moneda})`,
      }));
    }
    return accounts
      .filter((a) => a.activa && (a.es_banco_caja || a.codigo.startsWith('1.1.01') || a.codigo.startsWith('1.1.02')))
      .map((a) => ({
        id: a.id,
        label: `${a.codigo} · ${a.nombre}`,
      }));
  }, [banks, accounts]);

  useEffect(() => {
    if (!bankId && bankOptions.length > 0) {
      setBankId(bankOptions[0]!.id);
    } else if (bankId && bankOptions.length > 0 && !bankOptions.some((b) => b.id === bankId)) {
      setBankId(bankOptions[0]!.id);
    }
  }, [bankId, bankOptions]);

  const productById = useMemo(() => new Map(products.map((p) => [p.id, p])), [products]);
  const cartQtyMap = useMemo(() => new Map(cart.map((c) => [c.producto_id, c.cantidad])), [cart]);

  const warehouseProducts = useMemo(() => {
    return products.filter((p) => {
      if (!p.activo) return false;
      if (effectiveWarehouseId && p.almacen_id !== effectiveWarehouseId) return false;
      return true;
    });
  }, [products, effectiveWarehouseId]);

  const categories = useMemo(() => {
    const set = new Set<string>();
    for (const p of warehouseProducts) {
      if (p.categoria) set.add(p.categoria);
    }
    return Array.from(set).sort((a, b) => a.localeCompare(b));
  }, [warehouseProducts]);

  const visibleProducts = useMemo(() => {
    const q = search.trim().toLowerCase();
    return warehouseProducts.filter((p) => {
      if (onlyInStock && toNum(p.stock_actual) <= 0) return false;
      if (categoryFilter && p.categoria !== categoryFilter) return false;
      if (!q) return true;
      return (
        p.sku.toLowerCase().includes(q) ||
        p.nombre.toLowerCase().includes(q) ||
        (p.categoria || '').toLowerCase().includes(q)
      );
    });
  }, [warehouseProducts, onlyInStock, categoryFilter, search]);

  const sortedCases = useMemo(() => {
    const q = customerSearch.trim().toLowerCase();
    const filtered = cases.filter((c) => {
      if (!q) return true;
      const rif = extractCaseRif(c).toLowerCase();
      return (
        c.nombre.toLowerCase().includes(q) ||
        c.codigo.toLowerCase().includes(q) ||
        rif.includes(q) ||
        (c.definicion_nombre || '').toLowerCase().includes(q)
      );
    });
    return [...filtered].sort((a, b) => {
      const aCli = (a.definicion_nombre || '').toLowerCase().includes('cliente') ? 0 : 1;
      const bCli = (b.definicion_nombre || '').toLowerCase().includes('cliente') ? 0 : 1;
      if (aCli !== bCli) return aCli - bCli;
      return a.nombre.localeCompare(b.nombre);
    });
  }, [cases, customerSearch]);

  const selectedCase = useMemo(
    () => cases.find((c) => c.id === selectedCaseId) ?? null,
    [cases, selectedCaseId],
  );

  const ivaRate = toNum(fiscalConfig?.alicuota_iva ?? 16) / 100;

  const totals = useMemo(() => {
    let gravado = 0;
    let exento = 0;
    let iva = 0;
    let units = 0;
    for (const item of cart) {
      const p = productById.get(item.producto_id);
      if (!p) continue;
      const sub = item.cantidad * toNum(p.precio_venta);
      const lineIva = p.aplica_iva ? sub * ivaRate : 0;
      if (p.aplica_iva) gravado += sub;
      else exento += sub;
      iva += lineIva;
      units += item.cantidad;
    }
    const total = Math.round((gravado + exento + iva) * 100) / 100;
    const pct = Math.min(99.99, Math.max(0, toNum(initialPct)));
    const cuotas = Math.max(1, Math.min(60, Math.round(toNum(installments) || 1)));
    const inicial =
      condition === 'contado' ? total : Math.round((total * pct) / 100 * 100) / 100;
    const financiado = Math.max(0, Math.round((total - inicial) * 100) / 100);
    const porCuota = cuotas > 0 ? Math.round((financiado / cuotas) * 100) / 100 : 0;
    return {
      gravado,
      exento,
      iva,
      total,
      units,
      pct,
      cuotas,
      inicial,
      financiado,
      porCuota,
    };
  }, [cart, productById, ivaRate, condition, initialPct, installments]);

  const willCollectNow =
    condition === 'contado' || (collectInitialNow && totals.inicial > 0);
  const amountNow = condition === 'contado' ? totals.total : willCollectNow ? totals.inicial : 0;
  const pendingCxc = Math.max(0, Math.round((totals.total - amountNow) * 100) / 100);

  function addToCart(p: Product) {
    const stock = toNum(p.stock_actual);
    if (stock <= 0) return;
    setFormError(null);
    setCart((prev) => {
      const existing = prev.find((i) => i.producto_id === p.id);
      if (existing) {
        if (existing.cantidad + 1 > stock) {
          toast.error(`Stock máximo disponible para «${p.nombre}»: ${fmtQty(stock)}`);
          return prev;
        }
        return prev.map((i) =>
          i.producto_id === p.id ? { ...i, cantidad: i.cantidad + 1 } : i,
        );
      }
      return [...prev, { producto_id: p.id, cantidad: 1 }];
    });
  }

  function setCartQty(prodId: string, nextQty: number) {
    const p = productById.get(prodId);
    if (!p) return;
    const stock = toNum(p.stock_actual);
    if (nextQty <= 0) {
      setCart((prev) => prev.filter((i) => i.producto_id !== prodId));
      return;
    }
    const clamped = Math.min(stock, nextQty);
    setCart((prev) =>
      prev.map((i) => (i.producto_id === prodId ? { ...i, cantidad: clamped } : i)),
    );
  }

  function selectCondition(next: PaymentCondition) {
    setCondition(next);
    if (next === 'cashea') {
      setInitialPct('40');
      setInstallments('3');
      setCollectInitialNow(true);
      if (method === 'efectivo') setMethod('cashea');
    } else if (next === 'credito') {
      setInitialPct('30');
      setInstallments('3');
      setCollectInitialNow(true);
    } else if (method === 'cashea') {
      setMethod('efectivo');
    }
  }

  async function handleCheckout() {
    if (cart.length === 0) {
      setFormError('Agregue al menos un producto al carrito para registrar la venta.');
      return;
    }
    if (!manualCustomer && !selectedCaseId) {
      setFormError('Seleccione un cliente registrado en el sistema o active «Cliente sin expediente».');
      return;
    }
    if (manualCustomer && manualName.trim().length < 2) {
      setFormError('Indique el nombre del cliente.');
      return;
    }
    if (condition !== 'contado') {
      const pct = toNum(initialPct);
      const cuotas = Math.round(toNum(installments));
      if (pct < 0 || pct >= 100) {
        setFormError('El porcentaje de pago inicial debe estar entre 0% y menos de 100%.');
        return;
      }
      if (cuotas < 1 || cuotas > 60) {
        setFormError('Indique entre 1 y 60 cuotas.');
        return;
      }
    }

    setSubmitting(true);
    setFormError(null);
    try {
      const companyQuery = companyId ? `?empresa_id=${encodeURIComponent(companyId)}` : '';
      const res = await apiPost<PosCheckoutResponse>(`/treasury/pos/checkout${companyQuery}`, {
        sucursal_id: activeBranch?.id ?? null,
        almacen_id: effectiveWarehouseId,
        caso_id: !manualCustomer ? selectedCaseId : null,
        contraparte_nombre: manualCustomer ? manualName.trim() : selectedCase?.nombre ?? null,
        contraparte_rif: manualCustomer
          ? manualRif.trim()
          : selectedCase
            ? extractCaseRif(selectedCase)
            : '',
        items: cart.map((c) => ({
          producto_id: c.producto_id,
          cantidad: c.cantidad,
        })),
        condicion_pago: condition,
        metodo_pago: method,
        cuenta_banco_id: willCollectNow && bankId ? bankId : null,
        referencia: reference.trim(),
        porcentaje_pago_inicial: condition === 'contado' ? 0 : toNum(initialPct),
        cantidad_cuotas: condition === 'contado' ? 0 : Math.round(toNum(installments)),
        cobrar_inicial_ahora: condition === 'contado' ? true : collectInitialNow,
        fecha_vencimiento: condition === 'contado' ? null : dueDate || null,
        notas: notes.trim() || null,
      });

      setLastSale(res);
      setCart([]);
      setReference('');
      setNotes('');
      await onRefresh();
      const pending = toNum(res.invoice.saldo_pendiente);
      onNotice(
        `Venta POS ${res.invoice.numero_factura} registrada · inventario rebajado${
          pending > 0
            ? ` · saldo pendiente ${fmtMoney(pending, res.invoice.moneda)} en CxC y Cobros`
            : ' · cobrada al contado'
        }.`,
      );
    } catch (e) {
      const msg = e instanceof ApiError ? e.message : 'No se pudo completar la venta en caja';
      setFormError(msg);
      toast.error(msg, 'Error en POS / Caja');
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="stack">
      {/* Barra superior de contexto: Sucursal / Tienda y Almacén */}
      <div className="card pos-topbar">
        <div className="pos-context-left">
          <div className="pos-context-title">
            <span className="icon-circle" style={{ width: 36, height: 36 }}>
              <Icon name="shopping-cart" size={18} />
            </span>
            <div>
              <h3>Punto de Venta (POS / Caja)</h3>
              <p className="card-sub">
                {companyName || 'Empresa activa'} · Venta directa con rebaja inmediata de
                inventario y registro automático en CxC y Cobros.
              </p>
            </div>
          </div>
        </div>
        <div className="pos-context-controls">
          <div className="field compact-field">
            <label htmlFor="pos-branch">Sucursal / Tienda</label>
            {lockedBranch ? (
              <div className="pos-locked-pill">
                <Icon name="building-2" size={14} />
                <span>
                  {lockedBranch.codigo} · {lockedBranch.nombre}
                </span>
              </div>
            ) : (
              <select
                id="pos-branch"
                value={selectedBranchId}
                onChange={(e) => setSelectedBranchId(e.target.value)}
              >
                <option value="">— Todas las sucursales —</option>
                {activeBranches.map((b) => (
                  <option key={b.id} value={b.id}>
                    {b.codigo} · {b.nombre} ({BRANCH_TYPE_LABEL[b.tipo] ?? b.tipo})
                  </option>
                ))}
              </select>
            )}
          </div>

          <div className="field compact-field">
            <label htmlFor="pos-warehouse">Almacén de inventario</label>
            {lockedWarehouseId ? (
              <div className="pos-locked-pill">
                <Icon name="database" size={14} />
                <span>{lockedBranch?.almacen_nombre || 'Almacén asignado'}</span>
              </div>
            ) : (
              <select
                id="pos-warehouse"
                value={selectedWarehouseId}
                onChange={(e) => setSelectedWarehouseId(e.target.value)}
              >
                <option value="">— Todos los almacenes —</option>
                {activeWarehouses.map((w) => (
                  <option key={w.id} value={w.id}>
                    {w.codigo} · {w.nombre}
                  </option>
                ))}
              </select>
            )}
          </div>
        </div>
      </div>

      {/* Confirmación rápida de última venta POS */}
      {lastSale && (
        <div className="card pos-success-banner">
          <div>
            <strong>
              Venta POS {lastSale.invoice.numero_factura} emitida ({lastSale.order.codigo})
            </strong>
            <div className="cell-sub">
              Cliente: {lastSale.invoice.receptor_nombre} · Total:{' '}
              <strong>{fmtMoney(lastSale.invoice.total, lastSale.invoice.moneda)}</strong>
              {lastSale.payment && (
                <>
                  {' '}
                  · Cobrado en caja:{' '}
                  <strong>{fmtMoney(lastSale.payment.monto, lastSale.invoice.moneda)}</strong> (
                  {METHOD_LABEL[lastSale.payment.metodo] ?? lastSale.payment.metodo})
                </>
              )}
              {toNum(lastSale.invoice.saldo_pendiente) > 0 && (
                <>
                  {' '}
                  · Pendiente CxC:{' '}
                  <strong>
                    {fmtMoney(lastSale.invoice.saldo_pendiente, lastSale.invoice.moneda)}
                  </strong>
                </>
              )}
            </div>
          </div>
          <div className="actions-row">
            <button
              type="button"
              className="ghost btn-inline"
              onClick={() => onOpenInvoice(lastSale.invoice)}
            >
              <Icon name="file-text" size={14} /> Ver / Imprimir factura
            </button>
            <button type="button" className="primary btn-inline" onClick={onGoToCxc}>
              <Icon name="banknote" size={14} /> Ir a CxC y Cobros
            </button>
            <button
              type="button"
              className="icon-btn"
              aria-label="Cerrar confirmación"
              onClick={() => setLastSale(null)}
            >
              <Icon name="x" size={14} />
            </button>
          </div>
        </div>
      )}

      {/* Layout principal de 2 columnas: Catálogo de stock | Carrito y Cobro */}
      <div className="pos-layout">
        {/* Columna izquierda: Catálogo de productos de la sucursal/almacén */}
        <div className="card pos-catalog-card">
          <div className="pos-catalog-head">
            <div className="search-input" style={{ flex: 1 }}>
              <Icon name="search" size={15} />
              <input
                aria-label="Buscar producto en POS"
                placeholder="Buscar por SKU, producto o categoría…"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
            </div>
            <label className="inline-check" style={{ whiteSpace: 'nowrap' }}>
              <input
                type="checkbox"
                checked={onlyInStock}
                onChange={(e) => setOnlyInStock(e.target.checked)}
              />{' '}
              Solo con stock
            </label>
          </div>

          {categories.length > 1 && (
            <div className="status-chips" style={{ marginBottom: '0.75rem' }}>
              <button
                type="button"
                className={`status-chip${categoryFilter === '' ? ' on' : ''}`}
                onClick={() => setCategoryFilter('')}
              >
                Todas ({warehouseProducts.length})
              </button>
              {categories.map((cat) => (
                <button
                  key={cat}
                  type="button"
                  className={`status-chip${categoryFilter === cat ? ' on' : ''}`}
                  onClick={() => setCategoryFilter(cat)}
                >
                  {cat}
                </button>
              ))}
            </div>
          )}

          {visibleProducts.length === 0 ? (
            <div className="empty">
              {warehouseProducts.length === 0
                ? 'No hay productos registrados en este almacén / sucursal. Asigna productos al almacén en Inventario o vincula un almacén en Sucursales.'
                : 'Ningún producto coincide con el filtro actual o no tiene stock disponible.'}
              {!lockedBranch && (
                <div style={{ marginTop: '0.6rem' }}>
                  <Link to="/branches" className="link-inline">
                    Configurar almacenes por sucursal →
                  </Link>
                </div>
              )}
            </div>
          ) : (
            <div className="pos-product-grid">
              {visibleProducts.map((p) => {
                const stock = toNum(p.stock_actual);
                const minStock = toNum(p.stock_minimo);
                const inCart = cartQtyMap.get(p.id) ?? 0;
                const exhausted = stock <= 0 || inCart >= stock;
                return (
                  <div
                    key={p.id}
                    className={`pos-product-card${stock <= 0 ? ' is-empty' : ''}${
                      inCart > 0 ? ' in-cart' : ''
                    }`}
                  >
                    <div className="pos-product-top">
                      <span className="mono cell-sub">{p.sku}</span>
                      <span
                        className={`pill ${
                          stock <= 0 ? 'reject' : stock <= minStock ? 'alert' : 'ok'
                        } subtle`}
                      >
                        {stock <= 0 ? 'Agotado' : `Stock: ${fmtQty(stock)}`}
                      </span>
                    </div>
                    <div className="pos-product-name">{p.nombre}</div>
                    <div className="pos-product-meta">
                      <span>{p.categoria || 'General'}</span>
                      {p.almacen_nombre && <span>· {p.almacen_nombre}</span>}
                    </div>
                    <div className="pos-product-bottom">
                      <div>
                        <div className="pos-product-price mono">
                          {fmtMoney(p.precio_venta, currency)}
                        </div>
                        <div className="cell-sub">
                          {p.aplica_iva ? '+ IVA' : 'Exento'} · {p.unidad}
                        </div>
                      </div>
                      <button
                        type="button"
                        className="primary btn-inline"
                        disabled={exhausted}
                        onClick={() => addToCart(p)}
                      >
                        <Icon name="plus" size={14} />
                        {inCart > 0 ? `Agregar (${inCart})` : 'Agregar'}
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>

        {/* Columna derecha: Cliente, Carrito y Condición de pago */}
        <div className="card pos-cart-card">
          <div className="pos-cart-header">
            <h4>
              <Icon name="shopping-cart" size={16} /> Carrito de caja
            </h4>
            {cart.length > 0 && (
              <button
                type="button"
                className="ghost danger-text"
                onClick={() => setCart([])}
              >
                <Icon name="trash-2" size={13} /> Vaciar
              </button>
            )}
          </div>

          {/* Selección de cliente registrado */}
          <div className="pos-section">
            <div className="pos-section-head">
              <label htmlFor="pos-customer">Cliente registrado *</label>
              <label className="inline-check small">
                <input
                  type="checkbox"
                  checked={manualCustomer}
                  onChange={(e) => setManualCustomer(e.target.checked)}
                />{' '}
                Sin expediente
              </label>
            </div>
            {!manualCustomer ? (
              <div className="stack" style={{ gap: '0.4rem' }}>
                {cases.length > 8 && (
                  <input
                    aria-label="Filtrar cliente registrado"
                    placeholder="Filtrar cliente por nombre, código o RIF…"
                    value={customerSearch}
                    onChange={(e) => setCustomerSearch(e.target.value)}
                  />
                )}
                <select
                  id="pos-customer"
                  value={selectedCaseId}
                  onChange={(e) => setSelectedCaseId(e.target.value)}
                >
                  <option value="">— Seleccione cliente registrado —</option>
                  {sortedCases.map((c) => {
                    const rif = extractCaseRif(c);
                    return (
                      <option key={c.id} value={c.id}>
                        {c.codigo} · {c.nombre}
                        {rif ? ` (${rif})` : ''} — {c.definicion_nombre}
                      </option>
                    );
                  })}
                </select>
                {selectedCase && (
                  <div className="cell-sub">
                    Expediente <strong>{selectedCase.codigo}</strong>
                    {extractCaseRif(selectedCase)
                      ? ` · RIF/C.I.: ${extractCaseRif(selectedCase)}`
                      : ''}
                    {' · La factura se archivará automáticamente.'}
                  </div>
                )}
              </div>
            ) : (
              <div className="form-row">
                <input
                  aria-label="Nombre del cliente"
                  placeholder="Nombre o razón social *"
                  value={manualName}
                  onChange={(e) => setManualName(e.target.value)}
                />
                <input
                  aria-label="RIF o Cédula del cliente"
                  placeholder="RIF / Cédula"
                  value={manualRif}
                  onChange={(e) => setManualRif(e.target.value)}
                />
              </div>
            )}
          </div>

          {/* Lista de ítems en carrito */}
          <div className="pos-cart-list">
            {cart.length === 0 ? (
              <div className="pos-cart-empty">
                Agrega productos del inventario para iniciar la venta en caja.
              </div>
            ) : (
              cart.map((item) => {
                const p = productById.get(item.producto_id);
                if (!p) return null;
                const stock = toNum(p.stock_actual);
                const lineSub = item.cantidad * toNum(p.precio_venta);
                return (
                  <div key={item.producto_id} className="pos-cart-row">
                    <div className="pos-cart-info">
                      <div className="cell-main">{p.nombre}</div>
                      <div className="cell-sub mono">
                        {p.sku} · {fmtMoney(p.precio_venta, currency)} c/u
                      </div>
                    </div>
                    <div className="pos-qty-controls">
                      <button
                        type="button"
                        className="ghost"
                        aria-label={`Restar ${p.nombre}`}
                        onClick={() => setCartQty(p.id, item.cantidad - 1)}
                      >
                        −
                      </button>
                      <input
                        type="number"
                        aria-label={`Cantidad de ${p.nombre}`}
                        min="1"
                        max={stock}
                        step="1"
                        value={item.cantidad}
                        onChange={(e) => setCartQty(p.id, Number(e.target.value) || 0)}
                      />
                      <button
                        type="button"
                        className="ghost"
                        aria-label={`Sumar ${p.nombre}`}
                        disabled={item.cantidad >= stock}
                        onClick={() => setCartQty(p.id, item.cantidad + 1)}
                      >
                        +
                      </button>
                    </div>
                    <div className="pos-cart-subtotal mono">
                      {fmtMoney(lineSub, currency)}
                    </div>
                    <button
                      type="button"
                      className="ghost danger-text"
                      aria-label={`Quitar ${p.nombre}`}
                      onClick={() => setCartQty(p.id, 0)}
                    >
                      <Icon name="x" size={14} />
                    </button>
                  </div>
                );
              })
            )}
          </div>

          {/* Totales */}
          <div className="pos-totals">
            <div>
              <span>Subtotal gravado</span>
              <span className="mono">{fmtMoney(totals.gravado, currency)}</span>
            </div>
            {totals.exento > 0 && (
              <div>
                <span>Subtotal exento</span>
                <span className="mono">{fmtMoney(totals.exento, currency)}</span>
              </div>
            )}
            <div>
              <span>IVA ({fiscalConfig?.alicuota_iva ?? '16'}%)</span>
              <span className="mono">{fmtMoney(totals.iva, currency)}</span>
            </div>
            <div className="pos-total-grand">
              <span>Total ({fmtQty(totals.units)} ud.)</span>
              <span className="mono">{fmtMoney(totals.total, currency)}</span>
            </div>
          </div>

          {/* Condición de venta: Contado | Cashea | Crédito */}
          <div className="pos-section">
            <label>Modalidad de pago</label>
            <div className="mode-switch compact" role="group" aria-label="Modalidad de pago POS">
              <button
                type="button"
                className={`mode-btn${condition === 'contado' ? ' active' : ''}`}
                onClick={() => selectCondition('contado')}
              >
                Contado
              </button>
              <button
                type="button"
                className={`mode-btn${condition === 'cashea' ? ' active' : ''}`}
                onClick={() => selectCondition('cashea')}
              >
                Cashea
              </button>
              <button
                type="button"
                className={`mode-btn${condition === 'credito' ? ' active' : ''}`}
                onClick={() => selectCondition('credito')}
              >
                Crédito
              </button>
            </div>
          </div>

          {condition !== 'contado' && (
            <div className="pos-credit-box">
              <div className="form-row">
                <div className="field">
                  <label htmlFor="pos-initial-pct">Inicial (%) *</label>
                  <input
                    id="pos-initial-pct"
                    type="number"
                    min="0"
                    max="99"
                    step="1"
                    value={initialPct}
                    onChange={(e) => setInitialPct(e.target.value)}
                  />
                </div>
                <div className="field">
                  <label htmlFor="pos-installments">Cuotas *</label>
                  <input
                    id="pos-installments"
                    type="number"
                    min="1"
                    max="60"
                    step="1"
                    value={installments}
                    onChange={(e) => setInstallments(e.target.value)}
                  />
                </div>
                <div className="field">
                  <label htmlFor="pos-due">Vencimiento</label>
                  <input
                    id="pos-due"
                    type="date"
                    value={dueDate}
                    onChange={(e) => setDueDate(e.target.value)}
                  />
                </div>
              </div>

              <div className="pos-credit-preview">
                <span>
                  Inicial ({totals.pct}%):{' '}
                  <strong className="mono">{fmtMoney(totals.inicial, currency)}</strong>
                </span>
                <span>
                  {totals.cuotas} {totals.cuotas === 1 ? 'cuota' : 'cuotas'} de:{' '}
                  <strong className="mono">{fmtMoney(totals.porCuota, currency)}</strong>
                </span>
              </div>

              {totals.inicial > 0 && (
                <label className="inline-check">
                  <input
                    type="checkbox"
                    checked={collectInitialNow}
                    onChange={(e) => setCollectInitialNow(e.target.checked)}
                  />{' '}
                  Cobrar pago inicial ahora en caja ({fmtMoney(totals.inicial, currency)})
                </label>
              )}
            </div>
          )}

          {/* Método de pago y cuenta bancaria/caja */}
          <div className="form-row">
            <div className="field">
              <label htmlFor="pos-method">Método de pago</label>
              <select
                id="pos-method"
                value={method}
                onChange={(e) => setMethod(e.target.value as PaymentMethod)}
              >
                {POS_METHODS.map((m) => (
                  <option key={m} value={m}>
                    {METHOD_LABEL[m]}
                  </option>
                ))}
              </select>
            </div>
            {willCollectNow && (
              <div className="field">
                <label htmlFor="pos-bank">Banco / Caja</label>
                <select
                  id="pos-bank"
                  value={bankId}
                  onChange={(e) => setBankId(e.target.value)}
                >
                  <option value="">— Predeterminada —</option>
                  {bankOptions.map((b) => (
                    <option key={b.id} value={b.id}>
                      {b.label}
                    </option>
                  ))}
                </select>
              </div>
            )}
          </div>

          {willCollectNow && (
            <div className="form-row">
              <div className="field">
                <label htmlFor="pos-ref">Referencia (opcional)</label>
                <input
                  id="pos-ref"
                  placeholder="Nro. referencia / lote POS…"
                  value={reference}
                  onChange={(e) => setReference(e.target.value)}
                />
              </div>
              <div className="field">
                <label htmlFor="pos-notes">Nota (opcional)</label>
                <input
                  id="pos-notes"
                  placeholder="Observación de venta…"
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                />
              </div>
            </div>
          )}

          {pendingCxc > 0 && cart.length > 0 && (
            <div className="fiscal-summary-strip">
              <span>
                Saldo pendiente de{' '}
                <strong className="mono">{fmtMoney(pendingCxc, currency)}</strong> ingresará a{' '}
                <strong>CxC y Cobros</strong> para gestionar sus cuotas.
              </span>
            </div>
          )}

          {formError && <div className="error">{formError}</div>}

          <button
            type="button"
            className="primary pos-checkout-btn"
            disabled={!canSell || submitting || cart.length === 0}
            onClick={() => void handleCheckout()}
          >
            <Icon name="check" size={16} />
            {submitting
              ? 'Procesando venta…'
              : condition === 'contado'
                ? `Cobrar y emitir venta · ${fmtMoney(totals.total, currency)}`
                : willCollectNow
                  ? `Cobrar inicial (${fmtMoney(amountNow, currency)}) y enviar saldo a CxC`
                  : `Registrar venta (${condition === 'cashea' ? 'Cashea' : 'Crédito'}) y enviar a CxC`}
          </button>
        </div>
      </div>
    </div>
  );
}
