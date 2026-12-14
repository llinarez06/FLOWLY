import { useCallback, useEffect, useMemo, useRef, useState, type CSSProperties } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { ApiError, apiForm, apiGet, apiPost, download } from '../../core/api';
import { can, useAuth } from '../../core/auth';
import { toast } from '../../core/toast';
import { isoDayFromToday } from '../../core/ops';
import { formatDate, type Case, type CaseDefinition } from '../../core/taxonomy';
import {
  METHOD_LABEL,
  fmtMoney,
  fmtQty,
  toNum,
  type Account,
  type AccountingMapping,
  type BankAccount,
  type BankMovement,
  type Branch,
  type DeliveryNote,
  type FiscalConfig,
  type FiscalInvoice,
  type InventoryMovement,
  type JournalEntry,
  type PaymentCondition,
  type PaymentMethod,
  type PaymentRecord,
  type Product,
  type SupplierBudget,
  type TreasuryCompany,
  type TreasuryMode,
  type TreasuryOrder,
  type TreasurySummary,
  type Warehouse,
} from '../../core/treasury';
import { Icon } from '../../components/Icon';
import { Modal } from '../../components/Modal';
import { AccountingTab } from './AccountingTab';
import { BanksTab } from './BanksTab';
import { BudgetsTab } from './BudgetsTab';
import { DeliveryNotesTab } from './DeliveryNotesTab';
import { FiscalBillingTab } from './FiscalBillingTab';
import { InventoryTab } from './InventoryTab';
import { InvoiceModal } from './InvoiceModal';
import { PosTab } from './PosTab';

type MainTab =
  | 'pos'
  | 'ordenes'
  | 'cuentas'
  | 'presupuestos'
  | 'bancos'
  | 'inventario'
  | 'fiscal'
  | 'entregas'
  | 'contabilidad';

type DraftOrderLine = {
  producto_id: string;
  cantidad: string;
  precio_unitario: string;
  aplica_iva: boolean;
};

function extractRif(item: Case): string {
  const d = item.datos ?? {};
  for (const key of ['rif', 'RIF', 'cedula', 'identificacion', 'documento']) {
    const v = d[key];
    if (typeof v === 'string' && v.trim()) return v.trim();
  }
  return '';
}

const STORAGE_COMPANY_KEY = 'flowly.treasury.companyId';

