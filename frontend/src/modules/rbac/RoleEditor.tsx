/**
 * Editor de roles y permisología por módulo.
 * - Lista los roles del tenant con conteo de usuarios asignados
 * - Permite crear roles con descripción, editar permisos por módulo agrupados por sección
 *   y eliminar roles personalizados sin usuarios asignados
 * - Respeta la regla anti-escalada: un usuario no super_admin solo puede otorgar permisos que posee
 */
import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { apiDelete, apiGet, apiPost, apiPut, ApiError } from '../../core/api';
import { can, useAuth } from '../../core/auth';
import { toast } from '../../core/toast';
import { Icon } from '../../components/Icon';

type CatalogEntry = {
  module: string;
  label: string;
  actions: string[];
  section?: string;
  description?: string;
};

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
  user_count: number;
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
  autorizar_entrega: 'Autorizar nota de entrega',
  exportar: 'Exportar',
  crear_definicion: 'Crear definición',
  iniciar: 'Iniciar',
  cancelar: 'Cancelar',
  vender: 'Vender / Cobrar en caja',
};

const actionLabel = (a: string) => ACTION_LABELS[a] ?? a;

export function RoleEditor() {
  const me = useAuth((s) => s.me);
  const canCreate = can(me, 'rbac', 'crear');
  const canEdit = can(me, 'rbac', 'editar');
  const canDelete = can(me, 'rbac', 'eliminar');

  const [catalog, setCatalog] = useState<CatalogEntry[]>([]);
  const [roles, setRoles] = useState<Role[]>([]);
  const [selected, setSelected] = useState<Role | null>(null);
  const [newRoleName, setNewRoleName] = useState('');
  const [newRoleDesc, setNewRoleDesc] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [deleting, setDeleting] = useState(false);

  const reload = useCallback(async () => {
    setError(null);
    try {
      const [c, r] = await Promise.all([
        apiGet<CatalogEntry[]>('/rbac/catalog'),
        apiGet<Role[]>('/rbac/roles'),
      ]);
      setCatalog(c);
      setRoles(r);
      setSelected((prev) => (prev ? r.find((x) => x.id === prev.id) ?? null : r[0] ?? null));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err));
    }
  }, []);

  useEffect(() => {
    void reload();
  }, [reload]);

  const sections = useMemo(() => {
    const groups = new Map<string, CatalogEntry[]>();
    for (const item of catalog) {
      const sec = item.section || 'Operación';
      if (!groups.has(sec)) groups.set(sec, []);
      groups.get(sec)!.push(item);
    }
    return Array.from(groups.entries());
  }, [catalog]);

  const selectedCount = useMemo(() => {
    if (!selected) return 0;
    return Object.values(selected.permissions.modulos ?? {}).reduce(
      (sum, acts) => sum + Object.values(acts).filter(Boolean).length,
      0,
    );
  }, [selected]);

  async function createRole() {
    if (!newRoleName.trim()) return;
    setError(null);
    try {
      const role = await apiPost<Role>('/rbac/roles', {
        name: newRoleName.trim(),
        description: newRoleDesc.trim() || null,
      });
      setNewRoleName('');
      setNewRoleDesc('');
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
    if (!selected || selected.is_system || !canEdit) return;
    if (!can(me, module, action)) return;
    const modulos = { ...selected.permissions.modulos };
    const forModule = { ...(modulos[module] ?? {}) };
    forModule[action] = !forModule[action];
    if (!forModule[action]) delete forModule[action];
    if (Object.keys(forModule).length === 0) delete modulos[module];
    else modulos[module] = forModule;
    setSelected({ ...selected, permissions: { ...selected.permissions, modulos } });
  }

  function setModuleAll(entry: CatalogEntry, enable: boolean) {
    if (!selected || selected.is_system || !canEdit) return;
    const modulos = { ...selected.permissions.modulos };
    if (!enable) {
      delete modulos[entry.module];
    } else {
      const granted: Record<string, boolean> = {};
      for (const a of entry.actions) {
        if (can(me, entry.module, a)) granted[a] = true;
      }
      if (Object.keys(granted).length > 0) modulos[entry.module] = granted;
    }
    setSelected({ ...selected, permissions: { ...selected.permissions, modulos } });
  }

  async function createBranchProfileTemplate() {
    if (!canCreate) return;
    setError(null);
    const defaultModulos: Record<string, Record<string, boolean>> = {
      entidades: { leer: true, crear: true },
      documentos: { leer: true, crear: true, descargar: true },
      tareas: { leer: true, editar: true },
      pos: { leer: true, vender: true },
      pagos: { leer: true, crear: true },
      sucursales: { leer: true },
    };
    // Respeta la regla anti-escalada filtrando solo los permisos que posee el actor actual.
    const filteredModulos: Record<string, Record<string, boolean>> = {};
    for (const [mod, acts] of Object.entries(defaultModulos)) {
      const allowed: Record<string, boolean> = {};
      for (const [act, enabled] of Object.entries(acts)) {
        if (enabled && can(me, mod, act)) allowed[act] = true;
      }
      if (Object.keys(allowed).length > 0) filteredModulos[mod] = allowed;
    }
    const existing = roles.find((r) => r.name.toLowerCase() === 'perfil sucursal / tienda');
    try {
      if (existing) {
        // Completa el rol existente con los permisos base que le falten (p. ej. POS / Caja).
        const current = existing.permissions ?? emptyPerms();
        const mergedModulos: Record<string, Record<string, boolean>> = {
          ...(current.modulos ?? {}),
        };
        let added = 0;
        for (const [mod, acts] of Object.entries(filteredModulos)) {
          const prev = { ...(mergedModulos[mod] ?? {}) };
          for (const act of Object.keys(acts)) {
            if (!prev[act]) {
              prev[act] = true;
              added += 1;
            }
          }
          mergedModulos[mod] = prev;
        }
        if (added > 0 && canEdit) {
          const updated = await apiPut<Role>(`/rbac/roles/${existing.id}/permissions`, {
            ...emptyPerms(),
            ...current,
            modulos: mergedModulos,
          });
          await reload();
          setSelected(updated);
          toast.success(
            `Rol «Perfil Sucursal / Tienda» actualizado: se agregaron ${added} permiso(s) base, incluido POS / Caja.`,
          );
        } else if (added > 0) {
          setSelected(existing);
          toast.error('No tienes permiso para editar roles y agregar los permisos de POS / Caja.');
        } else {
          setSelected(existing);
          toast.success('El rol «Perfil Sucursal / Tienda» ya tiene los permisos base.');
        }
        return;
      }
      const created = await apiPost<Role>('/rbac/roles', {
        name: 'Perfil Sucursal / Tienda',
        description:
          'Perfil operativo para personal asignado a una sucursal o tienda (incluye POS / Caja). Ajusta los permisos según cada sede.',
      });
      const updated = await apiPut<Role>(`/rbac/roles/${created.id}/permissions`, {
        ...emptyPerms(),
        modulos: filteredModulos,
      });
      await reload();
      setSelected(updated);
      toast.success(
        'Rol «Perfil Sucursal / Tienda» creado con permisos base (incluye POS / Caja). Ajusta las casillas a tu medida.',
      );
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : String(err);
      setError(msg);
      toast.error(msg, 'Error al crear perfil de sucursal');
    }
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

  async function removeRole() {
    if (!selected || selected.is_system) return;
    setDeleting(true);
    setError(null);
    try {
      const name = selected.name;
      await apiDelete(`/rbac/roles/${selected.id}`);
      setSelected(null);
      await reload();
      toast.success(`Rol «${name}» eliminado correctamente.`);
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : String(err);
      setError(msg);
      toast.error(msg, 'No se pudo eliminar el rol');
    } finally {
      setDeleting(false);
    }
  }

  return (
    <section className="page">
      <header className="page-head">
        <div>
          <span className="kicker">Configuración · Control de acceso</span>
          <h1>Roles y permisología</h1>
          <p className="subtitle">
            Los roles nacen vacíos. Defina qué módulos y acciones puede ejecutar cada rol y luego
            asígnelos a los usuarios desde el módulo de Usuarios.
          </p>
        </div>
        <div className="actions-row">
          {canCreate && (
            <button
              type="button"
              className="ghost btn-inline"
              onClick={() => void createBranchProfileTemplate()}
            >
              <Icon name="sparkles" size={15} /> Plantilla Perfil Sucursal / Tienda
            </button>
          )}
          <Link to="/branches" className="ghost btn-inline">
            <Icon name="building-2" size={15} /> Sucursales / Tiendas
          </Link>
          <Link to="/users" className="ghost btn-inline">
            <Icon name="users" size={16} /> Gestionar usuarios
          </Link>
        </div>
      </header>

      <div className="split">
        <aside className="card" style={{ padding: '1.1rem' }}>
          <h3 style={{ fontSize: 'var(--fs-block)', margin: '0 0 0.75rem' }}>Roles del tenant</h3>
          <ul className="role-list">
            {roles.map((r) => (
              <li key={r.id}>
                <button
                  type="button"
                  className={selected?.id === r.id ? 'selected' : ''}
                  onClick={() => setSelected(r)}
                >
                  <Icon name="shield-check" size={16} />
                  <span>{r.name}</span>
                  {r.is_system ? (
                    <span className="sys-tag">sistema</span>
                  ) : (
                    <span className="sys-tag">{r.user_count} usr</span>
                  )}
                </button>
              </li>
            ))}
          </ul>

          {canCreate && (
            <div className="form-stack" style={{ marginTop: '1rem', gap: '0.5rem' }}>
              <input
                placeholder="Nombre del nuevo rol"
                aria-label="Nombre del nuevo rol"
                value={newRoleName}
                onChange={(e) => setNewRoleName(e.target.value)}
              />
              <input
                placeholder="Descripción (opcional)"
                aria-label="Descripción del nuevo rol"
                value={newRoleDesc}
                onChange={(e) => setNewRoleDesc(e.target.value)}
              />
              <button
                type="button"
                className="primary btn-inline"
                onClick={() => void createRole()}
                disabled={!newRoleName.trim()}
              >
                <Icon name="plus" size={15} /> Crear rol
              </button>
            </div>
          )}
        </aside>

        <div className="card">
          {!selected ? (
            <p className="empty">Selecciona un rol para editar su permisología.</p>
          ) : (
            <>
              <header
                style={{
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'center',
                  flexWrap: 'wrap',
                  gap: '0.75rem',
                }}
              >
                <div>
                  <h3 style={{ fontSize: 'var(--fs-block)', margin: 0 }}>
                    {selected.name}{' '}
                    {!selected.is_system && (
                      <span className="pill ok subtle" style={{ marginLeft: 8 }}>
                        {selectedCount} permiso(s)
                      </span>
                    )}
                  </h3>
                  {selected.description && (
                    <p className="muted" style={{ fontSize: 'var(--fs-secondary)', marginTop: 4 }}>
                      {selected.description}
                    </p>
                  )}
                </div>
                {!selected.is_system && (
                  <div className="actions-row">
                    {canDelete && (
                      <button
                        type="button"
                        className="ghost"
                        onClick={() => void removeRole()}
                        disabled={deleting || selected.user_count > 0}
                        title={
                          selected.user_count > 0
                            ? 'Reasigne los usuarios de este rol antes de eliminarlo'
                            : 'Eliminar rol'
                        }
                      >
                        <Icon name="trash-2" size={14} /> Eliminar
                      </button>
                    )}
                    {canEdit && (
                      <button
                        type="button"
                        className="primary btn-inline"
                        onClick={() => void save()}
                        disabled={saving}
                      >
                        <Icon name={saving ? 'loader' : 'save'} size={15} />{' '}
                        {saving ? 'Guardando…' : 'Guardar permisos'}
                      </button>
                    )}
                  </div>
                )}
              </header>

              {selected.is_system && (
                <p className="muted" style={{ marginTop: '0.75rem' }}>
                  Rol de sistema: acceso total al tenant, no editable ni eliminable.
                </p>
              )}

              <div className="perm-sections">
                {sections.map(([sectionName, entries]) => (
                  <div key={sectionName} className="perm-section">
                    <h4 className="perm-section-title">{sectionName}</h4>
                    <div className="perm-grid">
                      {entries.map((m) => {
                        const modPerms = selected.permissions.modulos[m.module] ?? {};
                        const activeInMod = m.actions.filter((a) => Boolean(modPerms[a])).length;
                        return (
                          <div key={m.module} style={{ display: 'contents' }}>
                            <div className="module-label">
                              <div>{m.label}</div>
                              {m.description && <div className="cell-sub">{m.description}</div>}
                              {!selected.is_system && canEdit && (
                                <button
                                  type="button"
                                  className="link-inline"
                                  style={{
                                    background: 'none',
                                    border: 'none',
                                    padding: 0,
                                    marginTop: 4,
                                    fontSize: 11.5,
                                    cursor: 'pointer',
                                  }}
                                  onClick={() => setModuleAll(m, activeInMod < m.actions.length)}
                                >
                                  {activeInMod < m.actions.length ? 'Marcar todo' : 'Limpiar'}
                                </button>
                              )}
                            </div>
                            <div className="actions">
                              {m.actions.map((a) => {
                                const checked = Boolean(modPerms[a]);
                                const blockedByEscalation = !can(me, m.module, a);
                                return (
                                  <label
                                    key={a}
                                    className="action"
                                    title={
                                      blockedByEscalation
                                        ? 'No puedes otorgar un permiso que tu cuenta no posee'
                                        : undefined
                                    }
                                  >
                                    <input
                                      type="checkbox"
                                      disabled={
                                        selected.is_system || !canEdit || blockedByEscalation
                                      }
                                      checked={checked}
                                      onChange={() => togglePermission(m.module, a)}
                                    />
                                    {actionLabel(a)}
                                  </label>
                                );
                              })}
                            </div>
                          </div>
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
