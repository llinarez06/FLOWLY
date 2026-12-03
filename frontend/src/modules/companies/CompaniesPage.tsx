import { useCallback, useEffect, useMemo, useState, type CSSProperties } from 'react';
import { Link } from 'react-router-dom';
import { ApiError, apiGet, apiPatch, apiPost } from '../../core/api';
import { toast } from '../../core/toast';
import type { TreasuryCompany } from '../../core/treasury';
import { Icon } from '../../components/Icon';
import { Modal } from '../../components/Modal';

type CompanyFormState = {
  nombre: string;
  rif: string;
  direccion_fiscal: string;
  telefono: string;
  correo: string;
  moneda: string;
  activa: boolean;
};

const EMPTY_FORM: CompanyFormState = {
  nombre: '',
  rif: '',
  direccion_fiscal: '',
  telefono: '',
  correo: '',
  moneda: 'VES',
  activa: true,
};

const CURRENCIES = [
  { code: 'VES', label: 'VES — Bolívar (Bs)' },
  { code: 'USD', label: 'USD — Dólar estadounidense' },
  { code: 'EUR', label: 'EUR — Euro' },
  { code: 'COP', label: 'COP — Peso colombiano' },
];

export function CompaniesPage() {
  const [companies, setCompanies] = useState<TreasuryCompany[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useState('');
  const [showInactive, setShowInactive] = useState(true);

  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<TreasuryCompany | null>(null);
  const [form, setForm] = useState<CompanyFormState>(EMPTY_FORM);
  const [formError, setFormError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [togglingId, setTogglingId] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await apiGet<TreasuryCompany[]>('/treasury/companies');
      setCompanies(data);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'No se pudieron cargar las empresas');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return companies.filter((c) => {
      if (!showInactive && !c.activa) return false;
      if (!q) return true;
      return (
        c.nombre.toLowerCase().includes(q) ||
        c.rif.toLowerCase().includes(q) ||
        (c.correo || '').toLowerCase().includes(q) ||
        (c.direccion_fiscal || '').toLowerCase().includes(q)
      );
    });
  }, [companies, query, showInactive]);

  const activeCount = useMemo(() => companies.filter((c) => c.activa).length, [companies]);
  const currenciesList = useMemo(() => {
    const set = new Set(companies.map((c) => c.moneda).filter(Boolean));
    return Array.from(set).join(', ') || 'VES';
  }, [companies]);

  function openCreate() {
    setEditing(null);
    setForm(EMPTY_FORM);
    setFormError(null);
    setModalOpen(true);
  }

  function openEdit(comp: TreasuryCompany) {
    setEditing(comp);
    setForm({
      nombre: comp.nombre,
      rif: comp.rif || '',
      direccion_fiscal: comp.direccion_fiscal || '',
      telefono: comp.telefono || '',
      correo: comp.correo || '',
      moneda: comp.moneda || 'VES',
      activa: comp.activa,
    });
    setFormError(null);
    setModalOpen(true);
  }

  async function saveCompany() {
    const nombre = form.nombre.trim();
    if (nombre.length < 2) {
      const msg = 'Ingrese una razón social válida (al menos 2 caracteres).';
      setFormError(msg);
      toast.error(msg);
      return;
    }
    setSaving(true);
    setFormError(null);
    try {
      if (editing) {
        const updated = await apiPatch<TreasuryCompany>(`/treasury/companies/${editing.id}`, {
          nombre,
          rif: form.rif.trim(),
          direccion_fiscal: form.direccion_fiscal.trim(),
          telefono: form.telefono.trim(),
          correo: form.correo.trim(),
          moneda: form.moneda.trim().toUpperCase() || 'VES',
          activa: form.activa,
        });
        setCompanies((prev) => prev.map((c) => (c.id === updated.id ? updated : c)));
        toast.success(`Empresa «${updated.nombre}» actualizada correctamente.`);
      } else {
        const created = await apiPost<TreasuryCompany>('/treasury/companies', {
          nombre,
          rif: form.rif.trim(),
          direccion_fiscal: form.direccion_fiscal.trim(),
          telefono: form.telefono.trim(),
          correo: form.correo.trim(),
          moneda: form.moneda.trim().toUpperCase() || 'VES',
        });
        setCompanies((prev) => [...prev, created]);
        toast.success(
          `Empresa «${created.nombre}» creada con su plan de cuentas, plantilla fiscal y bancos iniciales.`,
        );
      }
      setModalOpen(false);
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : 'No se pudo guardar la empresa.';
      setFormError(msg);
      toast.error(msg, 'Error al guardar empresa');
    } finally {
      setSaving(false);
    }
  }

  async function toggleActive(comp: TreasuryCompany) {
    if (comp.activa && activeCount <= 1) {
      toast.error('Debe mantener al menos una empresa activa para operar en Pagos y tesorería.');
      return;
    }
    setTogglingId(comp.id);
    try {
      const updated = await apiPatch<TreasuryCompany>(`/treasury/companies/${comp.id}`, {
        activa: !comp.activa,
      });
      setCompanies((prev) => prev.map((c) => (c.id === updated.id ? updated : c)));
      toast.success(
        updated.activa
          ? `Empresa «${updated.nombre}» activada correctamente.`
          : `Empresa «${updated.nombre}» desactivada correctamente.`,
      );
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : 'No se pudo actualizar el estado.');
    } finally {
      setTogglingId(null);
    }
  }

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <span className="kicker">Configuración · Multiempresa</span>
          <h1>Empresas</h1>
          <p className="subtitle">
            Configure las empresas con las que operará su organización. Cada empresa administra de
            forma independiente su inventario, órdenes, CxP/CxC, presupuestos, bancos, facturación
            fiscal, notas de entrega y contabilidad en Pagos y tesorería.
          </p>
        </div>
        <div className="actions-row">
          <Link to="/payments" className="ghost btn-inline">
            <Icon name="banknote" size={16} /> Ir a Pagos y tesorería
          </Link>
          <button type="button" className="primary btn-inline" onClick={openCreate}>
            <Icon name="plus" size={16} /> Nueva empresa
          </button>
        </div>
      </div>

      <div className="kpi-grid">
        <div className="kpi tone-total">
          <div className="kpi-top">
            <span className="icon-circle">
              <Icon name="building-2" size={20} />
            </span>
            <span className="pill ok subtle">Multiempresa</span>
          </div>
          <div className="figure mono">{companies.length}</div>
          <div className="label">Empresas configuradas</div>
          <div className="amount">Con aislamiento completo en tesorería</div>
        </div>

        <div className="kpi tone-ok" style={{ '--kpi-accent': 'var(--green)' } as CSSProperties}>
          <div className="kpi-top">
            <span className="icon-circle">
              <Icon name="circle-check" size={20} />
            </span>
            <span className="pill progress subtle">Disponibles</span>
          </div>
          <div className="figure mono">{activeCount}</div>
          <div className="label">Empresas activas</div>
          <div className="amount">{companies.length - activeCount} inactivas en el catálogo</div>
        </div>

        <div className="kpi tone-neutral" style={{ '--kpi-accent': '#1e40af' } as CSSProperties}>
          <div className="kpi-top">
            <span className="icon-circle">
              <Icon name="banknote" size={20} />
            </span>
            <span className="pill neutral subtle">Divisas</span>
          </div>
          <div className="figure mono">{currenciesList}</div>
          <div className="label">Monedas base</div>
          <div className="amount">Configuradas por razón social</div>
        </div>
      </div>

      {error && (
        <div className="error" role="alert">
          {error}
        </div>
      )}

      <div className="card table-card">
        <div className="table-head">
          <div>
            <h3>Catálogo de empresas</h3>
            <p className="card-sub">
              Seleccione «Abrir tesorería» para operar inmediatamente los módulos financieros de
              cualquier empresa activa.
            </p>
          </div>
          <div className="table-tools">
            <label className="search-input" htmlFor="comp-search">
              <Icon name="search" size={15} />
              <input
                id="comp-search"
                type="search"
                placeholder="Buscar por razón social, RIF o correo…"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
              />
            </label>
            <label className="inline-check">
              <input
                type="checkbox"
                checked={showInactive}
                onChange={(e) => setShowInactive(e.target.checked)}
              />{' '}
              Mostrar inactivas
            </label>
            <button
              type="button"
              className="ghost btn-inline"
              onClick={() => void load()}
              disabled={loading}
            >
              <Icon name="refresh" size={15} /> Actualizar
            </button>
          </div>
        </div>

        {loading ? (
          <div className="loading" style={{ padding: '2rem' }}>
            <Icon name="loader" size={20} /> Cargando empresas…
          </div>
        ) : (
          <div className="table-scroll">
            <table className="data">
              <thead>
                <tr>
                  <th>Razón social</th>
                  <th>RIF</th>
                  <th>Moneda</th>
                  <th>Dirección fiscal y contacto</th>
                  <th>Estado</th>
                  <th style={{ textAlign: 'right' }}>Acciones</th>
                </tr>
              </thead>
              <tbody>
                {filtered.map((c) => (
                  <tr key={c.id}>
                    <td>
                      <div className="cell-main">{c.nombre}</div>
                    </td>
                    <td className="mono">{c.rif || '—'}</td>
                    <td>
                      <span className="pill neutral subtle">{c.moneda}</span>
                    </td>
                    <td>
                      <div>{c.direccion_fiscal || 'Sin dirección fiscal registrada'}</div>
                      {(c.telefono || c.correo) && (
                        <div className="cell-sub">
                          {[c.telefono, c.correo].filter(Boolean).join(' · ')}
                        </div>
                      )}
                    </td>
                    <td>
                      <span className={`pill ${c.activa ? 'ok' : 'alert'}`}>
                        <span className="dot" />
                        {c.activa ? 'Activa' : 'Inactiva'}
                      </span>
                    </td>
                    <td style={{ textAlign: 'right' }}>
                      <div className="row-actions" style={{ justifyContent: 'flex-end' }}>
                        {c.activa && (
                          <Link
                            to={`/payments?company=${encodeURIComponent(c.id)}`}
                            className="ghost btn-inline"
                          >
                            <Icon name="arrow-up-right" size={14} /> Abrir tesorería
                          </Link>
                        )}
                        <button type="button" className="ghost" onClick={() => openEdit(c)}>
                          Editar
                        </button>
                        <button
                          type="button"
                          className="ghost"
                          disabled={togglingId === c.id}
                          onClick={() => void toggleActive(c)}
                        >
                          {c.activa ? 'Desactivar' : 'Activar'}
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
                {filtered.length === 0 && (
                  <tr>
                    <td colSpan={6} className="empty">
                      No se encontraron empresas con los filtros aplicados.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {modalOpen && (
        <Modal
          kicker="Configuración multiempresa"
          title={editing ? `Editar empresa · ${editing.nombre}` : 'Nueva empresa'}
          onClose={() => !saving && setModalOpen(false)}
          footer={
            <>
              <button
                type="button"
                className="ghost"
                onClick={() => setModalOpen(false)}
                disabled={saving}
              >
                Cancelar
              </button>
              <button
                type="button"
                className="primary btn-inline"
                disabled={saving}
                onClick={() => void saveCompany()}
              >
                <Icon name={saving ? 'loader' : 'save'} size={15} />{' '}
                {saving ? 'Guardando…' : editing ? 'Guardar cambios' : 'Crear empresa'}
              </button>
            </>
          }
        >
          <div className="form-stack">
            <p className="card-sub" style={{ margin: 0 }}>
              {editing
                ? 'Actualice los datos fiscales y de contacto de esta razón social.'
                : 'Al crear la empresa se inicializarán automáticamente su plan de cuentas, mapeo contable, plantilla de facturación fiscal y cuentas base de banco y caja.'}
            </p>
            <div className="form-row">
              <div className="field">
                <label htmlFor="cfg-comp-name">Razón social *</label>
                <input
                  id="cfg-comp-name"
                  type="text"
                  maxLength={160}
                  placeholder="Ej. Grupo Empresarial Demo, C.A."
                  value={form.nombre}
                  onChange={(e) => setForm({ ...form, nombre: e.target.value })}
                />
              </div>
              <div className="field">
                <label htmlFor="cfg-comp-rif">RIF / Identificación fiscal</label>
                <input
                  id="cfg-comp-rif"
                  type="text"
                  maxLength={40}
                  placeholder="J-12345678-9"
                  value={form.rif}
                  onChange={(e) => setForm({ ...form, rif: e.target.value })}
                />
              </div>
            </div>

            <div className="form-row">
              <div className="field">
                <label htmlFor="cfg-comp-moneda">Moneda base</label>
                <select
                  id="cfg-comp-moneda"
                  value={form.moneda}
                  onChange={(e) => setForm({ ...form, moneda: e.target.value })}
                >
                  {CURRENCIES.map((cur) => (
                    <option key={cur.code} value={cur.code}>
                      {cur.label}
                    </option>
                  ))}
                </select>
              </div>
              <div className="field">
                <label htmlFor="cfg-comp-tel">Teléfono</label>
                <input
                  id="cfg-comp-tel"
                  type="text"
                  maxLength={60}
                  placeholder="+58 212 000-0000"
                  value={form.telefono}
                  onChange={(e) => setForm({ ...form, telefono: e.target.value })}
                />
              </div>
            </div>

            <div className="field">
              <label htmlFor="cfg-comp-correo">Correo electrónico</label>
              <input
                id="cfg-comp-correo"
                type="email"
                maxLength={160}
                placeholder="administracion@empresa.com"
                value={form.correo}
                onChange={(e) => setForm({ ...form, correo: e.target.value })}
              />
            </div>

            <div className="field">
              <label htmlFor="cfg-comp-dir">Dirección fiscal</label>
              <input
                id="cfg-comp-dir"
                type="text"
                maxLength={320}
                placeholder="Av. Principal, Edif. Empresarial, Caracas"
                value={form.direccion_fiscal}
                onChange={(e) => setForm({ ...form, direccion_fiscal: e.target.value })}
              />
            </div>

            {editing && (
              <label className="inline-check">
                <input
                  type="checkbox"
                  checked={form.activa}
                  onChange={(e) => setForm({ ...form, activa: e.target.checked })}
                />{' '}
                Empresa activa y disponible en Pagos y tesorería
              </label>
            )}

            {formError && <div className="error">{formError}</div>}
          </div>
        </Modal>
      )}
    </div>
  );
}
