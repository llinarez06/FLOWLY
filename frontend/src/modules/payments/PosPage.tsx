import { useCallback, useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { ApiError, apiGet } from '../../core/api';
import { can, useAuth } from '../../core/auth';
import { toast } from '../../core/toast';
import type { Case } from '../../core/taxonomy';
import type {
  Account,
  BankAccount,
  Branch,
  FiscalConfig,
  FiscalInvoice,
  Product,
  TreasuryCompany,
  Warehouse,
} from '../../core/treasury';
import { Icon } from '../../components/Icon';
import { InvoiceModal } from './InvoiceModal';
import { PosTab } from './PosTab';

type PosCustomer = {
  id: string;
  codigo: string;
  nombre: string;
  rif: string;
  direccion: string;
  definicion_nombre: string;
};

type PosPaymentAccounts = {
  banks: Array<{
    id: string;
    cuenta_contable_id: string;
    banco_nombre: string;
    numero_cuenta: string;
    moneda: string;
    activa: boolean;
  }>;
  cash_accounts: Array<{
    id: string;
    codigo: string;
    nombre: string;
    es_banco_caja: boolean;
    activa: boolean;
  }>;
};

function customerToCase(c: PosCustomer): Case {
  return {
    id: c.id,
    definicion_id: '',
    definicion_nombre: c.definicion_nombre,
    codigo: c.codigo,
    nombre: c.nombre,
    datos: { rif: c.rif, direccion: c.direccion },
    activa: true,
    created_at: '',
    updated_at: '',
  };
}

/** Pantalla dedicada de Punto de Venta para perfiles de Sucursal / Tienda. */
export function PosPage() {
  const me = useAuth((s) => s.me);
  const navigate = useNavigate();
  const canSell = can(me, 'pos', 'vender') || can(me, 'pagos', 'crear');
  const canSeeCxc = can(me, 'pagos', 'leer');

  const [companies, setCompanies] = useState<TreasuryCompany[]>([]);
  const [companyId, setCompanyId] = useState<string>(me?.sucursal_empresa_id ?? '');
  const [branches, setBranches] = useState<Branch[]>([]);
  const [warehouses, setWarehouses] = useState<Warehouse[]>([]);
  const [products, setProducts] = useState<Product[]>([]);
  const [customers, setCustomers] = useState<Case[]>([]);
  const [banks, setBanks] = useState<BankAccount[]>([]);
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [fiscalConfig, setFiscalConfig] = useState<FiscalConfig | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [viewingInvoice, setViewingInvoice] = useState<FiscalInvoice | null>(null);

  const lockedCompanyId = me?.sucursal_empresa_id ?? null;

  useEffect(() => {
    if (lockedCompanyId) setCompanyId(lockedCompanyId);
  }, [lockedCompanyId]);

  const load = useCallback(async () => {
    setError(null);
    try {
      let effective = lockedCompanyId ?? companyId;
      if (!lockedCompanyId) {
        const comps = await apiGet<TreasuryCompany[]>('/treasury/companies');
        setCompanies(comps);
        const valid = comps.find((c) => c.id === effective && c.activa);
        effective = valid?.id ?? comps.find((c) => c.activa)?.id ?? comps[0]?.id ?? '';
        if (effective !== companyId) setCompanyId(effective);
      }
      const eq = effective ? `?empresa_id=${encodeURIComponent(effective)}` : '';
      const [brs, whs, prods, payAccs, cfg, custs] = await Promise.all([
        apiGet<Branch[]>(`/treasury/branches${eq}`).catch(() => [] as Branch[]),
        apiGet<Warehouse[]>(`/treasury/warehouses${eq}`).catch(() => [] as Warehouse[]),
        apiGet<Product[]>(`/treasury/products${eq}${eq ? '&' : '?'}limit=1000`),
        apiGet<PosPaymentAccounts>(`/treasury/pos/payment-accounts${eq}`).catch(() => ({
          banks: [],
          cash_accounts: [],
        })),
        apiGet<FiscalConfig>(`/treasury/fiscal-config${eq}`).catch(() => null),
        apiGet<PosCustomer[]>('/treasury/pos/customers').catch(() => [] as PosCustomer[]),
      ]);
      setBranches(brs);
      setWarehouses(whs);
      setProducts(prods);
      setBanks(
        payAccs.banks.map(
          (b): BankAccount => ({
            id: b.id,
            empresa_id: effective || null,
            empresa_nombre: null,
            cuenta_contable_id: b.cuenta_contable_id,
            cuenta_contable_codigo: '',
            cuenta_contable_nombre: '',
            banco_nombre: b.banco_nombre,
            numero_cuenta: b.numero_cuenta,
            tipo_cuenta: 'corriente',
            titular: '',
            moneda: b.moneda,
            saldo_inicial: '0',
            saldo_actual: '0',
            activa: b.activa,
            created_at: '',
          }),
        ),
      );
      setAccounts(
        payAccs.cash_accounts.map(
          (a): Account => ({
            id: a.id,
            codigo: a.codigo,
            nombre: a.nombre,
            tipo: 'activo',
            naturaleza: 'deudora',
            es_banco_caja: a.es_banco_caja,
            moneda: cfg?.moneda_defecto ?? 'VES',
            activa: a.activa,
            debe_total: '0',
            haber_total: '0',
            saldo: '0',
          }),
        ),
      );
      setFiscalConfig(cfg);
      setCustomers(custs.map(customerToCase));
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'No se pudo cargar el POS / Caja');
    } finally {
      setLoading(false);
    }
  }, [companyId, lockedCompanyId]);

  useEffect(() => {
    void load();
  }, [load]);

  const activeCompany = useMemo(
    () => companies.find((c) => c.id === companyId) ?? null,
    [companies, companyId],
  );
  const companyName = me?.sucursal_empresa_nombre ?? activeCompany?.nombre ?? '';
  const currency = fiscalConfig?.moneda_defecto ?? activeCompany?.moneda ?? 'VES';

  return (
    <section className="page">
      <div className="page-head">
        <div>
          <div className="eyebrow">Operación · Punto de venta</div>
          <h1>POS / Caja</h1>
          <p className="muted">
            {me?.sucursal_nombre
              ? `Sucursal ${me.sucursal_codigo ?? ''} · ${me.sucursal_nombre}`
              : 'Selecciona la sucursal o tienda y vende productos del inventario.'}
          </p>
        </div>
        {!lockedCompanyId && companies.length > 1 && (
          <div className="actions-row">
            <select
              aria-label="Empresa del POS"
              value={companyId}
              onChange={(e) => {
                setLoading(true);
                setCompanyId(e.target.value);
              }}
            >
              {companies
                .filter((c) => c.activa)
                .map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.nombre}
                  </option>
                ))}
            </select>
          </div>
        )}
      </div>

      {error && <div className="error">{error}</div>}
      {!canSell && (
        <div className="notice" role="status">
          <span>
            <Icon name="shield-check" size={14} /> Tu rol puede consultar el POS pero no registrar
            ventas. Solicita el permiso «POS / Caja → Vender / Cobrar en caja».
          </span>
        </div>
      )}

      {loading ? (
        <div className="card loading">
          <Icon name="loader" size={20} /> Cargando POS / Caja…
        </div>
      ) : (
        <PosTab
          companyId={companyId}
          companyName={companyName}
          currency={currency}
          userBranchId={me?.sucursal_id ?? null}
          branches={branches}
          warehouses={warehouses}
          products={products}
          cases={customers}
          banks={banks}
          accounts={accounts}
          fiscalConfig={fiscalConfig}
          canSell={canSell}
          onRefresh={load}
          onNotice={(msg) => toast.success(msg)}
          onOpenInvoice={(inv) => setViewingInvoice(inv)}
          onGoToCxc={() => {
            if (canSeeCxc) navigate('/payments?tab=cuentas');
            else toast.error('Tu rol no tiene acceso a CxC y Cobros en Pagos y tesorería.');
          }}
        />
      )}

      {viewingInvoice && (
        <InvoiceModal
          invoice={viewingInvoice}
          dynamicFields={fiscalConfig?.campos_dinamicos ?? []}
          onClose={() => setViewingInvoice(null)}
        />
      )}
    </section>
  );
}
