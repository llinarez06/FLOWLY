import { useCallback, useEffect, useMemo, useState, type CSSProperties } from 'react';
import { Link } from 'react-router-dom';
import { ApiError, apiGet, apiPatch, apiPost } from '../../core/api';
import { toast } from '../../core/toast';
import {
  BRANCH_TYPE_LABEL,
  type Branch,
  type BranchType,
  type TreasuryCompany,
  type Warehouse,
} from '../../core/treasury';
import { Icon } from '../../components/Icon';
import { Modal } from '../../components/Modal';

type BranchForm = {
  empresa_id: string;
  almacen_id: string;
  codigo: string;
  nombre: string;
  tipo: BranchType;
  ubicacion: string;
  telefono: string;
  responsable: string;
  activa: boolean;
};

const EMPTY_FORM: BranchForm = {
  empresa_id: '',
  almacen_id: '',
  codigo: '',
  nombre: '',
  tipo: 'sucursal',
  ubicacion: '',
  telefono: '',
  responsable: '',
  activa: true,
};

export function BranchesPage() {
  const [companies, setCompanies] = useState<TreasuryCompany[]>([]);
  const [branches, setBranches] = useState<Branch[]>([]);
  const [warehouses, setWarehouses] = useState<Warehouse[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [companyFilter, setCompanyFilter] = useState('');
  const [typeFilter, setTypeFilter] = useState('');
  const [query, setQuery] = useState('');

  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<Branch | null>(null);
  const [form, setForm] = useState<BranchForm>(EMPTY_FORM);
  const [formError, setFormError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [togglingId, setTogglingId] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [comps, brs, whs] = await Promise.all([
        apiGet<TreasuryCompany[]>('/treasury/companies'),
        apiGet<Branch[]>('/treasury/branches?all_companies=true'),
        apiGet<Warehouse[]>('/treasury/warehouses?all_companies=true').catch(() => [] as Warehouse[]),
      ]);
      setCompanies(comps);
      setBranches(brs);
      setWarehouses(Array.isArray(whs) ? whs : []);
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : 'No se pudieron cargar las sucursales y tiendas',
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return branches.filter((b) => {
      if (companyFilter && b.empresa_id !== companyFilter) return false;
      if (typeFilter && b.tipo !== typeFilter) return false;
      if (!q) return true;
      return (
        b.codigo.toLowerCase().includes(q) ||
        b.nombre.toLowerCase().includes(q) ||
        b.ubicacion.toLowerCase().includes(q) ||
        b.empresa_nombre.toLowerCase().includes(q) ||
        b.responsable.toLowerCase().includes(q)
      );
    });
  }, [branches, companyFilter, typeFilter, query]);

  const activeCount = branches.filter((b) => b.activa).length;
  const assignedUsers = branches.reduce((acc, b) => acc + (b.usuarios_count || 0), 0);

  function openCreate() {
    const defaultCompany = companyFilter || companies[0]?.id || '';
    const companyCount = branches.filter((b) => b.empresa_id === defaultCompany).length;
    setEditing(null);
    setForm({
      ...EMPTY_FORM,
      empresa_id: defaultCompany,
      codigo: `SUC-${String(companyCount + 1).padStart(2, '0')}`,
    });
    setFormError(null);
    setModalOpen(true);
  }

  function openEdit(b: Branch) {
    setEditing(b);
    setForm({
      empresa_id: b.empresa_id,
      almacen_id: b.almacen_id ?? '',
      codigo: b.codigo,
      nombre: b.nombre,
      tipo: b.tipo,
      ubicacion: b.ubicacion,
      telefono: b.telefono,
      responsable: b.responsable,
      activa: b.activa,
    });
    setFormError(null);
    setModalOpen(true);
  }

  const companyWarehouses = useMemo(
    () => warehouses.filter((w) => w.activo && (!form.empresa_id || w.empresa_id === form.empresa_id)),
    [warehouses, form.empresa_id],
  );

  async function saveBranch() {
    if (!form.nombre.trim() || !form.ubicacion.trim() || (!editing && !form.codigo.trim())) {
      setFormError('Código, nombre y ubicación son obligatorios.');
      return;
    }
    if (!editing && !form.empresa_id) {
      setFormError('Seleccione la empresa a la que pertenece la sucursal o tienda.');
      return;
    }
    setSaving(true);
    setFormError(null);
    try {
      if (editing) {
        await apiPatch<Branch>(`/treasury/branches/${editing.id}`, {
          nombre: form.nombre.trim(),
          tipo: form.tipo,
          ubicacion: form.ubicacion.trim(),
          telefono: form.telefono.trim(),
          responsable: form.responsable.trim(),
          almacen_id: form.almacen_id || null,
          activa: form.activa,
        });
        toast.success(`Sucursal/Tienda «${form.nombre.trim()}» actualizada.`);
      } else {
        await apiPost<Branch>(
          `/treasury/branches?empresa_id=${encodeURIComponent(form.empresa_id)}`,
          {
            codigo: form.codigo.trim(),
            nombre: form.nombre.trim(),
            tipo: form.tipo,
            ubicacion: form.ubicacion.trim(),
            telefono: form.telefono.trim(),
            responsable: form.responsable.trim(),
            almacen_id: form.almacen_id || null,
            activa: form.activa,
          },
        );
        toast.success(`Sucursal/Tienda «${form.nombre.trim()}» creada correctamente.`);
      }
      setModalOpen(false);
      await load();
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : 'No se pudo guardar la sucursal';
      setFormError(msg);
      toast.error(msg, 'Error al guardar');
    } finally {
      setSaving(false);
    }
  }

  async function toggleActive(b: Branch) {
    setTogglingId(b.id);
    try {
      await apiPatch<Branch>(`/treasury/branches/${b.id}`, { activa: !b.activa });
      toast.success(
        b.activa
          ? `«${b.nombre}» desactivada.`
          : `«${b.nombre}» activada nuevamente.`,
      );
      await load();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : 'No se pudo cambiar el estado');
    } finally {
      setTogglingId(null);
    }
  }

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <span className="kicker">Configuración · Estructura comercial</span>
          <h1>Sucursales y tiendas</h1>
          <p className="subtitle">
            Registra las sucursales, tiendas y puntos de venta de cada empresa para asignar perfiles
            a los usuarios y controlar sus permisos desde Roles y permisos.
          </p>
        </div>
        <div className="actions-row">
          <Link to="/rbac/roles" className="ghost btn-inline">
            <Icon name="shield-check" size={15} /> Configurar permisos
          </Link>
          <Link to="/users" className="ghost btn-inline">
            <Icon name="users" size={15} /> Asignar a usuarios
          </Link>
          <button type="button" className="primary btn-inline" onClick={openCreate}>
            <Icon name="plus" size={15} /> Nueva sucursal / tienda
          </button>
        </div>
      </div>

      {error && <div className="error">{error}</div>}

      <div className="kpi-grid">
        <div className="kpi tone-total" style={{ '--kpi-accent': '#0d9488' } as CSSProperties}>
          <div className="kpi-top">
            <span className="icon-circle">
              <Icon name="building-2" size={18} />
            </span>
            <span className="pill ok subtle">Por empresa</span>
          </div>
          <div className="figure">{branches.length}</div>
          <div className="label">Sucursales y tiendas</div>
          <div className="amount">{companies.length} empresa(s) configuradas</div>
        </div>

        <div className="kpi tone-ok" style={{ '--kpi-accent': '#15803d' } as CSSProperties}>
          <div className="kpi-top">
            <span className="icon-circle">
              <Icon name="circle-check" size={18} />
            </span>
            <span className="pill ok subtle">Operativas</span>
          </div>
          <div className="figure">{activeCount}</div>
          <div className="label">Activas</div>
          <div className="amount">Disponibles al crear usuarios</div>
        </div>

        <div className="kpi tone-neutral" style={{ '--kpi-accent': '#1e40af' } as CSSProperties}>
          <div className="kpi-top">
            <span className="icon-circle">
              <Icon name="users" size={18} />
            </span>
            <span className="pill progress subtle">Perfiles</span>
          </div>
          <div className="figure">{assignedUsers}</div>
          <div className="label">Usuarios asignados</div>
          <div className="amount">Con perfil de sucursal o tienda</div>
        </div>
      </div>

      <div className="card table-card">
        <div className="table-head">
          <div>
            <h3>Directorio de sucursales y tiendas</h3>
            <p className="card-sub">
              Cada sede pertenece a una empresa de la organización y puede asignarse al perfil del
              usuario.
            </p>
          </div>
          <div className="table-tools">
            <label className="search-input" htmlFor="branch-search">
              <Icon name="search" size={15} />
              <input
                id="branch-search"
                placeholder="Buscar código, sede o ubicación…"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
              />
            </label>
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
            <select
              aria-label="Filtrar por tipo"
              value={typeFilter}
              onChange={(e) => setTypeFilter(e.target.value)}
            >
              <option value="">Todos los tipos</option>
              <option value="sucursal">Sucursal</option>
              <option value="tienda">Tienda</option>
              <option value="punto_venta">Punto de venta</option>
            </select>
          </div>
        </div>

        <div className="table-scroll">
          {loading ? (
            <div className="empty">Cargando sucursales y tiendas…</div>
          ) : (
            <table className="data">
              <thead>
                <tr>
                  <th>Código</th>
                  <th>Sucursal / Tienda</th>
                  <th>Empresa</th>
                  <th>Almacén POS</th>
                  <th>Ubicación</th>
                  <th>Responsable</th>
                  <th className="num">Usuarios</th>
                  <th>Estado</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {filtered.map((b) => (
                  <tr key={b.id}>
                    <td className="mono">{b.codigo}</td>
                    <td>
                      <div className="cell-main">{b.nombre}</div>
                      <span className="pill progress subtle">
                        {BRANCH_TYPE_LABEL[b.tipo] ?? b.tipo}
                      </span>
                    </td>
                    <td>{b.empresa_nombre || '—'}</td>
                    <td>
                      {b.almacen_nombre ? (
                        <div>
                          <div className="cell-main">{b.almacen_nombre}</div>
                          {b.almacen_ubicacion && (
                            <div className="cell-sub">{b.almacen_ubicacion}</div>
                          )}
                        </div>
                      ) : (
                        <span className="muted small">Sin almacén fijo</span>
                      )}
                    </td>
                    <td>
                      <div>{b.ubicacion || '—'}</div>
                      {b.telefono && <div className="cell-sub">{b.telefono}</div>}
                    </td>
                    <td>{b.responsable || '—'}</td>
                    <td className="num mono">{b.usuarios_count}</td>
                    <td>
                      <span className={`pill ${b.activa ? 'ok' : 'neutral'} subtle`}>
                        {b.activa ? 'Activa' : 'Inactiva'}
                      </span>
                    </td>
                    <td className="actions">
                      <button
                        type="button"
                        className="ghost btn-inline"
                        onClick={() => openEdit(b)}
                      >
                        Editar
                      </button>
                      <button
                        type="button"
                        className="ghost btn-inline"
                        disabled={togglingId === b.id}
                        onClick={() => void toggleActive(b)}
                      >
                        {b.activa ? 'Desactivar' : 'Activar'}
                      </button>
                    </td>
                  </tr>
                ))}
                {filtered.length === 0 && (
                  <tr>
                    <td colSpan={9} className="empty">
                      {branches.length === 0
                        ? 'No hay sucursales ni tiendas registradas. Pulsa «Nueva sucursal / tienda» para crear la primera.'
                        : 'Ninguna sucursal o tienda coincide con los filtros.'}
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
          kicker="Estructura comercial"
          title={editing ? `Editar ${editing.codigo} · ${editing.nombre}` : 'Nueva sucursal o tienda'}
          onClose={() => !saving && setModalOpen(false)}
          wide
          footer={
            <>
              <button
                type="button"
                className="ghost"
                disabled={saving}
                onClick={() => setModalOpen(false)}
              >
                Cancelar
              </button>
              <button
                type="button"
                className="primary"
                disabled={saving}
                onClick={() => void saveBranch()}
              >
                {saving
                  ? 'Guardando…'
                  : editing
                    ? 'Guardar cambios'
                    : 'Crear sucursal / tienda'}
              </button>
            </>
          }
        >
          {formError && <div className="error">{formError}</div>}

          <div className="form-grid">
            {!editing && (
              <label className="span-2">
                Empresa *
                <select
                  value={form.empresa_id}
                  onChange={(e) =>
                    setForm((f) => ({ ...f, empresa_id: e.target.value, almacen_id: '' }))
                  }
                >
                  <option value="">— Seleccione empresa —</option>
                  {companies.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.nombre} {c.rif ? `(${c.rif})` : ''}
                    </option>
                  ))}
                </select>
              </label>
            )}

            <label className="span-2">
              Almacén asignado (inventario para ventas POS)
              <select
                value={form.almacen_id}
                onChange={(e) => setForm((f) => ({ ...f, almacen_id: e.target.value }))}
              >
                <option value="">— Sin almacén fijo (todos los almacenes de la empresa) —</option>
                {companyWarehouses.map((w) => (
                  <option key={w.id} value={w.id}>
                    {w.codigo} · {w.nombre} {w.ubicacion ? `— ${w.ubicacion}` : ''}
                  </option>
                ))}
              </select>
            </label>

            <label>
              Código *
              <input
                value={form.codigo}
                disabled={Boolean(editing)}
                onChange={(e) => setForm((f) => ({ ...f, codigo: e.target.value.toUpperCase() }))}
                placeholder="SUC-01"
              />
            </label>

            <label>
              Tipo *
              <select
                value={form.tipo}
                onChange={(e) => setForm((f) => ({ ...f, tipo: e.target.value as BranchType }))}
              >
                <option value="sucursal">Sucursal</option>
                <option value="tienda">Tienda</option>
                <option value="punto_venta">Punto de venta</option>
              </select>
            </label>

            <label className="span-2">
              Nombre de la sucursal o tienda *
              <input
                value={form.nombre}
                onChange={(e) => setForm((f) => ({ ...f, nombre: e.target.value }))}
                placeholder="Ej. Tienda Chacao / Sucursal Valencia Norte"
              />
            </label>

            <label className="span-2">
              Ubicación física *
              <input
                value={form.ubicacion}
                onChange={(e) => setForm((f) => ({ ...f, ubicacion: e.target.value }))}
                placeholder="Ej. C.C. Sambil, Nivel Feria, Local L-14, Caracas"
              />
            </label>

            <label>
              Responsable / Gerente
              <input
                value={form.responsable}
                onChange={(e) => setForm((f) => ({ ...f, responsable: e.target.value }))}
                placeholder="Ej. María Gómez"
              />
            </label>

            <label>
              Teléfono
              <input
                value={form.telefono}
                onChange={(e) => setForm((f) => ({ ...f, telefono: e.target.value }))}
                placeholder="Ej. +58 212 555-0190"
              />
            </label>

            <label className="check span-2">
              <input
                type="checkbox"
                checked={form.activa}
                onChange={(e) => setForm((f) => ({ ...f, activa: e.target.checked }))}
              />
              Sucursal / tienda activa (disponible para asignar a usuarios)
            </label>
          </div>
        </Modal>
      )}
    </div>
  );
}
