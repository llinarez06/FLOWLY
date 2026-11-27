/**
 * Editor de roles configurables.
 * - Lista los roles del tenant
 * - Permite crear un rol vacío
 * - Muestra el catálogo de módulos con checkboxes para marcar permisos
 * - Guarda los cambios como matriz JSONB en el backend
 *
 * (Rediseño visual según diseno-producto-bitconsulting; la lógica no cambió.)
 */
import { useCallback, useEffect, useState } from 'react';
import { apiGet, apiPost, apiPut, ApiError } from '../../core/api';
import { toast } from '../../core/toast';
import { Icon } from '../../components/Icon';

type CatalogEntry = { module: string; label: string; actions: string[] };

type PermissionSet = {
  modulos: Record<string, Record<string, boolean>>;
  restricciones: Record<string, string[]>;
  scoped: Record<string, string[]>;
};

type Role = {
  id: string;
  name: string;
  description: string | null;
  permissions: PermissionSet;
  is_system: boolean;
  created_at: string;
};

const emptyPerms = (): PermissionSet => ({ modulos: {}, restricciones: {}, scoped: {} });

const ACTION_LABELS: Record<string, string> = {
  crear: 'Crear',
  leer: 'Leer',
  editar: 'Editar',
  eliminar: 'Eliminar',
  resetear_password: 'Resetear contraseña',
  asignar: 'Asignar',
  publicar: 'Publicar',
  descargar: 'Descargar',
  versionar: 'Versionar',
  configurar_obligatorios: 'Configurar obligatorios',
  reasignar: 'Reasignar',
  configurar_reglas: 'Configurar reglas',
  aprobar_movimiento: 'Aprobar movimiento',
  aprobar: 'Aprobar',
  conciliar: 'Conciliar',
  exportar: 'Exportar',
  crear_definicion: 'Crear definición',
};

const actionLabel = (a: string) => ACTION_LABELS[a] ?? a;

export function RoleEditor() {
  const [catalog, setCatalog] = useState<CatalogEntry[]>([]);
  const [roles, setRoles] = useState<Role[]>([]);
  const [selected, setSelected] = useState<Role | null>(null);
  const [newRoleName, setNewRoleName] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const reload = useCallback(async () => {
    setError(null);
    try {
      const [c, r] = await Promise.all([
        apiGet<CatalogEntry[]>('/rbac/catalog'),
        apiGet<Role[]>('/rbac/roles'),
      ]);
      setCatalog(c);
      setRoles(r);
      setSelected((prev) => (prev ? r.find((x) => x.id === prev.id) ?? null : null));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err));
    }
  }, []);

  useEffect(() => {
    void reload();
  }, [reload]);

  async function createRole() {
    if (!newRoleName.trim()) return;
    setError(null);
    try {
      const role = await apiPost<Role>('/rbac/roles', { name: newRoleName.trim() });
      setNewRoleName('');
      await reload();
      setSelected(role);
      toast.success(`Rol «${role.name}» creado correctamente.`);
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : String(err);
      setError(msg);
      toast.error(msg, 'Error al crear rol');
    }
  }

  function togglePermission(module: string, action: string) {
    if (!selected || selected.is_system) return;
    const modulos = { ...selected.permissions.modulos };
    const forModule = { ...(modulos[module] ?? {}) };
    forModule[action] = !forModule[action];
    if (!forModule[action]) delete forModule[action];
    if (Object.keys(forModule).length === 0) delete modulos[module];
    else modulos[module] = forModule;
    setSelected({ ...selected, permissions: { ...selected.permissions, modulos } });
  }

  async function save() {
    if (!selected) return;
    setSaving(true);
    setError(null);
    try {
      await apiPut<Role>(`/rbac/roles/${selected.id}/permissions`, {
        ...emptyPerms(),
        ...selected.permissions,
      });
      await reload();
      toast.success(`Permisos del rol «${selected.name}» guardados correctamente.`);
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : String(err);
      setError(msg);
      toast.error(msg, 'Error al guardar permisos');
    } finally {
      setSaving(false);
    }
  }

  return (
    <section>
      <header className="page-head">
        <div>
          <h2>Roles y permisología</h2>
          <p className="sub">
            Los roles nacen vacíos. Marca las acciones por módulo que este rol podrá ejecutar.
          </p>
        </div>
      </header>

      <div className="split">
        <aside className="card" style={{ padding: '1.1rem' }}>
          <h3 style={{ fontSize: 'var(--fs-block)', margin: '0 0 0.75rem' }}>Roles del tenant</h3>
          <ul className="role-list">
            {roles.map((r) => (
              <li key={r.id}>
                <button
                  className={selected?.id === r.id ? 'selected' : ''}
                  onClick={() => setSelected(r)}
                >
                  <Icon name="shield-check" size={16} />
                  {r.name}
                  {r.is_system && <span className="sys-tag">sistema</span>}
                </button>
              </li>
            ))}
          </ul>

          <div style={{ marginTop: '1rem', display: 'flex', gap: '0.5rem' }}>
            <input
              placeholder="Nuevo rol"
              value={newRoleName}
              onChange={(e) => setNewRoleName(e.target.value)}
            />
            <button onClick={() => void createRole()} title="Crear rol">
              <Icon name="plus" size={16} />
            </button>
          </div>
        </aside>

        <div className="card">
          {!selected ? (
            <p className="empty">Selecciona un rol para editar su permisología.</p>
          ) : (
            <>
              <header style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <div>
                  <h3 style={{ fontSize: 'var(--fs-block)', margin: 0 }}>{selected.name}</h3>
                  {selected.description && (
                    <p className="muted" style={{ fontSize: 'var(--fs-secondary)', marginTop: 4 }}>
                      {selected.description}
                    </p>
                  )}
                </div>
                {!selected.is_system && (
                  <button className="primary" onClick={() => void save()} disabled={saving}>
                    {saving ? 'Guardando…' : 'Guardar'}
                  </button>
                )}
              </header>

              {selected.is_system && (
                <p className="muted" style={{ marginTop: '0.75rem' }}>
                  Rol de sistema: acceso total, no editable.
                </p>
              )}

              <div className="perm-grid">
                {catalog.map((m) => (
                  <div key={m.module} style={{ display: 'contents' }}>
                    <div className="module-label">{m.label}</div>
                    <div className="actions">
                      {m.actions.map((a) => {
                        const checked = Boolean(selected.permissions.modulos[m.module]?.[a]);
                        return (
                          <label key={a} className="action">
                            <input
                              type="checkbox"
                              disabled={selected.is_system}
                              checked={checked}
                              onChange={() => togglePermission(m.module, a)}
                            />
                            {actionLabel(a)}
                          </label>
                        );
                      })}
                    </div>
                  </div>
                ))}
              </div>
            </>
          )}
          {error && <div className="error">{error}</div>}
        </div>
      </div>
    </section>
  );
}