export function PaymentsPage() {
  const me = useAuth((s) => s.me);
  const [searchParams, setSearchParams] = useSearchParams();
  const [selectedCompanyId, setSelectedCompanyId] = useState<string>(() => {
    const fromUrl = searchParams.get('company');
    if (fromUrl) return fromUrl;
    if (me?.sucursal_empresa_id) return me.sucursal_empresa_id;
    if (typeof window !== 'undefined') {
      try {
        return window.localStorage.getItem(STORAGE_COMPANY_KEY) ?? '';
      } catch {
        return '';
      }
    }
    return '';
  });
  const requestSeqRef = useRef(0);
  const companiesRef = useRef<TreasuryCompany[]>([]);
  const casesLoadedRef = useRef(false);
  const loadedTabsRef = useRef<Set<MainTab>>(new Set());
  const loadedCompanyRef = useRef<string>('');
  const branchAutoOpenedRef = useRef(false);
  const [switchingCompany, setSwitchingCompany] = useState(false);

  const [mode, setMode] = useState<TreasuryMode>(() =>
    me?.sucursal_id || searchParams.get('tab') === 'pos' ? 'venta' : 'compra',
  );
  const [tab, setTab] = useState<MainTab>(() => {
    const t = searchParams.get('tab');
    const valid: MainTab[] = [
      'pos',
      'ordenes',
      'cuentas',
      'presupuestos',
      'bancos',
      'inventario',
      'fiscal',
      'entregas',
      'contabilidad',
    ];
    if (t && valid.includes(t as MainTab)) return t as MainTab;
    return me?.sucursal_id ? 'pos' : 'ordenes';
  });
  const initialWarehouseFilter = searchParams.get('warehouse') ?? '';

  const [summary, setSummary] = useState<TreasurySummary | null>(null);
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [mappings, setMappings] = useState<AccountingMapping[]>([]);
  const [fiscalConfig, setFiscalConfig] = useState<FiscalConfig | null>(null);
  const [products, setProducts] = useState<Product[]>([]);
  const [warehouses, setWarehouses] = useState<Warehouse[]>([]);
  const [branches, setBranches] = useState<Branch[]>([]);
  const [movements, setMovements] = useState<InventoryMovement[]>([]);
  const [orders, setOrders] = useState<TreasuryOrder[]>([]);
  const [invoices, setInvoices] = useState<FiscalInvoice[]>([]);
  const [payments, setPayments] = useState<PaymentRecord[]>([]);
  const [journal, setJournal] = useState<JournalEntry[]>([]);
  const [companies, setCompanies] = useState<TreasuryCompany[]>([]);
  const [banks, setBanks] = useState<BankAccount[]>([]);
  const [bankMovements, setBankMovements] = useState<BankMovement[]>([]);
  const [budgets, setBudgets] = useState<SupplierBudget[]>([]);
  const [deliveryNotes, setDeliveryNotes] = useState<DeliveryNote[]>([]);
  const [cases, setCases] = useState<Case[]>([]);
  const [posCustomers, setPosCustomers] = useState<Case[]>([]);
  const [caseDefs, setCaseDefs] = useState<CaseDefinition[]>([]);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNoticeState] = useState<string | null>(null);
  const [exportScope, setExportScope] = useState<'actual' | 'resumen'>('actual');
  const [exportingFmt, setExportingFmt] = useState<'xlsx' | 'pdf' | null>(null);

  const setNotice = useCallback((msg: string | null) => {
    setNoticeState(msg);
    if (msg) toast.success(msg);
  }, []);

  async function handleExportTreasury(fmt: 'xlsx' | 'pdf') {
    setExportingFmt(fmt);
    setError(null);
    try {
      const section = exportScope === 'resumen' ? 'resumen' : tab === 'pos' ? 'cuentas' : tab;
      const params = new URLSearchParams({ section, format: fmt });
      if (selectedCompanyId) params.set('empresa_id', selectedCompanyId);
      const blob = await download(`/treasury/export?${params.toString()}`);
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      const compSlug = (activeCompany?.nombre ?? 'empresa').replace(/[^\w-]+/g, '_').slice(0, 32);
      a.download = `tesoreria_${section}_${compSlug}.${fmt}`;
      a.click();
      URL.revokeObjectURL(url);
      toast.success(
        `Archivo ${fmt.toUpperCase()} generado (${exportScope === 'resumen' ? 'Resumen integral' : `sección ${tab}`}).`,
      );
    } catch (e) {
      const msg = e instanceof ApiError ? e.message : `No se pudo exportar a ${fmt.toUpperCase()}`;
      setError(msg);
      toast.error(msg, 'Error al exportar');
    } finally {
      setExportingFmt(null);
    }
  }

  // Modal: Nueva orden (compra / venta)
  const [orderOpen, setOrderOpen] = useState(false);
  const [ordMode, setOrdMode] = useState<TreasuryMode>('compra');
  const [ordCasoId, setOrdCasoId] = useState('');
  const [ordPartyName, setOrdPartyName] = useState('');
  const [ordPartyRif, setOrdPartyRif] = useState('');
  const [ordDate, setOrdDate] = useState(() => isoDayFromToday(0));
  const [ordDue, setOrdDue] = useState(() => isoDayFromToday(15));
  const [ordNotes, setOrdNotes] = useState('');
  const [ordLines, setOrdLines] = useState<DraftOrderLine[]>([]);
  const [ordInvoiceNow, setOrdInvoiceNow] = useState(false);
  const [ordPaymentCondition, setOrdPaymentCondition] = useState<PaymentCondition>('contado');
  const [ordInstallments, setOrdInstallments] = useState('3');
  const [ordInitialPct, setOrdInitialPct] = useState('30');
  const [ordDeliveryAddress, setOrdDeliveryAddress] = useState('');
  const [ordProvInv, setOrdProvInv] = useState('');
  const [ordProvCtrl, setOrdProvCtrl] = useState('');
  const [ordDynValues, setOrdDynValues] = useState<Record<string, string>>({});
  const [savingOrder, setSavingOrder] = useState(false);
  const [orderError, setOrderError] = useState<string | null>(null);

  // Modal: Facturar orden pendiente
  const [invoicingOrder, setInvoicingOrder] = useState<TreasuryOrder | null>(null);
  const [invDate, setInvDate] = useState(() => isoDayFromToday(0));
  const [invDue, setInvDue] = useState(() => isoDayFromToday(15));
  const [invProvNum, setInvProvNum] = useState('');
  const [invProvCtrl, setInvProvCtrl] = useState('');
  const [invReceptorDir, setInvReceptorDir] = useState('');
  const [invDynValues, setInvDynValues] = useState<Record<string, string>>({});
  const [savingInvoice, setSavingInvoice] = useState(false);
  const [invoiceError, setInvoiceError] = useState<string | null>(null);

  // Modal: Cargar pago a proveedor / Registrar cobro de cliente
  const [payingInvoice, setPayingInvoice] = useState<FiscalInvoice | null>(null);
  const [payBankId, setPayBankId] = useState('');
  const [payBankName, setPayBankName] = useState('');
  const [payBudgetId, setPayBudgetId] = useState('');
  const [payCuotaNumero, setPayCuotaNumero] = useState<number | null>(null);
  const [payAmount, setPayAmount] = useState('');
  const [payMethod, setPayMethod] = useState<PaymentMethod>('pago_movil');
  const [payRef, setPayRef] = useState('');
  const [payProviderName, setPayProviderName] = useState('');
  const [payProviderRif, setPayProviderRif] = useState('');
  const [payProviderDetails, setPayProviderDetails] = useState('');
  const [payVoucherFile, setPayVoucherFile] = useState<File | null>(null);
  const [payDate, setPayDate] = useState(() => isoDayFromToday(0));
  const [viewingVoucher, setViewingVoucher] = useState<{
    title: string;
    fileName: string;
    mime: string;
    url: string;
  } | null>(null);
  const [payNotes, setPayNotes] = useState('');
  const [savingPayment, setSavingPayment] = useState(false);
  const [paymentError, setPaymentError] = useState<string | null>(null);

  // Filtro en pestaña CxP / CxC
  const [acctFilter, setAcctFilter] = useState<'modo' | 'todas' | 'pendientes'>('modo');

  // Pop-up de factura fiscal
  const [viewingInvoice, setViewingInvoice] = useState<FiscalInvoice | null>(null);

  // Sincroniza ?company= cuando el usuario navega desde el módulo Empresas
  useEffect(() => {
    const fromUrl = searchParams.get('company');
    if (fromUrl && fromUrl !== selectedCompanyId) {
      setSelectedCompanyId(fromUrl);
    }
  }, [searchParams, selectedCompanyId]);

  // Para perfiles de Sucursal / Tienda, abre automáticamente POS / Caja en la empresa de su sucursal
  useEffect(() => {
    if (!me?.sucursal_id || branchAutoOpenedRef.current) return;
    branchAutoOpenedRef.current = true;
    if (!searchParams.get('tab')) {
      setMode('venta');
      setTab('pos');
    }
    if (me.sucursal_empresa_id) {
      if (me.sucursal_empresa_id !== selectedCompanyId) {
        setSelectedCompanyId(me.sucursal_empresa_id);
      }
      return;
    }
    void apiGet<Branch[]>('/treasury/branches?all_companies=true')
      .then((allBrs) => {
        const mine = allBrs.find((b) => b.id === me.sucursal_id);
        if (mine?.empresa_id && mine.empresa_id !== selectedCompanyId) {
          setSelectedCompanyId(mine.empresa_id);
        }
      })
      .catch(() => {
        // sin permisos para listar todas las sucursales
      });
  }, [me?.sucursal_id, me?.sucursal_empresa_id, searchParams, selectedCompanyId]);

  const activeTabRef = useRef<MainTab>(tab);
  activeTabRef.current = tab;

  const loadTabExtras = useCallback(
    async (targetTab: MainTab, effectiveId: string, reqId: number, force = false) => {
      if (!force && loadedCompanyRef.current === effectiveId && loadedTabsRef.current.has(targetTab)) {
        return;
      }
      const eq = effectiveId ? `?empresa_id=${encodeURIComponent(effectiveId)}` : '';
      const eqAmp = effectiveId ? `&empresa_id=${encodeURIComponent(effectiveId)}` : '';
      try {
        if (targetTab === 'pos') {
          const [brs, whs, custs] = await Promise.all([
            apiGet<Branch[]>(`/treasury/branches${eq}`).catch(() => [] as Branch[]),
            apiGet<Warehouse[]>(`/treasury/warehouses${eq}`).catch(() => [] as Warehouse[]),
            apiGet<
              Array<{
                id: string;
                codigo: string;
                nombre: string;
                rif: string;
                direccion: string;
                definicion_nombre: string;
              }>
            >('/treasury/pos/customers').catch(() => []),
          ]);
          if (reqId !== requestSeqRef.current) return;
          setBranches(Array.isArray(brs) ? brs : []);
          setWarehouses(Array.isArray(whs) ? whs : []);
          setPosCustomers(
            Array.isArray(custs)
              ? custs.map((c) => ({
                  id: c.id,
                  definicion_id: '',
                  definicion_nombre: c.definicion_nombre,
                  codigo: c.codigo,
                  nombre: c.nombre,
                  datos: { rif: c.rif, direccion: c.direccion },
                  activa: true,
                  created_at: '',
                  updated_at: '',
                }))
              : [],
          );
        } else if (targetTab === 'cuentas') {
          const [pays, buds] = await Promise.all([
            apiGet<PaymentRecord[]>(`/treasury/payments${eq}`),
            apiGet<SupplierBudget[]>(`/treasury/budgets${eq}`),
          ]);
          if (reqId !== requestSeqRef.current) return;
          setPayments(pays);
          setBudgets(buds);
        } else if (targetTab === 'presupuestos') {
          const buds = await apiGet<SupplierBudget[]>(`/treasury/budgets${eq}`);
          if (reqId !== requestSeqRef.current) return;
          setBudgets(buds);
        } else if (targetTab === 'bancos') {
          const [bmovs, pays] = await Promise.all([
            apiGet<BankMovement[]>(`/treasury/bank-movements?limit=120${eqAmp}`),
            apiGet<PaymentRecord[]>(`/treasury/payments${eq}`),
          ]);
          if (reqId !== requestSeqRef.current) return;
          setBankMovements(bmovs);
          setPayments(pays);
        } else if (targetTab === 'inventario') {
          const [movs, whs] = await Promise.all([
            apiGet<InventoryMovement[]>(`/treasury/inventory/movements?limit=120${eqAmp}`),
            apiGet<Warehouse[]>(`/treasury/warehouses${eq}`).catch(() => [] as Warehouse[]),
          ]);
          if (reqId !== requestSeqRef.current) return;
          setMovements(movs);
          setWarehouses(Array.isArray(whs) ? whs : []);
        } else if (targetTab === 'entregas') {
          const [dnotes, pays] = await Promise.all([
            apiGet<DeliveryNote[]>(`/treasury/delivery-notes${eq}`),
            apiGet<PaymentRecord[]>(`/treasury/payments${eq}`),
          ]);
          if (reqId !== requestSeqRef.current) return;
          setDeliveryNotes(dnotes);
          setPayments(pays);
        } else if (targetTab === 'contabilidad') {
          const [maps, jrn] = await Promise.all([
            apiGet<AccountingMapping[]>(`/treasury/mappings${eq}`),
            apiGet<JournalEntry[]>(`/treasury/journal?limit=100${eqAmp}`),
          ]);
          if (reqId !== requestSeqRef.current) return;
          setMappings(maps);
          setJournal(jrn);
        }
        loadedTabsRef.current.add(targetTab);
      } catch (e) {
        if (reqId !== requestSeqRef.current) return;
        setError(e instanceof ApiError ? e.message : 'No se pudo cargar la pestaña seleccionada');
      }
    },
    [],
  );

  const loadAll = useCallback(
    async (overrideCompanyId?: string) => {
      const reqId = ++requestSeqRef.current;
      setError(null);
      try {
        const comps =
          companiesRef.current.length > 0
            ? companiesRef.current
            : await apiGet<TreasuryCompany[]>('/treasury/companies');
        if (reqId !== requestSeqRef.current) return null;
        companiesRef.current = comps;

        const candidate = overrideCompanyId ?? selectedCompanyId;
        const validCandidate = comps.find((c) => c.id === candidate && c.activa);
        const fallback = comps.find((c) => c.activa) ?? comps[0];
        const effectiveId = validCandidate?.id ?? fallback?.id ?? '';

        if (effectiveId && effectiveId !== selectedCompanyId) {
          setSelectedCompanyId(effectiveId);
        }
        if (effectiveId && typeof window !== 'undefined') {
          try {
            window.localStorage.setItem(STORAGE_COMPANY_KEY, effectiveId);
          } catch {
            // almacenamiento no disponible
          }
        }

        const eq = effectiveId ? `?empresa_id=${encodeURIComponent(effectiveId)}` : '';
        const shouldLoadCases = !casesLoadedRef.current;

        const corePromise = Promise.all([
          apiGet<TreasurySummary>(`/treasury/summary${eq}`),
          apiGet<Account[]>(`/treasury/accounts${eq}`),
          apiGet<FiscalConfig>(`/treasury/fiscal-config${eq}`),
          apiGet<Product[]>(`/treasury/products${eq}`),
          apiGet<TreasuryOrder[]>(`/treasury/orders${eq}`),
          apiGet<FiscalInvoice[]>(`/treasury/invoices${eq}`),
          apiGet<BankAccount[]>(`/treasury/banks${eq}`),
          shouldLoadCases ? apiGet<Case[]>('/cases').catch(() => [] as Case[]) : Promise.resolve(null),
          shouldLoadCases
            ? apiGet<CaseDefinition[]>('/case-definitions').catch(() => [] as CaseDefinition[])
            : Promise.resolve(null),
        ]);

        loadedCompanyRef.current = effectiveId;
        loadedTabsRef.current = new Set();
        const currentTab = activeTabRef.current;

        const [[sum, accs, fcfg, prods, ords, invs, bks, cs, defs]] = await Promise.all([
          corePromise,
          loadTabExtras(currentTab, effectiveId, reqId, true),
        ]);
        if (reqId !== requestSeqRef.current) return null;

        setSummary(sum);
        setAccounts(accs);
        setFiscalConfig(fcfg);
        setProducts(prods);
        setOrders(ords);
        setInvoices(invs);
        setCompanies(comps);
        setBanks(bks);
        if (cs !== null) setCases(cs);
        if (defs !== null) setCaseDefs(defs);
        if (shouldLoadCases) casesLoadedRef.current = true;
        return { invs };
      } catch (e) {
        if (reqId !== requestSeqRef.current) return null;
        setError(e instanceof ApiError ? e.message : 'No se pudo cargar Pagos y tesorería');
        return null;
      } finally {
        if (reqId === requestSeqRef.current) {
          setLoading(false);
          setSwitchingCompany(false);
        }
      }
    },
    [selectedCompanyId, loadTabExtras],
  );

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  useEffect(() => {
    if (loading) return;
    const effectiveId = loadedCompanyRef.current || selectedCompanyId;
    if (!effectiveId && companiesRef.current.length === 0) return;
    void loadTabExtras(tab, effectiveId, requestSeqRef.current, false);
  }, [tab, loading, selectedCompanyId, loadTabExtras]);

  function handleCompanyChange(nextId: string) {
    if (!nextId || nextId === selectedCompanyId) return;
    setSwitchingCompany(true);
    setSelectedCompanyId(nextId);
    setSearchParams({ company: nextId }, { replace: true });
    if (typeof window !== 'undefined') {
      try {
        window.localStorage.setItem(STORAGE_COMPANY_KEY, nextId);
      } catch {
        // almacenamiento no disponible
      }
    }
  }

  const activeCompanies = useMemo(() => companies.filter((c) => c.activa), [companies]);
  const activeCompany = useMemo(
    () => companies.find((c) => c.id === selectedCompanyId) ?? activeCompanies[0] ?? null,
    [companies, selectedCompanyId, activeCompanies],
  );
  const companyQuery = selectedCompanyId
    ? `?empresa_id=${encodeURIComponent(selectedCompanyId)}`
    : '';

  const currency = summary?.moneda ?? fiscalConfig?.moneda_defecto ?? 'VES';
  const ivaRate = toNum(fiscalConfig?.alicuota_iva ?? 16);
  const bankAccounts = useMemo(
    () => accounts.filter((a) => a.es_banco_caja && a.activa),
    [accounts],
  );
  const activeProducts = useMemo(() => products.filter((p) => p.activo), [products]);
  const productById = useMemo(() => new Map(products.map((p) => [p.id, p])), [products]);
  const caseById = useMemo(() => new Map(cases.map((c) => [c.id, c])), [cases]);
  const invoiceCategoryByDefId = useMemo(() => {
    const map = new Map<string, string>();
    for (const def of caseDefs) {
      const cat = def.categorias.find((c) => c.guardar_factura_proveedor);
      if (cat) map.set(def.id, cat.nombre);
    }
    return map;
  }, [caseDefs]);
  const providerCases = useMemo(
    () =>
      cases.filter(
        (c) => c.activa && c.definicion_nombre.toLowerCase().includes('proveedor'),
      ),
    [cases],
  );
  const otherCases = useMemo(
    () =>
      cases.filter(
        (c) => c.activa && !c.definicion_nombre.toLowerCase().includes('proveedor'),
      ),
    [cases],
  );
  const selectedOrderCase = ordCasoId ? caseById.get(ordCasoId) : undefined;
  const selectedOrderInvoiceCat = selectedOrderCase
    ? invoiceCategoryByDefId.get(selectedOrderCase.definicion_id)
    : undefined;
  const invoiceByOrderId = useMemo(
    () => new Map(invoices.filter((i) => i.orden_id).map((i) => [i.orden_id as string, i])),
    [invoices],
  );

  const visibleOrders = useMemo(
    () => orders.filter((o) => o.modo === mode),
    [orders, mode],
  );

  const visibleInvoices = useMemo(() => {
    return invoices.filter((inv) => {
      if (acctFilter === 'modo') return inv.modo === mode;
      if (acctFilter === 'pendientes') return toNum(inv.saldo_pendiente) > 0;
      return true;
    });
  }, [invoices, acctFilter, mode]);

  const visiblePayments = useMemo(() => {
    if (acctFilter !== 'modo') return payments;
    const expectedType = mode === 'compra' ? 'pago_proveedor' : 'cobro_cliente';
    return payments.filter((p) => p.tipo === expectedType);
  }, [payments, acctFilter, mode]);

  function defaultDynamicValues(): Record<string, string> {
    const initial: Record<string, string> = {};
    for (const f of fiscalConfig?.campos_dinamicos ?? []) {
      initial[f.key] = f.default_value ?? '';
    }
    return initial;
  }

  function makeDraftLine(forMode: TreasuryMode, product?: Product): DraftOrderLine {
    if (!product) {
      return { producto_id: '', cantidad: '1', precio_unitario: '', aplica_iva: true };
    }
    const unit = forMode === 'compra' ? toNum(product.costo_unitario) : toNum(product.precio_venta);
    return {
      producto_id: product.id,
      cantidad: '1',
      precio_unitario: String(unit),
      aplica_iva: product.aplica_iva,
    };
  }

  function openNewOrder(targetMode: TreasuryMode = mode) {
    setOrdMode(targetMode);
    setOrdCasoId('');
    setOrdPartyName('');
    setOrdPartyRif('');
    setOrdDate(isoDayFromToday(0));
    setOrdDue(isoDayFromToday(15));
    setOrdNotes('');
    setOrdLines([makeDraftLine(targetMode, activeProducts[0])]);
    setOrdInvoiceNow(targetMode === 'venta');
    setOrdPaymentCondition('contado');
    setOrdInstallments('3');
    setOrdInitialPct('30');
    setOrdDeliveryAddress('');
    setOrdProvInv('');
    setOrdProvCtrl('');
    setOrdDynValues(defaultDynamicValues());
    setOrderError(null);
    setOrderOpen(true);
  }

  function handleSwitchOrderMode(nextMode: TreasuryMode) {
    setOrdMode(nextMode);
    if (nextMode === 'venta') {
      setOrdInvoiceNow(true);
    } else {
      setOrdPaymentCondition('contado');
    }
    setOrdLines((lines) =>
      lines.map((line) => {
        const prod = productById.get(line.producto_id);
        if (!prod) return line;
        const unit =
          nextMode === 'compra' ? toNum(prod.costo_unitario) : toNum(prod.precio_venta);
        return { ...line, precio_unitario: String(unit) };
      }),
    );
  }

  function onSelectCase(caseId: string) {
    setOrdCasoId(caseId);
    const chosen = cases.find((c) => c.id === caseId);
    if (chosen) {
      setOrdPartyName(chosen.nombre);
      const rif = extractRif(chosen);
      if (rif) setOrdPartyRif(rif);
    }
  }

  function updateOrderLine(idx: number, patch: Partial<DraftOrderLine>) {
    setOrdLines((prev) =>
      prev.map((line, i) => {
        if (i !== idx) return line;
        const next = { ...line, ...patch };
        if (patch.producto_id !== undefined) {
          const prod = productById.get(patch.producto_id);
          if (prod) {
            const unit =
              ordMode === 'compra' ? toNum(prod.costo_unitario) : toNum(prod.precio_venta);
            next.precio_unitario = String(unit);
            next.aplica_iva = prod.aplica_iva;
          }
        }
        return next;
      }),
    );
  }

  const orderTotals = useMemo(() => {
    let gravado = 0;
    let exento = 0;
    for (const line of ordLines) {
      if (!line.producto_id) continue;
      const qty = Math.max(0, Number(line.cantidad) || 0);
      const unit = Math.max(0, Number(line.precio_unitario) || 0);
      const sub = qty * unit;
      if (line.aplica_iva) gravado += sub;
      else exento += sub;
    }
    const iva = gravado * (ivaRate / 100);
    return { gravado, exento, iva, total: gravado + exento + iva };
  }, [ordLines, ivaRate]);

  const creditPreview = useMemo(() => {
    if (ordMode !== 'venta' || ordPaymentCondition !== 'credito') return null;
    const total = orderTotals.total;
    const pct = Math.min(99.99, Math.max(0, Number(ordInitialPct) || 0));
    const cuotas = Math.max(1, Math.min(60, Math.floor(Number(ordInstallments) || 1)));
    const inicial = Math.round(total * (pct / 100) * 100) / 100;
    const financiado = Math.max(0, Math.round((total - inicial) * 100) / 100);
    const cuotaMonto = Math.round((financiado / cuotas) * 100) / 100;
    return { pct, cuotas, inicial, financiado, cuotaMonto };
  }, [ordMode, ordPaymentCondition, ordInitialPct, ordInstallments, orderTotals.total]);

  async function saveOrder() {
    if (!ordPartyName.trim()) {
      setOrderError(
        ordMode === 'compra'
          ? 'Indique el nombre o razón social del proveedor.'
          : 'Indique el nombre o razón social del cliente.',
      );
      return;
    }
    const items = ordLines
      .filter((l) => l.producto_id && Number(l.cantidad) > 0)
      .map((l) => ({
        producto_id: l.producto_id,
        cantidad: Number(l.cantidad),
        precio_unitario: l.precio_unitario !== '' ? Number(l.precio_unitario) : null,
        aplica_iva: l.aplica_iva,
      }));
    if (items.length === 0) {
      setOrderError('Agregue al menos un producto con cantidad mayor a cero.');
      return;
    }
    const isCreditSale = ordMode === 'venta' && ordPaymentCondition === 'credito';
    const parsedInstallments = Math.floor(Number(ordInstallments) || 0);
    const parsedInitialPct = Number(ordInitialPct);
    if (isCreditSale) {
      if (parsedInstallments < 1 || parsedInstallments > 60) {
        setOrderError('Para ventas a crédito indique entre 1 y 60 cuotas.');
        return;
      }
      if (!Number.isFinite(parsedInitialPct) || parsedInitialPct < 0 || parsedInitialPct >= 100) {
        setOrderError('El porcentaje de pago inicial debe estar entre 0% y menos de 100%.');
        return;
      }
    }
    const autoInvoicing = ordMode === 'venta' || ordInvoiceNow;
    setSavingOrder(true);
    setOrderError(null);
    try {
      const created = await apiPost<TreasuryOrder>(`/treasury/orders${companyQuery}`, {
        modo: ordMode,
        caso_id: ordCasoId || null,
        contraparte_nombre: ordPartyName.trim(),
        contraparte_rif: ordPartyRif.trim(),
        fecha_emision: ordDate || null,
        fecha_vencimiento: ordDue || null,
        items,
        notas: ordNotes.trim() || null,
        facturar_inmediato: autoInvoicing,
        condicion_pago: ordMode === 'venta' ? ordPaymentCondition : 'contado',
        cantidad_cuotas: isCreditSale ? parsedInstallments : 0,
        porcentaje_pago_inicial: isCreditSale ? parsedInitialPct : 0,
        direccion_entrega: ordMode === 'venta' ? ordDeliveryAddress.trim() : '',
        numero_factura_proveedor: ordMode === 'compra' ? ordProvInv.trim() || null : null,
        numero_control_proveedor: ordMode === 'compra' ? ordProvCtrl.trim() || null : null,
        campos_dinamicos: autoInvoicing ? ordDynValues : {},
      });
      setOrderOpen(false);
      setMode(ordMode);
      const refreshed = await loadAll();
      if (autoInvoicing) {
        const createdInvoice = refreshed?.invs.find((i) => i.orden_id === created.id);
        const archivedMsg = createdInvoice?.documento_categoria_nombre
          ? ` Factura archivada en el expediente (categoría «${createdInvoice.documento_categoria_nombre}»).`
          : '';
        const dnInfo = created.numero_nota_entrega
          ? ` Nota de entrega ${created.numero_nota_entrega} generada (pendiente de autorización para rebajar inventario).`
          : ' Nota de entrega generada (pendiente de autorización para rebajar inventario).';
        setNotice(
          ordMode === 'compra'
            ? `Orden ${created.codigo} recibida y facturada. Inventario, CxP y contabilidad actualizados.${archivedMsg}`
            : `Orden de venta ${created.codigo} facturada automáticamente (${created.numero_factura ?? createdInvoice?.numero_factura ?? 'CxC abierta'}).${dnInfo}${archivedMsg}`,
        );
        if (createdInvoice) setViewingInvoice(createdInvoice);
      } else {
        setNotice(
          ordMode === 'compra'
            ? `Orden de compra ${created.codigo} creada.`
            : `Orden de venta ${created.codigo} creada.`,
        );
      }
    } catch (e) {
      const msg = e instanceof ApiError ? e.message : 'No se pudo registrar la orden';
      setOrderError(msg);
      toast.error(msg, 'Error al guardar orden');
    } finally {
      setSavingOrder(false);
    }
  }

  function openInvoiceOrderModal(order: TreasuryOrder) {
    setInvoicingOrder(order);
    setInvDate(isoDayFromToday(0));
    setInvDue(order.fecha_vencimiento ?? isoDayFromToday(15));
    setInvProvNum('');
    setInvProvCtrl('');
    setInvReceptorDir('');
    setInvDynValues(defaultDynamicValues());
    setInvoiceError(null);
  }

  async function confirmInvoiceOrder() {
    if (!invoicingOrder) return;
    setSavingInvoice(true);
    setInvoiceError(null);
    try {
      const invoice = await apiPost<FiscalInvoice>(
        `/treasury/orders/${invoicingOrder.id}/invoice`,
        {
          fecha_emision: invDate || null,
          fecha_vencimiento: invDue || null,
          numero_factura_proveedor:
            invoicingOrder.modo === 'compra' ? invProvNum.trim() || null : null,
          numero_control_proveedor:
            invoicingOrder.modo === 'compra' ? invProvCtrl.trim() || null : null,
          receptor_direccion: invReceptorDir.trim(),
          campos_dinamicos: invDynValues,
        },
      );
      const targetMode = invoicingOrder.modo;
      setInvoicingOrder(null);
      await loadAll();
      const archivedMsg = invoice.documento_categoria_nombre
        ? ` Archivada automáticamente en el expediente (categoría «${invoice.documento_categoria_nombre}»).`
        : '';
      setNotice(
        targetMode === 'compra'
          ? `Factura de compra ${invoice.numero_factura} registrada. Inventario incrementado, CxP abierta y asiento contable generado.${archivedMsg}`
          : `Factura fiscal ${invoice.numero_factura} emitida. Inventario rebajado, CxC abierta y asientos de venta y costo contabilizados.${archivedMsg}`,
      );
      setViewingInvoice(invoice);
    } catch (e) {
      const msg = e instanceof ApiError ? e.message : 'No se pudo emitir la factura';
      setInvoiceError(msg);
      toast.error(msg, 'Error al emitir factura');
    } finally {
      setSavingInvoice(false);
    }
  }

  function openPaymentModal(invoice: FiscalInvoice) {
    const firstAcc = bankAccounts[0];
    const firstBank = firstAcc ? banks.find((b) => b.cuenta_contable_id === firstAcc.id) : undefined;
    const nextTranche =
      invoice.condicion_pago === 'credito' || invoice.condicion_pago === 'cashea'
        ? (invoice.plan_cuotas ?? []).find((t) => t.estado !== 'pagada')
        : undefined;
    setPayingInvoice(invoice);
    setPayBankId(firstAcc?.id ?? '');
    setPayBankName(firstBank?.banco_nombre ?? firstAcc?.nombre ?? '');
    setPayBudgetId('');
    setPayCuotaNumero(nextTranche ? nextTranche.numero : null);
    setPayAmount(
      nextTranche
        ? String(toNum(nextTranche.saldo_pendiente))
        : String(toNum(invoice.saldo_pendiente)),
    );
    setPayMethod('pago_movil');
    setPayRef('');
    setPayProviderName(
      invoice.modo === 'compra' ? invoice.emisor_nombre : invoice.receptor_nombre,
    );
    setPayProviderRif(invoice.modo === 'compra' ? invoice.emisor_rif : invoice.receptor_rif);
    setPayProviderDetails('');
    setPayVoucherFile(null);
    setPayDate(isoDayFromToday(0));
    setPayNotes(nextTranche ? nextTranche.etiqueta : '');
    setPaymentError(null);
  }

  async function openVoucherPreview(p: PaymentRecord) {
    try {
      const blob = await download(`/treasury/payments/${p.id}/voucher`);
      const url = URL.createObjectURL(blob);
      setViewingVoucher({
        title: `Comprobante · ${p.numero_factura} (${p.contraparte_nombre})`,
        fileName: p.comprobante_file_name || 'comprobante',
        mime: p.comprobante_mime_type || blob.type || 'application/pdf',
        url,
      });
    } catch (e) {
      toast.error(
        e instanceof ApiError ? e.message : 'No se pudo cargar el comprobante de pago',
        'Error al abrir comprobante',
      );
    }
  }

  function closeVoucherPreview() {
    if (viewingVoucher?.url) URL.revokeObjectURL(viewingVoucher.url);
    setViewingVoucher(null);
  }

  async function confirmPayment() {
    if (!payingInvoice) return;
    if (!payBankId) {
      setPaymentError('Seleccione la cuenta bancaria o caja que se verá afectada.');
      return;
    }
    const amount = Number(payAmount);
    if (!Number.isFinite(amount) || amount <= 0) {
      setPaymentError('Indique un monto mayor a cero.');
      return;
    }
    setSavingPayment(true);
    setPaymentError(null);
    try {
      const rec = await apiPost<PaymentRecord>('/treasury/payments', {
        factura_id: payingInvoice.id,
        cuenta_banco_id: payBankId,
        presupuesto_id: payingInvoice.modo === 'compra' ? payBudgetId || null : null,
        cuota_numero:
          payingInvoice.condicion_pago === 'credito' || payingInvoice.condicion_pago === 'cashea'
            ? payCuotaNumero
            : null,
        fecha_pago: payDate || null,
        monto: amount,
        metodo: payMethod,
        referencia: payRef.trim(),
        banco_nombre: payBankName.trim(),
        proveedor_nombre: payProviderName.trim(),
        proveedor_rif: payProviderRif.trim(),
        proveedor_datos: payProviderDetails.trim() || null,
        notas: payNotes.trim() || null,
      });
      let voucherNote = '';
      if (payVoucherFile) {
        const fd = new FormData();
        fd.append('file', payVoucherFile);
        await apiForm<PaymentRecord>(`/treasury/payments/${rec.id}/voucher`, fd);
        voucherNote = ` Comprobante «${payVoucherFile.name}» adjuntado.`;
      }
      const isSupplier = payingInvoice.modo === 'compra';
      setPayingInvoice(null);
      await loadAll();
      setNotice(
        isSupplier
          ? `Pago a proveedor registrado por ${fmtMoney(rec.monto, payingInvoice.moneda)} (${METHOD_LABEL[payMethod]}). Cuenta ${rec.cuenta_banco_codigo} · ${rec.cuenta_banco_nombre}${rec.presupuesto_nombre ? ` y presupuesto «${rec.presupuesto_nombre}»` : ''} actualizados.${voucherNote}`
          : `Cobro a cliente registrado por ${fmtMoney(rec.monto, payingInvoice.moneda)} (${METHOD_LABEL[payMethod]}) en ${rec.cuenta_banco_codigo} · ${rec.cuenta_banco_nombre}.${voucherNote}`,
      );
    } catch (e) {
      const msg = e instanceof ApiError ? e.message : 'No se pudo registrar el movimiento';
      setPaymentError(msg);
      toast.error(msg, 'Error al registrar pago');
    } finally {
      setSavingPayment(false);
    }
  }

  const selectedPayBank = bankAccounts.find((b) => b.id === payBankId);

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <span className="kicker">Finanzas · Inventario · Facturación · Contabilidad</span>
          <h1>Pagos y tesorería</h1>
          <p className="subtitle">
            {mode === 'compra'
              ? 'Modo Compra: gestione órdenes a proveedores, incremente inventario al recibir facturas y cargue pagos afectando sus cuentas bancarias y contabilidad.'
              : 'Modo Venta (como proveedor): seleccione productos del inventario para rebajar stock, genere facturación fiscal dinámica y cobre cuentas por cobrar.'}
          </p>
        </div>
        <div className="actions-row">
          <div className="mode-switch" role="group" aria-label="Modo de operación">
            <button
              type="button"
              className={`mode-btn${mode === 'compra' ? ' active' : ''}`}
              aria-pressed={mode === 'compra'}
              onClick={() => setMode('compra')}
            >
              <Icon name="arrow-left-right" size={15} />
              Modo Compra
              <span className="mode-sub">a proveedor</span>
            </button>
            <button
              type="button"
              className={`mode-btn${mode === 'venta' ? ' active' : ''}`}
              aria-pressed={mode === 'venta'}
              onClick={() => setMode('venta')}
            >
              <Icon name="trending-up" size={15} />
              Modo Venta
              <span className="mode-sub">como proveedor</span>
            </button>
          </div>
          <button
            type="button"
            className="primary btn-inline"
            onClick={() => openNewOrder(mode)}
          >
            <Icon name="plus" size={16} />
            Crear Orden de compra o venta
          </button>
        </div>
      </div>

      {activeCompanies.length > 0 && (
        <div className="company-bar card" role="region" aria-label="Selección de empresa activa">
          <div className="company-bar-left">
            <span className="company-bar-ico" aria-hidden="true">
              <Icon name="building-2" size={18} />
            </span>
            <div className="company-bar-select">
              <label htmlFor="treasury-company-select">Empresa activa</label>
              <select
                id="treasury-company-select"
                aria-label="Empresa activa"
                value={selectedCompanyId}
                disabled={switchingCompany}
                onChange={(e) => handleCompanyChange(e.target.value)}
              >
                {activeCompanies.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.nombre}
                    {c.rif ? ` · ${c.rif}` : ''} ({c.moneda})
                  </option>
                ))}
              </select>
            </div>
            {activeCompany && (
              <div className="company-bar-meta">
                <span className="pill ok subtle">
                  <span className="dot" />
                  {activeCompany.moneda}
                </span>
                {activeCompany.rif && <span className="mono">{activeCompany.rif}</span>}
                {activeCompany.direccion_fiscal && (
                  <span className="company-bar-addr">{activeCompany.direccion_fiscal}</span>
                )}
              </div>
            )}
          </div>
          <div className="company-bar-actions table-tools">
            {switchingCompany && (
              <span className="cell-sub">
                <Icon name="loader" size={14} /> Cambiando…
              </span>
            )}
            <select
              aria-label="Alcance de exportación"
              value={exportScope}
              onChange={(e) => setExportScope(e.target.value as 'actual' | 'resumen')}
            >
              <option value="actual">Exportar vista actual</option>
              <option value="resumen">Resumen integral (todo)</option>
            </select>
            <button
              type="button"
              className="ghost btn-inline"
              disabled={exportingFmt !== null}
              onClick={() => void handleExportTreasury('xlsx')}
            >
              <Icon name={exportingFmt === 'xlsx' ? 'loader' : 'table'} size={15} />
              Excel
            </button>
            <button
              type="button"
              className="ghost btn-inline"
              disabled={exportingFmt !== null}
              onClick={() => void handleExportTreasury('pdf')}
            >
              <Icon name={exportingFmt === 'pdf' ? 'loader' : 'file-text'} size={15} />
              PDF
            </button>
            <Link to="/companies" className="ghost btn-inline">
              <Icon name="sliders-horizontal" size={15} /> Empresas
            </Link>
          </div>
        </div>
      )}

      {error && <div className="error">{error}</div>}
      {notice && (
        <div className="notice" role="status">
          <span>{notice}</span>
          <button
            type="button"
            className="icon-btn"
            aria-label="Cerrar aviso"
            onClick={() => setNotice(null)}
          >
            <Icon name="x" size={14} />
          </button>
        </div>
      )}

      {loading && !summary ? (
        <div className="card loading">
          <Icon name="loader" size={20} /> Cargando tesorería, inventario y contabilidad…
        </div>
      ) : (
        <>
          <div className="kpi-grid">
            <div className="kpi tone-alert" style={{ '--kpi-accent': 'var(--amber)' } as CSSProperties}>
              <div className="kpi-top">
                <span className="icon-circle">
                  <Icon name="trending-down" size={20} />
                </span>
                <span className="pill alert subtle">CxP</span>
              </div>
              <div className="figure mono treasury-figure">
                {fmtMoney(summary?.cxp_pendiente, currency)}
              </div>
              <div className="label">Cuentas por pagar</div>
              <div className="amount">
                {summary?.cxp_facturas_abiertas ?? 0} facturas abiertas ·{' '}
                {summary?.ordenes_compra_pendientes ?? 0} OC pendientes
              </div>
            </div>

            <div className="kpi tone-ok" style={{ '--kpi-accent': 'var(--green)' } as CSSProperties}>
              <div className="kpi-top">
                <span className="icon-circle">
                  <Icon name="trending-up" size={20} />
                </span>
                <span className="pill ok subtle">CxC</span>
              </div>
              <div className="figure mono treasury-figure">
                {fmtMoney(summary?.cxc_pendiente, currency)}
              </div>
              <div className="label">Cuentas por cobrar</div>
              <div className="amount">
                {summary?.cxc_facturas_abiertas ?? 0} facturas abiertas ·{' '}
                {summary?.ordenes_venta_pendientes ?? 0} OV pendientes
              </div>
            </div>

            <div className="kpi tone-total">
              <div className="kpi-top">
                <span className="icon-circle">
                  <Icon name="database" size={20} />
                </span>
                {(summary?.inventario_stock_bajo ?? 0) > 0 ? (
                  <span className="pill reject subtle">
                    {summary?.inventario_stock_bajo} stock bajo
                  </span>
                ) : (
                  <span className="pill ok subtle">Stock al día</span>
                )}
              </div>
              <div className="figure mono treasury-figure">
                {fmtMoney(summary?.inventario_valor, currency)}
              </div>
              <div className="label">Valor en inventario</div>
              <div className="amount">{summary?.inventario_productos ?? 0} productos activos</div>
            </div>

            <div className="kpi tone-neutral" style={{ '--kpi-accent': '#1e40af' } as CSSProperties}>
              <div className="kpi-top">
                <span className="icon-circle">
                  <Icon name="banknote" size={20} />
                </span>
                <span className="pill neutral subtle">
                  {summary?.bancos_activos ?? banks.length} bancos
                </span>
              </div>
              <div className="figure mono treasury-figure">
                {fmtMoney(summary?.saldo_bancos_caja, currency)}
              </div>
              <div className="label">Bancos, caja y presupuesto</div>
              <div className="amount">
                Presupuesto disp.:{' '}
                <span className="num">{fmtMoney(summary?.presupuesto_disponible, currency)}</span>
              </div>
            </div>
          </div>

          <div className="tabs" role="tablist" aria-label="Secciones de Pagos y tesorería">
            <button
              type="button"
              role="tab"
              aria-selected={tab === 'pos'}
              className={`tab${tab === 'pos' ? ' on' : ''}`}
              onClick={() => {
                setMode('venta');
                setTab('pos');
              }}
            >
              <Icon name="shopping-cart" size={15} />
              POS / Caja
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={tab === 'ordenes'}
              className={`tab${tab === 'ordenes' ? ' on' : ''}`}
              onClick={() => setTab('ordenes')}
            >
              <Icon name="clipboard-check" size={15} />
              Órdenes de Compra y Venta
              <span className="tab-badge">{visibleOrders.length}</span>
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={tab === 'cuentas'}
              className={`tab${tab === 'cuentas' ? ' on' : ''}`}
              onClick={() => setTab('cuentas')}
            >
              <Icon name="banknote" size={15} />
              {mode === 'compra' ? 'CxP y Pagos' : 'CxC y Cobros'}
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={tab === 'presupuestos'}
              className={`tab${tab === 'presupuestos' ? ' on' : ''}`}
              onClick={() => setTab('presupuestos')}
            >
              <Icon name="target" size={15} />
              Presupuestos ({budgets.length})
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={tab === 'bancos'}
              className={`tab${tab === 'bancos' ? ' on' : ''}`}
              onClick={() => setTab('bancos')}
            >
              <Icon name="building-2" size={15} />
              Bancos ({banks.length})
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={tab === 'inventario'}
              className={`tab${tab === 'inventario' ? ' on' : ''}`}
              onClick={() => setTab('inventario')}
            >
              <Icon name="database" size={15} />
              Inventario ({products.length})
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={tab === 'fiscal'}
              className={`tab${tab === 'fiscal' ? ' on' : ''}`}
              onClick={() => setTab('fiscal')}
            >
              <Icon name="file-text" size={15} />
              Facturación fiscal ({invoices.length})
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={tab === 'entregas'}
              className={`tab${tab === 'entregas' ? ' on' : ''}`}
              onClick={() => setTab('entregas')}
            >
              <Icon name="list-checks" size={15} />
              Notas de entrega ({deliveryNotes.length})
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={tab === 'contabilidad'}
              className={`tab${tab === 'contabilidad' ? ' on' : ''}`}
              onClick={() => setTab('contabilidad')}
            >
              <Icon name="scale" size={15} />
              Contabilidad y mapeo
            </button>
          </div>

          {tab === 'pos' && (
            <PosTab
              companyId={selectedCompanyId}
              companyName={activeCompany?.nombre ?? ''}
              currency={currency}
              userBranchId={me?.sucursal_id ?? null}
              branches={branches}
              warehouses={warehouses}
              products={products}
              cases={cases.length > 0 ? cases : posCustomers}
              banks={banks}
              accounts={accounts}
              fiscalConfig={fiscalConfig}
              canSell={can(me, 'pos', 'vender') || can(me, 'pagos', 'crear')}
              onRefresh={async () => {
                await loadAll();
              }}
              onNotice={setNotice}
              onOpenInvoice={(inv) => setViewingInvoice(inv)}
              onGoToCxc={() => {
                setMode('venta');
                setTab('cuentas');
              }}
            />
          )}

          {tab === 'ordenes' && (
            <div className="card table-card">
              <div className="table-head">
                <div>
                  <h3>Órdenes de Compra y Venta</h3>
                  <p className="card-sub">
                    {mode === 'compra'
                      ? 'Modo Compra activo: al recibir y facturar una orden, el inventario aumenta, se abre la CxP y se genera el asiento contable automáticamente.'
                      : 'Modo Venta activo: al crear una orden de venta, se factura automáticamente (abre CxC) y se genera su nota de entrega; el inventario se rebaja al autorizar la nota de entrega.'}
                  </p>
                </div>
                <button
                  type="button"
                  className="primary btn-inline"
                  onClick={() => openNewOrder(mode)}
                >
                  <Icon name="plus" size={15} />
                  Crear Orden de compra o venta
                </button>
              </div>
              <div className="table-scroll">
                <table className="data">
                  <thead>
                    <tr>
                      <th>Código</th>
                      <th>{mode === 'compra' ? 'Proveedor' : 'Cliente'}</th>
                      <th>Emisión / Vence</th>
                      <th>Productos</th>
                      <th className="num">IVA</th>
                      <th className="num">Total</th>
                      <th>Estado</th>
                      <th />
                    </tr>
                  </thead>
                  <tbody>
                    {visibleOrders.map((ord) => {
                      const linkedInv = invoiceByOrderId.get(ord.id);
                      return (
                        <tr key={ord.id}>
                          <td className="mono cell-main">
                            <div>{ord.codigo}</div>
                            {ord.modo === 'venta' && (
                              <div className="cell-sub">
                                {ord.condicion_pago === 'credito' || ord.condicion_pago === 'cashea'
                                  ? `${ord.condicion_pago === 'cashea' ? 'Cashea' : 'Crédito'} · Inicial ${ord.porcentaje_pago_inicial ?? '0'}% + ${ord.cantidad_cuotas ?? 0} cuotas`
                                  : 'Al contado'}
                              </div>
                            )}
                            {ord.numero_nota_entrega && (
                              <div className="cell-sub mono">
                                {ord.numero_nota_entrega} ·{' '}
                                {ord.nota_entrega_autorizada
                                  ? 'Despacho autorizado'
                                  : 'Pendiente de autorización'}
                              </div>
                            )}
                          </td>
                          <td>
                            <div className="cell-main">{ord.contraparte_nombre}</div>
                            {ord.contraparte_rif && (
                              <div className="cell-sub mono">{ord.contraparte_rif}</div>
                            )}
                            {ord.caso_id && (
                              <div className="cell-sub">
                                <Link to={`/cases/${ord.caso_id}`} className="link-inline">
                                  Expediente {caseById.get(ord.caso_id)?.codigo ?? 'vinculado'}
                                </Link>
                                {linkedInv?.documento_categoria_nombre && (
                                  <> · Factura en {linkedInv.documento_categoria_nombre}</>
                                )}
                              </div>
                            )}
                          </td>
                          <td>
                            <div>{formatDate(ord.fecha_emision)}</div>
                            {ord.fecha_vencimiento && (
                              <div className="cell-sub">
                                Vence: {formatDate(ord.fecha_vencimiento)}
                              </div>
                            )}
                          </td>
                          <td>
                            <div className="cell-main">
                              {ord.items.length} {ord.items.length === 1 ? 'ítem' : 'ítems'}
                            </div>
                            <div className="cell-sub">
                              {ord.items
                                .slice(0, 2)
                                .map((it) => `${fmtQty(it.cantidad)}× ${it.nombre}`)
                                .join(', ')}
                              {ord.items.length > 2 ? '…' : ''}
                            </div>
                          </td>
                          <td className="num">{fmtMoney(ord.monto_iva, ord.moneda)}</td>
                          <td className="num cell-main">{fmtMoney(ord.total, ord.moneda)}</td>
                          <td>
                            <span
                              className={`pill ${
                                ord.estado === 'facturada'
                                  ? 'ok'
                                  : ord.estado === 'anulada'
                                    ? 'reject'
                                    : 'alert'
                              }`}
                            >
                              <span className="dot" />
                              {ord.estado === 'facturada'
                                ? 'Facturada'
                                : ord.estado === 'anulada'
                                  ? 'Anulada'
                                  : 'Pendiente'}
                            </span>
                          </td>
                          <td style={{ textAlign: 'right' }}>
                            <div className="actions-row" style={{ justifyContent: 'flex-end' }}>
                              {ord.estado === 'pendiente' ? (
                                <button
                                  type="button"
                                  className="primary btn-inline"
                                  onClick={() => openInvoiceOrderModal(ord)}
                                >
                                  <Icon name="check" size={14} />
                                  {mode === 'compra'
                                    ? 'Recibir y facturar'
                                    : 'Emitir factura y nota de entrega'}
                                </button>
                              ) : linkedInv ? (
                                <>
                                  <button
                                    type="button"
                                    className="ghost btn-inline"
                                    onClick={() => setViewingInvoice(linkedInv)}
                                  >
                                    <Icon name="eye" size={14} /> Ver factura
                                  </button>
                                  {ord.modo === 'venta' && toNum(linkedInv.saldo_pendiente) > 0 && (
                                    <button
                                      type="button"
                                      className="primary btn-inline"
                                      onClick={() => {
                                        setTab('cuentas');
                                        openPaymentModal(linkedInv);
                                      }}
                                    >
                                      <Icon name="banknote" size={14} /> Gestionar cobro
                                    </button>
                                  )}
                                </>
                              ) : null}
                            </div>
                          </td>
                        </tr>
                      );
                    })}
                    {visibleOrders.length === 0 && (
                      <tr>
                        <td colSpan={8} className="empty">
                          {mode === 'compra'
                            ? 'No hay órdenes de compra registradas aún. Cree una nueva orden para comprar inventario a un proveedor.'
                            : 'No hay órdenes de venta registradas aún. Cree una nueva venta seleccionando productos del inventario.'}
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {tab === 'cuentas' && (
            <div className="stack">
              <div className="card table-card">
                <div className="table-head">
                  <div>
                    <h3>
                      {acctFilter === 'todas'
                        ? 'Cuentas por pagar (CxP) y cobrar (CxC)'
                        : acctFilter === 'pendientes'
                          ? 'Facturas con saldo pendiente'
                          : mode === 'compra'
                            ? 'Cuentas por pagar a proveedores (CxP)'
                            : 'Cuentas por cobrar a clientes (CxC)'}
                    </h3>
                    <p className="card-sub">
                      {mode === 'compra'
                        ? 'Cargue un pago a proveedor seleccionando la cuenta de banco o caja afectada para rebajar la CxP y registrar el asiento contable.'
                        : 'Registre el cobro recibido de sus clientes para acreditar la cuenta bancaria seleccionada y saldar la CxC.'}
                    </p>
                  </div>
                  <div className="status-chips">
                    <button
                      type="button"
                      className={`status-chip${acctFilter === 'modo' ? ' on' : ''}`}
                      onClick={() => setAcctFilter('modo')}
                    >
                      {mode === 'compra' ? 'Solo CxP (Compras)' : 'Solo CxC (Ventas)'}
                    </button>
                    <button
                      type="button"
                      className={`status-chip${acctFilter === 'pendientes' ? ' on' : ''}`}
                      onClick={() => setAcctFilter('pendientes')}
                    >
                      Con saldo pendiente
                    </button>
                    <button
                      type="button"
                      className={`status-chip${acctFilter === 'todas' ? ' on' : ''}`}
                      onClick={() => setAcctFilter('todas')}
                    >
                      Todas
                    </button>
                  </div>
                </div>
                <div className="table-scroll">
                  <table className="data">
                    <thead>
                      <tr>
                        <th>Factura</th>
                        <th>Cartera</th>
                        <th>Contraparte</th>
                        <th>Emisión / Vence</th>
                        <th className="num">Total</th>
                        <th className="num">Saldo pendiente</th>
                        <th>Estado</th>
                        <th />
                      </tr>
                    </thead>
                    <tbody>
                      {visibleInvoices.map((inv) => {
                        const pending = toNum(inv.saldo_pendiente) > 0;
                        return (
                          <tr key={inv.id}>
                            <td>
                              <div className="cell-main mono">{inv.numero_factura}</div>
                              <div className="cell-sub mono">Ctrl: {inv.numero_control || '—'}</div>
                              {inv.orden_codigo && (
                                <div className="cell-sub mono">Orden: {inv.orden_codigo}</div>
                              )}
                            </td>
                            <td>
                              <div className="stack" style={{ gap: '0.2rem' }}>
                                <span
                                  className={`pill ${inv.modo === 'compra' ? 'alert' : 'ok'} subtle`}
                                >
                                  {inv.modo === 'compra' ? 'CxP · Compra' : 'CxC · Venta'}
                                </span>
                                {inv.modo === 'venta' && (
                                  <span className="cell-sub">
                                    {inv.condicion_pago === 'credito' ||
                                    inv.condicion_pago === 'cashea'
                                      ? `${inv.condicion_pago === 'cashea' ? 'Cashea' : 'Crédito'} · Inicial ${inv.porcentaje_pago_inicial ?? '0'}% + ${inv.cantidad_cuotas ?? 0} cuotas`
                                      : 'Al contado'}
                                  </span>
                                )}
                                {(inv.condicion_pago === 'credito' ||
                                  inv.condicion_pago === 'cashea') &&
                                  (inv.plan_cuotas?.length ?? 0) > 0 && (
                                    <span className="cell-sub">
                                      {inv.plan_cuotas!.filter((t) => t.estado === 'pagada').length}
                                      /{inv.plan_cuotas!.length} tramos cubiertos
                                    </span>
                                  )}
                              </div>
                            </td>
                            <td>
                              <div className="cell-main">
                                {inv.modo === 'compra' ? inv.emisor_nombre : inv.receptor_nombre}
                              </div>
                              <div className="cell-sub mono">
                                {inv.modo === 'compra' ? inv.emisor_rif : inv.receptor_rif}
                              </div>
                            </td>
                            <td>
                              <div>{formatDate(inv.fecha_emision)}</div>
                              {inv.fecha_vencimiento && (
                                <div className="cell-sub">
                                  Vence: {formatDate(inv.fecha_vencimiento)}
                                </div>
                              )}
                            </td>
                            <td className="num">{fmtMoney(inv.total, inv.moneda)}</td>
                            <td className="num cell-main">
                              {fmtMoney(inv.saldo_pendiente, inv.moneda)}
                            </td>
                            <td>
                              <span
                                className={`pill ${
                                  inv.estado_pago === 'pagada'
                                    ? 'ok'
                                    : inv.estado_pago === 'parcial'
                                      ? 'progress'
                                      : 'alert'
                                }`}
                              >
                                <span className="dot" />
                                {inv.estado_pago === 'pagada'
                                  ? 'Pagada'
                                  : inv.estado_pago === 'parcial'
                                    ? 'Parcial'
                                    : 'Pendiente'}
                              </span>
                            </td>
                            <td style={{ textAlign: 'right' }}>
                              <div className="actions-row" style={{ justifyContent: 'flex-end' }}>
                                <button
                                  type="button"
                                  className="ghost"
                                  onClick={() => setViewingInvoice(inv)}
                                >
                                  <Icon name="eye" size={14} /> Factura
                                </button>
                                {pending && (
                                  <button
                                    type="button"
                                    className="primary btn-inline"
                                    onClick={() => openPaymentModal(inv)}
                                  >
                                    <Icon name="banknote" size={14} />
                                    {inv.modo === 'compra' ? 'Cargar pago' : 'Registrar cobro'}
                                  </button>
                                )}
                              </div>
                            </td>
                          </tr>
                        );
                      })}
                      {visibleInvoices.length === 0 && (
                        <tr>
                          <td colSpan={8} className="empty">
                            No hay facturas en esta vista. Facture una orden para abrir una cuenta
                            por pagar o por cobrar.
                          </td>
                        </tr>
                      )}
                    </tbody>
                  </table>
                </div>
              </div>

              <div className="card table-card">
                <div className="table-head">
                  <div>
                    <h3>Historial de pagos y cobros</h3>
                    <p className="card-sub">
                      Cada movimiento actualiza el saldo de la cuenta bancaria/caja seleccionada y
                      genera su asiento automático en el libro diario.
                    </p>
                  </div>
                </div>
                <div className="table-scroll">
                  <table className="data">
                    <thead>
                      <tr>
                        <th>Fecha</th>
                        <th>Operación</th>
                        <th>Factura</th>
                        <th>Proveedor / Cliente</th>
                        <th>Banco / Cuenta</th>
                        <th>Método / Ref.</th>
                        <th>Comprobante</th>
                        <th className="num">Monto</th>
                      </tr>
                    </thead>
                    <tbody>
                      {visiblePayments.map((p) => (
                        <tr key={p.id}>
                          <td>{formatDate(p.fecha_pago)}</td>
                          <td>
                            <span
                              className={`pill ${p.tipo === 'cobro_cliente' ? 'ok' : 'progress'}`}
                            >
                              {p.tipo === 'pago_proveedor'
                                ? 'Pago a proveedor'
                                : 'Cobro de cliente'}
                            </span>
                          </td>
                          <td className="mono">
                            <div>{p.numero_factura}</div>
                            {p.orden_codigo && (
                              <div className="cell-sub mono">Orden: {p.orden_codigo}</div>
                            )}
                            {p.etiqueta_cuota && (
                              <div className="cell-sub">{p.etiqueta_cuota}</div>
                            )}
                          </td>
                          <td>
                            <div className="cell-main">
                              {p.proveedor_nombre || p.contraparte_nombre}
                            </div>
                            {p.proveedor_rif && (
                              <div className="cell-sub mono">{p.proveedor_rif}</div>
                            )}
                            {p.proveedor_datos && (
                              <div className="cell-sub">{p.proveedor_datos}</div>
                            )}
                          </td>
                          <td>
                            <div className="cell-main">
                              {p.banco_nombre || p.cuenta_banco_nombre}
                            </div>
                            <div className="cell-sub">
                              <span className="mono">{p.cuenta_banco_codigo}</span> ·{' '}
                              {p.cuenta_banco_nombre}
                            </div>
                            {p.presupuesto_nombre && (
                              <div className="cell-sub">Presupuesto: {p.presupuesto_nombre}</div>
                            )}
                          </td>
                          <td>
                            <div>{METHOD_LABEL[p.metodo] ?? p.metodo}</div>
                            {p.referencia && (
                              <div className="cell-sub mono">Ref: {p.referencia}</div>
                            )}
                          </td>
                          <td>
                            {p.tiene_comprobante ? (
                              <button
                                type="button"
                                className="ghost btn-inline"
                                onClick={() => void openVoucherPreview(p)}
                              >
                                <Icon name="eye" size={14} /> Ver soporte
                              </button>
                            ) : (
                              <span className="cell-sub">Sin adjunto</span>
                            )}
                          </td>
                          <td className="num cell-main">{fmtMoney(p.monto, currency)}</td>
                        </tr>
                      ))}
                      {visiblePayments.length === 0 && (
                        <tr>
                          <td colSpan={8} className="empty">
                            Aún no se han registrado pagos ni cobros.
                          </td>
                        </tr>
                      )}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
          )}

          {tab === 'presupuestos' && (
            <BudgetsTab
              companyId={selectedCompanyId}
              companies={companies}
              budgets={budgets}
              currency={currency}
              onRefresh={async () => {
                await loadAll();
              }}
              onNotice={setNotice}
            />
          )}

          {tab === 'bancos' && (
            <BanksTab
              companyId={selectedCompanyId}
              companies={companies}
              accounts={accounts}
              banks={banks}
              bankMovements={bankMovements}
              payments={payments}
              currency={currency}
              onRefresh={async () => {
                await loadAll();
              }}
              onNotice={setNotice}
            />
          )}

          {tab === 'inventario' && (
            <InventoryTab
              companyId={selectedCompanyId}
              products={products}
              warehouses={warehouses}
              initialWarehouseFilter={initialWarehouseFilter}
              movements={movements}
              currency={currency}
              onRefresh={async () => {
                await loadAll();
              }}
              onNotice={setNotice}
            />
          )}

          {tab === 'fiscal' && (
            <FiscalBillingTab
              companyId={selectedCompanyId}
              config={fiscalConfig}
              invoices={invoices}
              onRefresh={async () => {
                await loadAll();
              }}
              onNotice={setNotice}
            />
          )}

          {tab === 'entregas' && (
            <DeliveryNotesTab
              companyId={selectedCompanyId}
              mode={mode}
              notes={deliveryNotes}
              orders={orders}
              invoices={invoices}
              products={products}
              cases={cases}
              banks={banks}
              accounts={accounts}
              payments={payments}
              currency={currency}
              fiscalConfig={fiscalConfig}
              onRefresh={async () => {
                await loadAll();
              }}
              onNotice={setNotice}
            />
          )}

          {tab === 'contabilidad' && (
            <AccountingTab
              companyId={selectedCompanyId}
              accounts={accounts}
              mappings={mappings}
              entries={journal}
              currency={currency}
              onRefresh={async () => {
                await loadAll();
              }}
              onNotice={setNotice}
            />
          )}
        </>
      )}

      {/* Modal: Nueva orden de compra / venta */}
      {orderOpen && (
        <Modal
          kicker={ordMode === 'compra' ? 'Modo Compra (a proveedor)' : 'Modo Venta (como proveedor)'}
          title={ordMode === 'compra' ? 'Nueva orden de compra' : 'Nueva orden de venta'}
          onClose={() => setOrderOpen(false)}
          wide
          footer={
            <>
              <button type="button" className="ghost" onClick={() => setOrderOpen(false)}>
                Cancelar
              </button>
              <button
                type="button"
                className="primary btn-inline"
                disabled={savingOrder}
                onClick={() => void saveOrder()}
              >
                <Icon name="save" size={15} />
                {savingOrder
                  ? 'Procesando…'
                  : ordMode === 'venta'
                    ? 'Generar orden, factura y nota de entrega'
                    : ordInvoiceNow
                      ? 'Crear, recibir y facturar'
                      : 'Guardar orden de compra'}
              </button>
            </>
          }
        >
          <div className="form-stack">
            <div className="mode-switch compact" role="group" aria-label="Tipo de orden">
              <button
                type="button"
                className={`mode-btn${ordMode === 'compra' ? ' active' : ''}`}
                onClick={() => handleSwitchOrderMode('compra')}
              >
                Compra a proveedor
              </button>
              <button
                type="button"
                className={`mode-btn${ordMode === 'venta' ? ' active' : ''}`}
                onClick={() => handleSwitchOrderMode('venta')}
              >
                Venta como proveedor
              </button>
            </div>

            {cases.length > 0 && (
              <div className="field">
                <label htmlFor="ord-caso">
                  Expediente de proveedor / cliente (Casos y expedientes)
                </label>
                <select
                  id="ord-caso"
                  value={ordCasoId}
                  onChange={(e) => onSelectCase(e.target.value)}
                >
                  <option value="">— Seleccione expediente para conectar y archivar factura —</option>
                  {providerCases.length > 0 && (
                    <optgroup label="Proveedores (Casos y expedientes)">
                      {providerCases.map((c) => {
                        const cat = invoiceCategoryByDefId.get(c.definicion_id);
                        return (
                          <option key={c.id} value={c.id}>
                            {c.codigo} · {c.nombre}
                            {cat ? ` — Guarda factura en «${cat}»` : ''}
                          </option>
                        );
                      })}
                    </optgroup>
                  )}
                  {otherCases.length > 0 && (
                    <optgroup label="Otros expedientes">
                      {otherCases.map((c) => {
                        const cat = invoiceCategoryByDefId.get(c.definicion_id);
                        return (
                          <option key={c.id} value={c.id}>
                            {c.codigo} · {c.nombre} ({c.definicion_nombre})
                            {cat ? ` — Guarda factura en «${cat}»` : ''}
                          </option>
                        );
                      })}
                    </optgroup>
                  )}
                </select>
                {selectedOrderCase && (
                  <div className="fiscal-impact-note" style={{ marginTop: '0.45rem' }}>
                    <Icon name="folder" size={15} />
                    <span>
                      {selectedOrderInvoiceCat ? (
                        <>
                          Al generar la factura fiscal ({ordMode}), el PDF se guardará
                          automáticamente en el expediente{' '}
                          <strong className="mono">{selectedOrderCase.codigo}</strong> dentro de la
                          categoría <strong>{selectedOrderInvoiceCat}</strong>.
                        </>
                      ) : (
                        <>
                          La definición <strong>{selectedOrderCase.definicion_nombre}</strong> aún
                          no tiene una categoría con «Guardar factura de proveedor» tildado.{' '}
                          <Link to="/taxonomy">Configurar en Definiciones de caso</Link>.
                        </>
                      )}
                    </span>
                  </div>
                )}
              </div>
            )}

            <div className="form-row">
              <div className="field">
                <label htmlFor="ord-party">
                  {ordMode === 'compra' ? 'Nombre del proveedor *' : 'Nombre del cliente *'}
                </label>
                <input
                  id="ord-party"
                  placeholder={
                    ordMode === 'compra'
                      ? 'Ej. Distribuidora TecnoSum C.A.'
                      : 'Ej. Inversiones Horizonte S.A.'
                  }
                  value={ordPartyName}
                  onChange={(e) => setOrdPartyName(e.target.value)}
                />
              </div>
              <div className="field">
                <label htmlFor="ord-rif">RIF / Cédula</label>
                <input
                  id="ord-rif"
                  placeholder="Ej. J-40123456-7"
                  value={ordPartyRif}
                  onChange={(e) => setOrdPartyRif(e.target.value)}
                />
              </div>
            </div>

            <div className="form-row">
              <div className="field">
                <label htmlFor="ord-date">Fecha de emisión</label>
                <input
                  id="ord-date"
                  type="date"
                  value={ordDate}
                  onChange={(e) => setOrdDate(e.target.value)}
                />
              </div>
              <div className="field">
                <label htmlFor="ord-due">Fecha de vencimiento</label>
                <input
                  id="ord-due"
                  type="date"
                  value={ordDue}
                  onChange={(e) => setOrdDue(e.target.value)}
                />
              </div>
            </div>

            <div className="columns-editor">
              <div className="columns-head">
                <span>
                  Productos (
                  {ordMode === 'venta'
                    ? 'rebaja stock al autorizar nota de entrega'
                    : 'ingresa stock al facturar'}
                  )
                </span>
                <button
                  type="button"
                  className="ghost"
                  onClick={() =>
                    setOrdLines((ls) => [...ls, makeDraftLine(ordMode, activeProducts[0])])
                  }
                >
                  <Icon name="plus" size={14} /> Agregar producto
                </button>
              </div>
              {ordLines.map((line, idx) => {
                const prod = productById.get(line.producto_id);
                const qtyNum = Number(line.cantidad) || 0;
                const overStock =
                  ordMode === 'venta' && prod !== undefined && qtyNum > toNum(prod.stock_actual);
                return (
                  <div className="order-item-block" key={idx}>
                    <div className="order-item-row">
                      <select
                        aria-label="Producto"
                        value={line.producto_id}
                        onChange={(e) => updateOrderLine(idx, { producto_id: e.target.value })}
                      >
                        <option value="">Seleccione producto…</option>
                        {activeProducts.map((p) => (
                          <option key={p.id} value={p.id}>
                            {p.sku} · {p.nombre} (Stock: {fmtQty(p.stock_actual)} {p.unidad})
                          </option>
                        ))}
                      </select>
                      <input
                        aria-label="Cantidad"
                        type="number"
                        min="0.001"
                        step="1"
                        placeholder="Cant."
                        value={line.cantidad}
                        onChange={(e) => updateOrderLine(idx, { cantidad: e.target.value })}
                      />
                      <input
                        aria-label="Precio unitario"
                        type="number"
                        min="0"
                        step="0.01"
                        placeholder={ordMode === 'compra' ? 'Costo unit.' : 'Precio venta'}
                        value={line.precio_unitario}
                        onChange={(e) => updateOrderLine(idx, { precio_unitario: e.target.value })}
                      />
                      <label className="inline-check">
                        <input
                          type="checkbox"
                          checked={line.aplica_iva}
                          onChange={(e) => updateOrderLine(idx, { aplica_iva: e.target.checked })}
                        />{' '}
                        IVA
                      </label>
                      <button
                        type="button"
                        className="ghost danger-text"
                        aria-label="Quitar producto"
                        disabled={ordLines.length <= 1}
                        onClick={() => setOrdLines((ls) => ls.filter((_, i) => i !== idx))}
                      >
                        <Icon name="x" size={14} />
                      </button>
                    </div>
                    {overStock && prod && (
                      <div className="cell-sub danger-text">
                        Stock insuficiente: disponible {fmtQty(prod.stock_actual)} {prod.unidad}.
                      </div>
                    )}
                  </div>
                );
              })}
            </div>

            <div className="fiscal-summary-strip">
              <span>
                Gravado: <strong className="mono">{fmtMoney(orderTotals.gravado, currency)}</strong>
              </span>
              <span>
                Exento: <strong className="mono">{fmtMoney(orderTotals.exento, currency)}</strong>
              </span>
              <span>
                IVA ({ivaRate}%):{' '}
                <strong className="mono">{fmtMoney(orderTotals.iva, currency)}</strong>
              </span>
              <span>
                Total: <strong className="mono">{fmtMoney(orderTotals.total, currency)}</strong>
              </span>
            </div>

            {ordMode === 'venta' ? (
              <>
                <div className="form-row">
                  <div className="field">
                    <label htmlFor="ord-payment-condition">Método de pago de la venta *</label>
                    <select
                      id="ord-payment-condition"
                      value={ordPaymentCondition}
                      onChange={(e) => setOrdPaymentCondition(e.target.value as PaymentCondition)}
                    >
                      <option value="contado">Al contado</option>
                      <option value="credito">A crédito (pago inicial y cuotas)</option>
                    </select>
                  </div>
                  <div className="field">
                    <label htmlFor="ord-delivery-address">Dirección de entrega (opcional)</label>
                    <input
                      id="ord-delivery-address"
                      placeholder="Dirección de despacho para la nota de entrega"
                      value={ordDeliveryAddress}
                      onChange={(e) => setOrdDeliveryAddress(e.target.value)}
                    />
                  </div>
                </div>

                {ordPaymentCondition === 'credito' && (
                  <>
                    <div className="form-row">
                      <div className="field">
                        <label htmlFor="ord-initial-pct">Porcentaje de pago inicial (%) *</label>
                        <input
                          id="ord-initial-pct"
                          type="number"
                          min="0"
                          max="99.99"
                          step="0.5"
                          value={ordInitialPct}
                          onChange={(e) => setOrdInitialPct(e.target.value)}
                        />
                      </div>
                      <div className="field">
                        <label htmlFor="ord-installments">Cantidad de cuotas *</label>
                        <input
                          id="ord-installments"
                          type="number"
                          min="1"
                          max="60"
                          step="1"
                          value={ordInstallments}
                          onChange={(e) => setOrdInstallments(e.target.value)}
                        />
                      </div>
                    </div>
                    {creditPreview && (
                      <div className="fiscal-summary-strip">
                        <span>
                          Pago inicial ({creditPreview.pct}%):{' '}
                          <strong className="mono">
                            {fmtMoney(creditPreview.inicial, currency)}
                          </strong>
                        </span>
                        <span>
                          Saldo financiado:{' '}
                          <strong className="mono">
                            {fmtMoney(creditPreview.financiado, currency)}
                          </strong>
                        </span>
                        <span>
                          {creditPreview.cuotas}{' '}
                          {creditPreview.cuotas === 1 ? 'cuota de' : 'cuotas de'}:{' '}
                          <strong className="mono">
                            {fmtMoney(creditPreview.cuotaMonto, currency)}
                          </strong>
                        </span>
                      </div>
                    )}
                  </>
                )}

                <div className="fiscal-impact-note">
                  <Icon name="shield-check" size={15} />
                  <span>
                    Al generar esta orden de venta se emite automáticamente la factura fiscal (abre
                    la cuenta por cobrar al cliente) y se crea la nota de entrega pendiente de
                    autorización. El inventario se rebaja únicamente cuando un rol habilitado
                    autoriza el despacho.
                  </span>
                </div>
              </>
            ) : (
              <label className="inline-check">
                <input
                  type="checkbox"
                  checked={ordInvoiceNow}
                  onChange={(e) => setOrdInvoiceNow(e.target.checked)}
                />{' '}
                Recibir y facturar de inmediato (incrementa inventario, abre CxP y genera asiento)
              </label>
            )}

            {ordInvoiceNow && ordMode === 'compra' && (
              <div className="form-row">
                <div className="field">
                  <label htmlFor="ord-prov-inv">Nº Factura del proveedor</label>
                  <input
                    id="ord-prov-inv"
                    placeholder="Ej. F-004512"
                    value={ordProvInv}
                    onChange={(e) => setOrdProvInv(e.target.value)}
                  />
                </div>
                <div className="field">
                  <label htmlFor="ord-prov-ctrl">Nº Control del proveedor</label>
                  <input
                    id="ord-prov-ctrl"
                    placeholder="Ej. 00-004512"
                    value={ordProvCtrl}
                    onChange={(e) => setOrdProvCtrl(e.target.value)}
                  />
                </div>
              </div>
            )}

            {(ordMode === 'venta' || ordInvoiceNow) &&
              (fiscalConfig?.campos_dinamicos?.length ?? 0) > 0 && (
              <div className="form-row">
                {fiscalConfig?.campos_dinamicos.map((f) => (
                  <div className="field" key={f.key}>
                    <label htmlFor={`ord-dyn-${f.key}`}>
                      {f.label}
                      {f.required ? ' *' : ''}
                    </label>
                    <input
                      id={`ord-dyn-${f.key}`}
                      type={f.type}
                      value={ordDynValues[f.key] ?? ''}
                      onChange={(e) =>
                        setOrdDynValues((prev) => ({ ...prev, [f.key]: e.target.value }))
                      }
                    />
                  </div>
                ))}
              </div>
            )}

            <div className="field">
              <label htmlFor="ord-notes">Notas (opcional)</label>
              <input
                id="ord-notes"
                placeholder="Condiciones de entrega, observación comercial…"
                value={ordNotes}
                onChange={(e) => setOrdNotes(e.target.value)}
              />
            </div>

            {orderError && <div className="error">{orderError}</div>}
          </div>
        </Modal>
      )}

      {/* Modal: Facturar orden pendiente */}
      {invoicingOrder && (
        <Modal
          kicker={`Orden ${invoicingOrder.codigo}`}
          title={
            invoicingOrder.modo === 'compra'
              ? 'Recibir mercancía y registrar factura de compra'
              : 'Emitir factura fiscal y rebajar inventario'
          }
          onClose={() => setInvoicingOrder(null)}
          footer={
            <>
              <button type="button" className="ghost" onClick={() => setInvoicingOrder(null)}>
                Cancelar
              </button>
              <button
                type="button"
                className="primary btn-inline"
                disabled={savingInvoice}
                onClick={() => void confirmInvoiceOrder()}
              >
                <Icon name="check" size={15} />
                {savingInvoice
                  ? 'Emitiendo…'
                  : invoicingOrder.modo === 'compra'
                    ? 'Confirmar recepción y CxP'
                    : 'Emitir factura fiscal'}
              </button>
            </>
          }
        >
          <div className="form-stack">
            <div className="fiscal-summary-strip">
              <span>
                Contraparte: <strong>{invoicingOrder.contraparte_nombre}</strong>
              </span>
              <span>
                Total:{' '}
                <strong className="mono">
                  {fmtMoney(invoicingOrder.total, invoicingOrder.moneda)}
                </strong>
              </span>
            </div>

            <div className="form-row">
              <div className="field">
                <label htmlFor="inv-date">Fecha de factura</label>
                <input
                  id="inv-date"
                  type="date"
                  value={invDate}
                  onChange={(e) => setInvDate(e.target.value)}
                />
              </div>
              <div className="field">
                <label htmlFor="inv-due">Fecha de vencimiento</label>
                <input
                  id="inv-due"
                  type="date"
                  value={invDue}
                  onChange={(e) => setInvDue(e.target.value)}
                />
              </div>
            </div>

            {invoicingOrder.modo === 'compra' ? (
              <div className="form-row">
                <div className="field">
                  <label htmlFor="inv-prov-num">Nº Factura del proveedor</label>
                  <input
                    id="inv-prov-num"
                    placeholder="Opcional (se genera correlativo si se omite)"
                    value={invProvNum}
                    onChange={(e) => setInvProvNum(e.target.value)}
                  />
                </div>
                <div className="field">
                  <label htmlFor="inv-prov-ctrl">Nº Control del proveedor</label>
                  <input
                    id="inv-prov-ctrl"
                    placeholder="Ej. 00-001245"
                    value={invProvCtrl}
                    onChange={(e) => setInvProvCtrl(e.target.value)}
                  />
                </div>
              </div>
            ) : (
              <div className="field">
                <label htmlFor="inv-rec-dir">Dirección fiscal del cliente (opcional)</label>
                <input
                  id="inv-rec-dir"
                  placeholder="Ej. Av. Francisco de Miranda, Caracas"
                  value={invReceptorDir}
                  onChange={(e) => setInvReceptorDir(e.target.value)}
                />
              </div>
            )}

            {(fiscalConfig?.campos_dinamicos?.length ?? 0) > 0 && (
              <div className="form-row">
                {fiscalConfig?.campos_dinamicos.map((f) => (
                  <div className="field" key={f.key}>
                    <label htmlFor={`inv-dyn-${f.key}`}>
                      {f.label}
                      {f.required ? ' *' : ''}
                    </label>
                    <input
                      id={`inv-dyn-${f.key}`}
                      type={f.type}
                      value={invDynValues[f.key] ?? ''}
                      onChange={(e) =>
                        setInvDynValues((prev) => ({ ...prev, [f.key]: e.target.value }))
                      }
                    />
                  </div>
                ))}
              </div>
            )}

            {invoiceError && <div className="error">{invoiceError}</div>}
          </div>
        </Modal>
      )}

      {/* Modal: Cargar pago a proveedor / Cobro de cliente */}
      {payingInvoice && (
        <Modal
          kicker={
            payingInvoice.modo === 'compra'
              ? 'Pago a proveedor (afecta banco y contabilidad)'
              : 'Cobro de cliente (afecta banco y contabilidad)'
          }
          title={
            payingInvoice.modo === 'compra'
              ? `Cargar pago · ${payingInvoice.numero_factura}`
              : `Registrar cobro · ${payingInvoice.numero_factura}`
          }
          wide
          onClose={() => setPayingInvoice(null)}
          footer={
            <>
              <button type="button" className="ghost" onClick={() => setPayingInvoice(null)}>
                Cancelar
              </button>
              <button
                type="button"
                className="primary btn-inline"
                disabled={savingPayment}
                onClick={() => void confirmPayment()}
              >
                <Icon name="check" size={15} />
                {savingPayment
                  ? 'Registrando…'
                  : payingInvoice.modo === 'compra'
                    ? 'Confirmar pago a proveedor'
                    : 'Confirmar cobro'}
              </button>
            </>
          }
        >
          <div className="form-stack">
            <div className="fiscal-summary-strip">
              <span>
                {payingInvoice.modo === 'compra' ? 'Proveedor' : 'Cliente'}:{' '}
                <strong>
                  {payingInvoice.modo === 'compra'
                    ? payingInvoice.emisor_nombre
                    : payingInvoice.receptor_nombre}
                </strong>
              </span>
              {payingInvoice.orden_codigo && (
                <span>
                  Orden: <strong className="mono">{payingInvoice.orden_codigo}</strong>
                </span>
              )}
              <span>
                Saldo pendiente:{' '}
                <strong className="mono">
                  {fmtMoney(payingInvoice.saldo_pendiente, payingInvoice.moneda)}
                </strong>
              </span>
            </div>

            {payingInvoice.modo === 'venta' &&
              (payingInvoice.condicion_pago === 'credito' ||
                payingInvoice.condicion_pago === 'cashea') &&
              (payingInvoice.plan_cuotas?.length ?? 0) > 0 && (
                <div className="columns-editor">
                  <div className="columns-head">
                    <span>
                      Plan {payingInvoice.condicion_pago === 'cashea' ? 'Cashea' : 'de crédito'} (
                      {payingInvoice.cantidad_cuotas ?? 0} cuotas · Inicial{' '}
                      {payingInvoice.porcentaje_pago_inicial ?? '0'}%)
                    </span>
                    <button
                      type="button"
                      className="ghost"
                      onClick={() => {
                        setPayCuotaNumero(null);
                        setPayAmount(String(toNum(payingInvoice.saldo_pendiente)));
                        setPayNotes('Liquidación total del saldo pendiente');
                      }}
                    >
                      Liquidar saldo total
                    </button>
                  </div>
                  <div className="table-scroll">
                    <table className="data compact">
                      <thead>
                        <tr>
                          <th>Tramo</th>
                          <th>Vence</th>
                          <th className="num">Monto</th>
                          <th className="num">Pendiente</th>
                          <th>Estado</th>
                          <th />
                        </tr>
                      </thead>
                      <tbody>
                        {payingInvoice.plan_cuotas!.map((tramo) => {
                          const isSelected = payCuotaNumero === tramo.numero;
                          return (
                            <tr key={tramo.numero}>
                              <td className="cell-main">{tramo.etiqueta}</td>
                              <td>{formatDate(tramo.fecha_vencimiento)}</td>
                              <td className="num">{fmtMoney(tramo.monto, payingInvoice.moneda)}</td>
                              <td className="num cell-main">
                                {fmtMoney(tramo.saldo_pendiente, payingInvoice.moneda)}
                              </td>
                              <td>
                                <span
                                  className={`pill ${
                                    tramo.estado === 'pagada'
                                      ? 'ok'
                                      : tramo.estado === 'parcial'
                                        ? 'progress'
                                        : 'alert'
                                  }`}
                                >
                                  {tramo.estado === 'pagada'
                                    ? 'Pagada'
                                    : tramo.estado === 'parcial'
                                      ? 'Parcial'
                                      : 'Pendiente'}
                                </span>
                              </td>
                              <td style={{ textAlign: 'right' }}>
                                {tramo.estado !== 'pagada' && (
                                  <button
                                    type="button"
                                    className={isSelected ? 'primary btn-inline' : 'ghost btn-inline'}
                                    onClick={() => {
                                      setPayCuotaNumero(tramo.numero);
                                      setPayAmount(String(toNum(tramo.saldo_pendiente)));
                                      setPayNotes(tramo.etiqueta);
                                    }}
                                  >
                                    {isSelected ? 'Seleccionada' : 'Cobrar'}
                                  </button>
                                )}
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}

            <div className="field">
              <label htmlFor="pay-bank">Cuenta bancaria o caja afectada *</label>
              <select
                id="pay-bank"
                value={payBankId}
                onChange={(e) => setPayBankId(e.target.value)}
              >
                {bankAccounts.map((acc) => {
                  const bankInfo = banks.find((b) => b.cuenta_contable_id === acc.id);
                  return (
                    <option key={acc.id} value={acc.id}>
                      {bankInfo
                        ? `${bankInfo.banco_nombre}${bankInfo.numero_cuenta ? ` (${bankInfo.numero_cuenta})` : ''} · ${acc.codigo}`
                        : `${acc.codigo} · ${acc.nombre}`}{' '}
                      — Saldo: {fmtMoney(acc.saldo, acc.moneda)}
                    </option>
                  );
                })}
              </select>
            </div>

            {payingInvoice.modo === 'compra' && (
              <div className="field">
                <label htmlFor="pay-budget">
                  Presupuesto de empresa a afectar (opcional)
                </label>
                <select
                  id="pay-budget"
                  value={payBudgetId}
                  onChange={(e) => setPayBudgetId(e.target.value)}
                >
                  <option value="">— Sin descontar de presupuesto —</option>
                  {budgets
                    .filter((b) => b.estado === 'activo')
                    .map((b) => (
                      <option key={b.id} value={b.id}>
                        {b.empresa_nombre} · {b.nombre} ({b.periodo}) — Disp:{' '}
                        {fmtMoney(b.monto_disponible, b.moneda)}
                      </option>
                    ))}
                </select>
              </div>
            )}

            <div className="form-row">
              <div className="field">
                <label htmlFor="pay-amount">Monto *</label>
                <input
                  id="pay-amount"
                  type="number"
                  min="0.01"
                  step="0.01"
                  max={toNum(payingInvoice.saldo_pendiente)}
                  value={payAmount}
                  onChange={(e) => setPayAmount(e.target.value)}
                />
              </div>
              <div className="field">
                <label htmlFor="pay-method">Método de pago *</label>
                <select
                  id="pay-method"
                  value={payMethod}
                  onChange={(e) => {
                    const next = e.target.value as PaymentMethod;
                    setPayMethod(next);
                    if (next === 'binance') setPayBankName('Binance');
                    else if (next === 'zelle') setPayBankName('Zelle');
                    else if (next === 'efectivo') setPayBankName('Caja / Efectivo');
                  }}
                >
                  {(Object.keys(METHOD_LABEL) as PaymentMethod[]).map((m) => (
                    <option key={m} value={m}>
                      {METHOD_LABEL[m]}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div className="form-row">
              <div className="field">
                <label htmlFor="pay-bank-name">Banco / Plataforma *</label>
                <input
                  id="pay-bank-name"
                  placeholder="Ej. Banesco, Mercantil, BDV, Binance, Zelle…"
                  value={payBankName}
                  onChange={(e) => setPayBankName(e.target.value)}
                />
              </div>
              <div className="field">
                <label htmlFor="pay-ref">Número de referencia</label>
                <input
                  id="pay-ref"
                  placeholder="Ej. 00482910 / TXID / Ref. Zelle"
                  value={payRef}
                  onChange={(e) => setPayRef(e.target.value)}
                />
              </div>
            </div>

            <div className="form-row">
              <div className="field">
                <label htmlFor="pay-prov-name">
                  {payingInvoice.modo === 'compra' ? 'Nombre del proveedor' : 'Nombre del cliente'}
                </label>
                <input
                  id="pay-prov-name"
                  value={payProviderName}
                  onChange={(e) => setPayProviderName(e.target.value)}
                />
              </div>
              <div className="field">
                <label htmlFor="pay-prov-rif">RIF / Cédula</label>
                <input
                  id="pay-prov-rif"
                  placeholder="Ej. J-40123456-7"
                  value={payProviderRif}
                  onChange={(e) => setPayProviderRif(e.target.value)}
                />
              </div>
            </div>

            <div className="form-row">
              <div className="field">
                <label htmlFor="pay-prov-datos">
                  Datos de pago del {payingInvoice.modo === 'compra' ? 'proveedor' : 'cliente'}
                </label>
                <input
                  id="pay-prov-datos"
                  placeholder="Ej. Teléfono Pago Móvil, correo Zelle/Binance, N.º de cuenta…"
                  value={payProviderDetails}
                  onChange={(e) => setPayProviderDetails(e.target.value)}
                />
              </div>
              <div className="field">
                <label htmlFor="pay-date">Fecha de pago</label>
                <input
                  id="pay-date"
                  type="date"
                  value={payDate}
                  onChange={(e) => setPayDate(e.target.value)}
                />
              </div>
            </div>

            <div className="field">
              <label htmlFor="pay-voucher">
                Documento de comprobante de pago (PDF, PNG, JPG)
              </label>
              <input
                id="pay-voucher"
                type="file"
                accept=".pdf,.png,.jpg,.jpeg,.webp"
                onChange={(e) => setPayVoucherFile(e.target.files?.[0] ?? null)}
              />
              {payVoucherFile && (
                <span className="cell-sub">
                  Archivo seleccionado: <strong>{payVoucherFile.name}</strong> (
                  {(payVoucherFile.size / 1024).toFixed(1)} KB)
                </span>
              )}
            </div>

            <div className="field">
              <label htmlFor="pay-notes">Notas adicionales (opcional)</label>
              <input
                id="pay-notes"
                placeholder="Detalle del pago o abono…"
                value={payNotes}
                onChange={(e) => setPayNotes(e.target.value)}
              />
            </div>

            {selectedPayBank && (
              <div className="fiscal-impact-note">
                <Icon name="scale" size={15} />
                <span>
                  {payingInvoice.modo === 'compra'
                    ? `Impacto contable: debita Cuentas por Pagar y acredita ${selectedPayBank.codigo} · ${selectedPayBank.nombre} (disminuye su saldo).`
                    : `Impacto contable: debita ${selectedPayBank.codigo} · ${selectedPayBank.nombre} (incrementa su saldo) y acredita Cuentas por Cobrar.`}
                </span>
              </div>
            )}

            {paymentError && <div className="error">{paymentError}</div>}
          </div>
        </Modal>
      )}

      {viewingInvoice && (
        <InvoiceModal
          invoice={viewingInvoice}
          dynamicFields={fiscalConfig?.campos_dinamicos ?? []}
          onClose={() => setViewingInvoice(null)}
        />
      )}

      {viewingVoucher && (
        <Modal
          kicker="Soporte de pago"
          title={viewingVoucher.title}
          wide
          onClose={closeVoucherPreview}
          footer={
            <>
              <a
                href={viewingVoucher.url}
                download={viewingVoucher.fileName}
                className="ghost btn-inline"
              >
                <Icon name="download" size={15} /> Descargar comprobante
              </a>
              <button type="button" className="primary" onClick={closeVoucherPreview}>
                Cerrar
              </button>
            </>
          }
        >
          {viewingVoucher.mime.startsWith('image/') ? (
            <div style={{ textAlign: 'center' }}>
              <img
                src={viewingVoucher.url}
                alt={viewingVoucher.fileName}
                style={{ maxWidth: '100%', maxHeight: '70vh', borderRadius: 8 }}
              />
            </div>
          ) : (
            <iframe
              title={viewingVoucher.fileName}
              src={viewingVoucher.url}
              style={{ width: '100%', height: '70vh', border: '1px solid var(--line)', borderRadius: 8 }}
            />
          )}
        </Modal>
      )}
    </div>
  );
}
