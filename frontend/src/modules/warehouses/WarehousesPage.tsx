import { useCallback, useEffect, useMemo, useState, type CSSProperties } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { ApiError, apiGet, apiPatch, apiPost } from '../../core/api';
import { toast } from '../../core/toast';
import type { TreasuryCompany, Warehouse } from '../../core/treasury';
import { Icon } from '../../components/Icon';
import { Modal } from '../../components/Modal';

type WarehouseForm = {
  empresa_id: string;
  codigo: string;
  nombre: string;
  ubicacion: string;
  descripcion: string;
  activo: boolean;
};

const EMPTY_FORM: WarehouseForm = {
  empresa_id: '',
  codigo: '',
  nombre: '',
  ubicacion: '',
  descripcion: '',
  activo: true,
};

export function WarehousesPage() {
  const navigate = useNavigate();
  const [companies, setCompanies] = useState<TreasuryCompany[]>([]);
  const [warehouses, setWarehouses] = useState<Warehouse[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [companyFilter, setCompanyFilter] = useState('');
  const [query, setQuery] = useState('');

  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<Warehouse | null>(null);
  const [form, setForm] = useState<WarehouseForm>(EMPTY_FORM);
  const [formError, setFormError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [togglingId, setTogglingId] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [comps, whs] = await Promise.all([
        apiGet<TreasuryCompany[]>('/treasury/companies'),
        apiGet<Warehouse[]>('/treasury/warehouses?all_companies=true'),
      ]);
      setCompanies(comps);
      setWarehouses(whs);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'No se pudieron cargar los almacenes');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return warehouses.filter((w) => {
      if (companyFilter && w.empresa_id !== companyFilter) return false;
      if (!q) return true;
      return (
        w.codigo.toLowerCase().includes(q) ||
        w.nombre.toLowerCase().includes(q) ||
        w.ubicacion.toLowerCase().includes(q) ||
        w.empresa_nombre.toLowerCase().includes(q)
      );
    });
  }, [warehouses, companyFilter, query]);

  const activeCount = useMemo(() => warehouses.filter((w) => w.activo).length, [warehouses]);
  const totalProducts = useMemo(
    () => warehouses.reduce((acc, w) => acc + (w.productos_count || 0), 0),
    [warehouses],
  );

  function openCreate() {
    const defaultCompany =
      companyFilter || companies.find((c) => c.activa)?.id || companies[0]?.id || '';
    const companyCount = warehouses.filter((w) => w.empresa_id === defaultCompany).length;
    setEditing(null);
    setForm({
      ...EMPTY_FORM,
      empresa_id: defaultCompany,
      codigo: `ALM-${String(companyCount + 1).padStart(2, '0')}`,
    });
    setFormError(null);
    setModalOpen(true);
  }

  function openEdit(wh: Warehouse) {
    setEditing(wh);
    setForm({
      empresa_id: wh.empresa_id,
      codigo: wh.codigo,
      nombre: wh.nombre,
      ubicacion: wh.ubicacion,
      descripcion: wh.descripcion ?? '',
      activo: wh.activo,
    });
    setFormError(null);
    setModalOpen(true);
  }

  async function saveWarehouse() {
    if (!form.nombre.trim() || !form.ubicacion.trim() || (!editing && !form.codigo.trim())) {
      setFormError('Código, nombre y ubicación del almacén son obligatorios.');
      return;
    }
    if (!editing && !form.empresa_id) {
      setFormError('Seleccione la empresa a la que pertenece el almacén.');
      return;
    }
    setSaving(true);
    setFormError(null);
    try {
      if (editing) {
        await apiPatch<Warehouse>(`/treasury/warehouses/${editing.id}`, {
          nombre: form.nombre.trim(),
          ubicacion: form.ubicacion.trim(),
          descripcion: form.descripcion.trim() || null,
          activo: form.activo,
        });
        toast.success(`Almacén «${form.nombre.trim()}» actualizado.`);
      } else {
        await apiPost<Warehouse>(
          `/treasury/warehouses?empresa_id=${encodeURIComponent(form.empresa_id)}`,
          {
            codigo: form.codigo.trim(),
            nombre: form.nombre.trim(),
            ubicacion: form.ubicacion.trim(),
            descripcion: form.descripcion.trim() || null,
            activo: form.activo,
          },
        );
        toast.success(`Almacén «${form.nombre.trim()}» creado correctamente.`);
      }
      setModalOpen(false);
      await load();
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : 'No se pudo guardar el almacén';
      setFormError(msg);
      toast.error(msg, 'Error al guardar almacén');
    } finally {
      setSaving(false);
    }
  }

  async function toggleActive(wh: Warehouse) {
    setTogglingId(wh.id);
    try {
      await apiPatch<Warehouse>(`/treasury/warehouses/${wh.id}`, { activo: !wh.activo });
      toast.success(
        wh.activo
          ? `Almacén «${wh.nombre}» desactivado.`
          : `Almacén «${wh.nombre}» activado nuevamente.`,
      );
      await load();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : 'No se pudo actualizar el almacén');
    } finally {
      setTogglingId(null);
    }
  }

  function openInventoryForWarehouse(wh: Warehouse) {
    try {
      window.localStorage.setItem('flowly.treasury.companyId', wh.empresa_id);
    } catch {
      // ignorar si localStorage no está disponible
    }
    navigate(`/payments?tab=inventario&warehouse=${encodeURIComponent(wh.id)}`);
  }

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <span className="kicker">Configuración · Logística e inventario</span>
          <h1>Almacenes</h1>
          <p className="subtitle">
            Registra los almacenes y sus ubicaciones por empresa para clasificar y filtrar el
            inventario en Pagos y tesorería.
          </p>
        </div>
        <div className="actions-row">
          <Link to="/payments?tab=inventario" className="ghost btn-inline">
            <Icon name="banknote" size={15} /> Ir a Inventario
          </Link>
          <button type="button" className="primary btn-inline" onClick={openCreate}>
            <Icon name="plus" size={15} /> Nuevo almacén
          </button>
        </div>
      </div>

      {error && <div className="error">{error}</div>}

      <div className="kpi-grid">
        <div className="kpi tone-total" style={{ '--kpi-accent': '#0d9488' } as CSSProperties}>
          <div className="kpi-top">
            <span className="icon-circle">
              <Icon name="database" size={18} />
            </span>
            <span className="pill ok subtle">Por empresa</span>
          </div>
          <div className="figure">{warehouses.length}</div>
          <div className="label">Almacenes registrados</div>
          <div className="amount">{companies.length} empresa(s) configuradas</div>
        </div>

        <div className="kpi tone-ok" style={{ '--kpi-accent': '#15803d' } as CSSProperties}>
          <div className="kpi-top">
            <span className="icon-circle">
              <Icon name="circle-check" size={18} />
            </span>
            <span className="pill ok subtle">Operativos</span>
          </div>
          <div className="figure">{activeCount}</div>
          <div className="label">Almacenes activos</div>
          <div className="amount">Disponibles al cargar productos</div>
        </div>

        <div className="kpi tone-neutral" style={{ '--kpi-accent': '#1e40af' } as CSSProperties}>
          <div className="kpi-top">
            <span className="icon-circle">
              <Icon name="folder" size={18} />
            </span>
            <span className="pill progress subtle">Clasificación</span>
          </div>
          <div className="figure">{totalProducts}</div>
          <div className="label">Productos asignados</div>
          <div className="amount">Distribuidos en los almacenes</div>
        </div>
      </div>

      <div className="card table-card">
        <div className="table-head">
          <div>
            <h3>Catálogo de almacenes por empresa</h3>
            <p className="card-sub">
              Cada empresa maneja sus propios almacenes físicos o lógicos y su ubicación.
            </p>
          </div>
          <div className="table-tools">
            <select
              aria-label="Filtrar por empresa"
              value={companyFilter}
              onChange={(e) => setCompanyFilter(e.target.value)}
            >
              <option value="">Todas las empresas</option>
              {companies.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.nombre}
                </option>
              ))}
            </select>
            <label className="search-input" htmlFor="wh-search">
              <Icon name="search" size={15} />
              <input
                id="wh-search"
                placeholder="Buscar por código, nombre o ubicación…"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
              />
            </label>
          </div>
        </div>

        <div className="table-scroll">
          {loading ? (
            <div className="empty">Cargando almacenes…</div>
          ) : (
            <table className="data">
              <thead>
                <tr>
                  <th>Código</th>
                  <th>Almacén</th>
                  <th>Empresa</th>
                  <th>Ubicación</th>
                  <th className="num">Productos</th>
                  <th>Estado</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {filtered.map((wh) => (
                  <tr key={wh.id}>
                    <td className="mono">{wh.codigo}</td>
                    <td>
                      <div className="cell-main">{wh.nombre}</div>
                      {wh.descripcion && <div className="cell-sub">{wh.descripcion}</div>}
                    </td>
                    <td>{wh.empresa_nombre}</td>
                    <td>{wh.ubicacion}</td>
                    <td className="num">{wh.productos_count}</td>
                    <td>
                      <span className={`pill ${wh.activo ? 'ok' : 'neutral'} subtle`}>
                        <span className="dot" />
                        {wh.activo ? 'Activo' : 'Inactivo'}
                      </span>
                    </td>
                    <td style={{ textAlign: 'right' }}>
                      <div className="row-actions">
                        <button
                          type="button"
                          className="ghost"
                          onClick={() => openInventoryForWarehouse(wh)}
                          title="Ver productos de este almacén"
                        >
                          <Icon name="arrow-up-right" size={15} /> Inventario
                        </button>
                        <button
                          type="button"
                          className="ghost"
                          onClick={() => openEdit(wh)}
                          title="Editar almacén"
                        >
                          <Icon name="sliders-horizontal" size={15} /> Editar
                        </button>
                        <button
                          type="button"
                          className="ghost"
                          disabled={togglingId === wh.id}
                          onClick={() => void toggleActive(wh)}
                        >
                          {wh.activo ? 'Desactivar' : 'Activar'}
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
                {filtered.length === 0 && (
                  <tr>
                    <td colSpan={7} className="empty">
                      No hay almacenes registrados. Pulsa «Nuevo almacén» para crear el primero.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          )}
        </div>
      </div>

      {modalOpen && (
        <Modal
          kicker="Configuración · Almacenes"
          title={editing ? `Editar almacén ${editing.codigo}` : 'Nuevo almacén'}
          onClose={() => setModalOpen(false)}
          wide
          footer={
            <>
              <button type="button" className="ghost" onClick={() => setModalOpen(false)}>
                Cancelar
              </button>
              <button
                type="button"
                className="primary"
                disabled={saving}
                onClick={() => void saveWarehouse()}
              >
                {saving ? 'Guardando…' : 'Guardar almacén'}
              </button>
            </>
          }
        >
          <div className="form-stack">
            <div className="form-row">
              <div className="field">
                <label htmlFor="wh-company">Empresa</label>
                <select
                  id="wh-company"
                  value={form.empresa_id}
                  disabled={Boolean(editing)}
                  onChange={(e) => setForm((f) => ({ ...f, empresa_id: e.target.value }))}
                >
                  {companies.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.nombre}
                    </option>
                  ))}
                </select>
              </div>
              <div className="field">
                <label htmlFor="wh-code">Código</label>
                <input
                  id="wh-code"
                  value={form.codigo}
                  disabled={Boolean(editing)}
                  placeholder="Ej. ALM-01"
                  onChange={(e) => setForm((f) => ({ ...f, codigo: e.target.value }))}
                />
              </div>
            </div>
            <div className="field">
              <label htmlFor="wh-name">Nombre del almacén</label>
              <input
                id="wh-name"
                value={form.nombre}
                placeholder="Ej. Almacén Central Caracas"
                onChange={(e) => setForm((f) => ({ ...f, nombre: e.target.value }))}
              />
            </div>
            <div className="field">
              <label htmlFor="wh-loc">Ubicación</label>
              <input
                id="wh-loc"
                value={form.ubicacion}
                placeholder="Ej. Zona Industrial La Yaguara, Galpón 4, Pasillo B"
                onChange={(e) => setForm((f) => ({ ...f, ubicacion: e.target.value }))}
              />
            </div>
            <div className="field">
              <label htmlFor="wh-desc">Descripción / notas (opcional)</label>
              <input
                id="wh-desc"
                value={form.descripcion}
                placeholder="Ej. Almacén principal de materia prima y repuestos"
                onChange={(e) => setForm((f) => ({ ...f, descripcion: e.target.value }))}
              />
            </div>
            <label className="inline-check">
              <input
                type="checkbox"
                checked={form.activo}
                onChange={(e) => setForm((f) => ({ ...f, activo: e.target.checked }))}
              />{' '}
              Almacén activo (disponible al cargar inventario)
            </label>
            {formError && <div className="error">{formError}</div>}
          </div>
        </Modal>
      )}
    </div>
  );
}
