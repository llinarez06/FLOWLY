import { useCallback, useEffect, useMemo, useState, type CSSProperties } from 'react';
import { Link } from 'react-router-dom';
import { ApiError, apiDelete, apiGet, apiPatch, apiPost } from '../../core/api';
import { can, useAuth } from '../../core/auth';
import { formatDateTime } from '../../core/taxonomy';
import { BRANCH_TYPE_LABEL, type Branch } from '../../core/treasury';
import { toast } from '../../core/toast';
import { Icon } from '../../components/Icon';
import { Modal } from '../../components/Modal';

type PermissionSet = {
  modulos: Record<string, Record<string, boolean>>;
  restricciones: Record<string, string[]>;
  scoped: Record<string, string[]>;
};

type RoleItem = {
  id: string;
  name: string;
  description: string | null;
  permissions: PermissionSet;
  is_system: boolean;
  user_count: number;
};

type CatalogEntry = {
  module: string;
  label: string;
  actions: string[];
  section?: string;
  description?: string;
};

type UserItem = {
  id: string;
  email: string;
  full_name: string;
  active: boolean;
  must_change_password: boolean;
  role_ids: string[];
  sucursal_id?: string | null;
  sucursal_codigo?: string | null;
  sucursal_nombre?: string | null;
  sucursal_tipo?: string | null;
  sucursal_empresa_id?: string | null;
  sucursal_empresa_nombre?: string | null;
  is_super_admin: boolean;
  is_locked: boolean;
  failed_login_attempts: number;
  locked_until: string | null;
  last_login_at: string | null;
  password_changed_at: string | null;
  created_at: string;
};

type PasswordRule = { label: string; ok: boolean };

function evaluatePassword(password: string): PasswordRule[] {
  const bytes = new TextEncoder().encode(password).length;
  return [
    { label: 'Mínimo 10 caracteres', ok: password.length >= 10 },
    { label: 'Una mayúscula (A-Z)', ok: /[A-Z]/.test(password) },
    { label: 'Una minúscula (a-z)', ok: /[a-z]/.test(password) },
    { label: 'Un número (0-9)', ok: /[0-9]/.test(password) },
    { label: 'Un carácter especial (!@#$…)', ok: /[^A-Za-z0-9]/.test(password) },
    { label: 'Máximo 72 bytes', ok: bytes > 0 && bytes <= 72 },
  ];
}

function generateSecurePassword(length = 16): string {
  const lower = 'abcdefghijkmnpqrstuvwxyz';
  const upper = 'ABCDEFGHJKLMNPQRSTUVWXYZ';
  const digits = '23456789';
  const symbols = '!@#$%*-_=+?';
  const all = lower + upper + digits + symbols;
  const pick = (pool: string) => {
    const arr = new Uint32Array(1);
    if (typeof crypto !== 'undefined' && crypto.getRandomValues) {
      crypto.getRandomValues(arr);
      return pool[arr[0]! % pool.length]!;
    }
    return pool[Math.floor(Math.random() * pool.length)]!;
  };
  const chars = [pick(lower), pick(upper), pick(digits), pick(symbols)];
  while (chars.length < length) chars.push(pick(all));
  for (let i = chars.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    const tmp = chars[i]!;
    chars[i] = chars[j]!;
    chars[j] = tmp;
  }
  return chars.join('');
}

export function UsersPage() {
  const me = useAuth((s) => s.me);
  const canCreate = can(me, 'usuarios', 'crear');
  const canEdit = can(me, 'usuarios', 'editar');
  const canDelete = can(me, 'usuarios', 'eliminar');
  const canReset = can(me, 'usuarios', 'resetear_password');

  const [users, setUsers] = useState<UserItem[]>([]);
  const [roles, setRoles] = useState<RoleItem[]>([]);
  const [branches, setBranches] = useState<Branch[]>([]);
  const [catalog, setCatalog] = useState<CatalogEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [query, setQuery] = useState('');
  const [statusFilter, setStatusFilter] = useState<'todos' | 'activos' | 'inactivos' | 'bloqueados'>(
    'todos',
  );
  const [roleFilter, setRoleFilter] = useState<string>('todos');
  const [branchFilter, setBranchFilter] = useState<string>('todos');

  // Modal: Crear / Editar usuario
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<UserItem | null>(null);
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPwd, setShowPwd] = useState(false);
  const [selectedRoleIds, setSelectedRoleIds] = useState<string[]>([]);
  const [selectedBranchId, setSelectedBranchId] = useState<string>('');
  const [active, setActive] = useState(true);
  const [formError, setFormError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  // Modal: Resetear contraseña
  const [resetTarget, setResetTarget] = useState<UserItem | null>(null);
  const [resetPwd, setResetPwd] = useState('');
  const [showResetPwd, setShowResetPwd] = useState(false);
  const [resetError, setResetError] = useState<string | null>(null);
  const [resetting, setResetting] = useState(false);

  const [busyId, setBusyId] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [u, r, c, b] = await Promise.all([
        apiGet<UserItem[]>('/users'),
        apiGet<RoleItem[]>('/rbac/roles').catch(() => [] as RoleItem[]),
        apiGet<CatalogEntry[]>('/rbac/catalog').catch(() => [] as CatalogEntry[]),
        apiGet<Branch[]>('/treasury/branches?all_companies=true').catch(() => [] as Branch[]),
      ]);
      setUsers(u);
      setRoles(r);
      setCatalog(c);
      setBranches(b);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'No se pudieron cargar los usuarios');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const roleById = useMemo(() => new Map(roles.map((r) => [r.id, r])), [roles]);
  const moduleLabelByKey = useMemo(
    () => new Map(catalog.map((c) => [c.module, c.label])),
    [catalog],
  );

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return users.filter((u) => {
      if (statusFilter === 'activos' && !u.active) return false;
      if (statusFilter === 'inactivos' && u.active) return false;
      if (statusFilter === 'bloqueados' && !u.is_locked) return false;
      if (roleFilter !== 'todos' && !u.role_ids.includes(roleFilter)) return false;
      if (branchFilter === '__none__' && u.sucursal_id) return false;
      if (branchFilter !== 'todos' && branchFilter !== '__none__' && u.sucursal_id !== branchFilter)
        return false;
      if (!q) return true;
      return (
        u.full_name.toLowerCase().includes(q) ||
        u.email.toLowerCase().includes(q) ||
        (u.sucursal_nombre ?? '').toLowerCase().includes(q) ||
        (u.sucursal_codigo ?? '').toLowerCase().includes(q) ||
        u.role_ids.some((rid) => roleById.get(rid)?.name.toLowerCase().includes(q))
      );
    });
  }, [users, query, statusFilter, roleFilter, branchFilter, roleById]);

  const stats = useMemo(() => {
    const activeCount = users.filter((u) => u.active).length;
    const lockedCount = users.filter((u) => u.is_locked).length;
    const pendingPwdCount = users.filter((u) => u.active && u.must_change_password).length;
    return { activeCount, lockedCount, pendingPwdCount };
  }, [users]);

  const previewPermissions = useMemo(() => {
    const hasSuper = selectedRoleIds.some((rid) => roleById.get(rid)?.is_system);
    if (hasSuper) return { isSuper: true, modules: [] as Array<{ label: string; count: number }> };
    const map = new Map<string, Set<string>>();
    for (const rid of selectedRoleIds) {
      const role = roleById.get(rid);
      if (!role) continue;
      for (const [mod, acts] of Object.entries(role.permissions.modulos ?? {})) {
        for (const [act, allowed] of Object.entries(acts)) {
          if (!allowed) continue;
          if (!map.has(mod)) map.set(mod, new Set());
          map.get(mod)!.add(act);
        }
      }
    }
    const modules = Array.from(map.entries()).map(([mod, acts]) => ({
      label: moduleLabelByKey.get(mod) ?? mod,
      count: acts.size,
    }));
    return { isSuper: false, modules };
  }, [selectedRoleIds, roleById, moduleLabelByKey]);

  const pwdRules = useMemo(() => evaluatePassword(password), [password]);
  const resetRules = useMemo(() => evaluatePassword(resetPwd), [resetPwd]);

  function openCreate() {
    setEditing(null);
    setFullName('');
    setEmail('');
    setPassword('');
    setShowPwd(false);
    setSelectedRoleIds([]);
    setSelectedBranchId('');
    setActive(true);
    setFormError(null);
    setModalOpen(true);
  }

  function openEdit(u: UserItem) {
    setEditing(u);
    setFullName(u.full_name);
    setEmail(u.email);
    setPassword('');
    setShowPwd(false);
    setSelectedRoleIds(u.role_ids);
    setSelectedBranchId(u.sucursal_id ?? '');
    setActive(u.active);
    setFormError(null);
    setModalOpen(true);
  }

  function toggleRole(roleId: string) {
    setSelectedRoleIds((prev) =>
      prev.includes(roleId) ? prev.filter((id) => id !== roleId) : [...prev, roleId],
    );
  }

  async function saveUser() {
    const cleanName = fullName.trim();
    const cleanEmail = email.trim().toLowerCase();
    if (cleanName.length < 2) {
      setFormError('Ingrese el nombre completo (mínimo 2 caracteres).');
      return;
    }
    if (!editing) {
      if (!cleanEmail || !cleanEmail.includes('@')) {
        setFormError('Ingrese un correo electrónico válido.');
        return;
      }
      const failed = evaluatePassword(password).filter((r) => !r.ok);
      if (failed.length > 0) {
        setFormError('La contraseña temporal no cumple todos los requisitos de seguridad.');
        return;
      }
    }
    setSaving(true);
    setFormError(null);
    try {
      if (editing) {
        const updated = await apiPatch<UserItem>(`/users/${editing.id}`, {
          full_name: cleanName,
          active,
          role_ids: selectedRoleIds,
          sucursal_id: selectedBranchId || null,
        });
        setUsers((prev) => prev.map((x) => (x.id === updated.id ? updated : x)));
        toast.success(`Usuario «${updated.full_name}» actualizado correctamente.`);
      } else {
        const created = await apiPost<UserItem>('/users', {
          email: cleanEmail,
          full_name: cleanName,
          password,
          role_ids: selectedRoleIds,
          sucursal_id: selectedBranchId || null,
        });
        setUsers((prev) => [...prev, created].sort((a, b) => a.full_name.localeCompare(b.full_name)));
        toast.success(
          `Usuario «${created.full_name}» creado. Deberá cambiar su contraseña al iniciar sesión.`,
        );
      }
      setModalOpen(false);
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : 'No se pudo guardar el usuario.';
      setFormError(msg);
      toast.error(msg, 'Error al guardar usuario');
    } finally {
      setSaving(false);
    }
  }

  function openReset(u: UserItem) {
    setResetTarget(u);
    setResetPwd('');
    setShowResetPwd(false);
    setResetError(null);
  }

  async function confirmResetPassword() {
    if (!resetTarget) return;
    const failed = evaluatePassword(resetPwd).filter((r) => !r.ok);
    if (failed.length > 0) {
      setResetError('La nueva contraseña no cumple todos los requisitos de seguridad.');
      return;
    }
    setResetting(true);
    setResetError(null);
    try {
      const updated = await apiPost<UserItem>(`/users/${resetTarget.id}/reset-password`, {
        new_password: resetPwd,
      });
      setUsers((prev) => prev.map((x) => (x.id === updated.id ? updated : x)));
      toast.success(
        `Contraseña de «${updated.full_name}» reseteada y sesiones anteriores cerradas.`,
      );
      setResetTarget(null);
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : 'No se pudo resetear la contraseña.';
      setResetError(msg);
      toast.error(msg, 'Error al resetear contraseña');
    } finally {
      setResetting(false);
    }
  }

  async function unlockAccount(u: UserItem) {
    setBusyId(u.id);
    try {
      const updated = await apiPost<UserItem>(`/users/${u.id}/unlock`);
      setUsers((prev) => prev.map((x) => (x.id === updated.id ? updated : x)));
      toast.success(`Cuenta «${updated.full_name}» desbloqueada correctamente.`);
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : 'No se pudo desbloquear la cuenta.');
    } finally {
      setBusyId(null);
    }
  }

  async function revokeUserSessions(u: UserItem) {
    setBusyId(u.id);
    try {
      const updated = await apiPost<UserItem>(`/users/${u.id}/revoke-sessions`);
      setUsers((prev) => prev.map((x) => (x.id === updated.id ? updated : x)));
      toast.success(`Se cerraron todas las sesiones activas de «${updated.full_name}».`);
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : 'No se pudieron revocar las sesiones.');
    } finally {
      setBusyId(null);
    }
  }

  async function toggleActive(u: UserItem) {
    setBusyId(u.id);
    try {
      if (u.active) {
        await apiDelete(`/users/${u.id}`);
        setUsers((prev) => prev.map((x) => (x.id === u.id ? { ...x, active: false } : x)));
        toast.success(`Usuario «${u.full_name}» desactivado y sesiones revocadas.`);
      } else {
        const updated = await apiPatch<UserItem>(`/users/${u.id}`, { active: true });
        setUsers((prev) => prev.map((x) => (x.id === updated.id ? updated : x)));
        toast.success(`Usuario «${updated.full_name}» reactivado correctamente.`);
      }
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : 'No se pudo cambiar el estado.');
    } finally {
      setBusyId(null);
    }
  }

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <span className="kicker">Configuración · Seguridad y acceso</span>
          <h1>Usuarios</h1>
          <p className="subtitle">
            Cree cuentas con contraseñas seguras y cambio obligatorio en el primer ingreso, asigne
            roles definidos en Roles y permisos, desbloquee cuentas y revoque sesiones activas.
          </p>
        </div>
        <div className="actions-row">
          <Link to="/rbac/roles" className="ghost btn-inline">
            <Icon name="shield-check" size={16} /> Roles y permisos
          </Link>
          {canCreate && (
            <button type="button" className="primary btn-inline" onClick={openCreate}>
              <Icon name="plus" size={16} /> Nuevo usuario
            </button>
          )}
        </div>
      </div>

      <div className="kpi-grid">
        <div className="kpi tone-total">
          <div className="kpi-top">
            <span className="icon-circle">
              <Icon name="users" size={20} />
            </span>
            <span className="pill ok subtle">{stats.activeCount} activos</span>
          </div>
          <div className="figure mono">{users.length}</div>
          <div className="label">Usuarios registrados</div>
          <div className="amount">{users.length - stats.activeCount} inactivos en el tenant</div>
        </div>

        <div className="kpi tone-alert" style={{ '--kpi-accent': 'var(--amber)' } as CSSProperties}>
          <div className="kpi-top">
            <span className="icon-circle">
              <Icon name="lock" size={20} />
            </span>
            <span className={`pill ${stats.lockedCount > 0 ? 'reject' : 'ok'} subtle`}>
              {stats.lockedCount > 0 ? 'Requiere atención' : 'Sin bloqueos'}
            </span>
          </div>
          <div className="figure mono">{stats.lockedCount}</div>
          <div className="label">Cuentas bloqueadas</div>
          <div className="amount">Bloqueo automático por intentos fallidos</div>
        </div>

        <div className="kpi tone-neutral" style={{ '--kpi-accent': '#1e40af' } as CSSProperties}>
          <div className="kpi-top">
            <span className="icon-circle">
              <Icon name="shield-check" size={20} />
            </span>
            <span className="pill progress subtle">RBAC</span>
          </div>
          <div className="figure mono">{roles.length}</div>
          <div className="label">Roles disponibles</div>
          <div className="amount">{stats.pendingPwdCount} con cambio de clave pendiente</div>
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
            <h3>Directorio de usuarios</h3>
            <p className="card-sub">
              Cada usuario hereda únicamente los permisos por módulo de los roles que tenga
              asignados.
            </p>
          </div>
          <div className="table-tools">
            <label className="search-input" htmlFor="user-search">
              <Icon name="search" size={15} />
              <input
                id="user-search"
                type="search"
                placeholder="Buscar por nombre, correo o rol…"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
              />
            </label>
            <select
              aria-label="Filtrar por estado"
              value={statusFilter}
              onChange={(e) =>
                setStatusFilter(e.target.value as 'todos' | 'activos' | 'inactivos' | 'bloqueados')
              }
            >
              <option value="todos">Todos los estados</option>
              <option value="activos">Solo activos</option>
              <option value="inactivos">Solo inactivos</option>
              <option value="bloqueados">Bloqueados</option>
            </select>
            <select
              aria-label="Filtrar por rol"
              value={roleFilter}
              onChange={(e) => setRoleFilter(e.target.value)}
            >
              <option value="todos">Todos los roles</option>
              {roles.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.name}
                </option>
              ))}
            </select>
            {branches.length > 0 && (
              <select
                aria-label="Filtrar por sucursal o tienda"
                value={branchFilter}
                onChange={(e) => setBranchFilter(e.target.value)}
              >
                <option value="todos">Todas las sucursales</option>
                {branches.map((b) => (
                  <option key={b.id} value={b.id}>
                    {b.codigo} · {b.nombre}
                  </option>
                ))}
                <option value="__none__">Sin sucursal fija</option>
              </select>
            )}
          </div>
        </div>

        {loading ? (
          <div className="loading" style={{ padding: '2rem' }}>
            <Icon name="loader" size={20} /> Cargando usuarios…
          </div>
        ) : (
          <div className="table-scroll">
            <table className="data">
              <thead>
                <tr>
                  <th>Usuario</th>
                  <th>Sucursal / Tienda</th>
                  <th>Roles asignados</th>
                  <th>Estado y seguridad</th>
                  <th>Último acceso</th>
                  <th style={{ textAlign: 'right' }}>Acciones</th>
                </tr>
              </thead>
              <tbody>
                {filtered.map((u) => {
                  const isSelf = me?.id === u.id;
                  const canManageTarget = me?.is_super_admin || !u.is_super_admin;
                  return (
                    <tr key={u.id}>
                      <td>
                        <div className="cell-main">
                          {u.full_name}{' '}
                          {isSelf && <span className="pill progress subtle">Tú</span>}
                        </div>
                        <div className="cell-sub mono">{u.email}</div>
                      </td>
                      <td>
                        {u.sucursal_nombre ? (
                          <div>
                            <div className="cell-main">
                              <span className="mono">{u.sucursal_codigo}</span> · {u.sucursal_nombre}
                            </div>
                            {u.sucursal_empresa_nombre && (
                              <div className="cell-sub">{u.sucursal_empresa_nombre}</div>
                            )}
                          </div>
                        ) : (
                          <span className="cell-sub">Acceso general</span>
                        )}
                      </td>
                      <td>
                        <div className="actions" style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
                          {u.role_ids.length === 0 ? (
                            <span className="pill alert subtle">Sin rol asignado</span>
                          ) : (
                            u.role_ids.map((rid) => {
                              const role = roleById.get(rid);
                              return (
                                <span
                                  key={rid}
                                  className={`pill ${role?.is_system ? 'progress' : 'neutral'} subtle`}
                                >
                                  {role?.name ?? 'Rol'}
                                </span>
                              );
                            })
                          )}
                        </div>
                      </td>
                      <td>
                        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
                          <span className={`pill ${u.active ? 'ok' : 'alert'}`}>
                            <span className="dot" />
                            {u.active ? 'Activo' : 'Inactivo'}
                          </span>
                          {u.is_locked && <span className="pill reject">Bloqueado</span>}
                          {u.active && u.must_change_password && (
                            <span className="pill alert subtle">Cambiar clave</span>
                          )}
                        </div>
                      </td>
                      <td>
                        {u.last_login_at ? formatDateTime(u.last_login_at) : 'Sin ingresos aún'}
                      </td>
                      <td style={{ textAlign: 'right' }}>
                        <div className="row-actions" style={{ justifyContent: 'flex-end' }}>
                          {canEdit && canManageTarget && (
                            <button type="button" className="ghost" onClick={() => openEdit(u)}>
                              Editar
                            </button>
                          )}
                          {canReset && canManageTarget && (
                            <button type="button" className="ghost" onClick={() => openReset(u)}>
                              Resetear clave
                            </button>
                          )}
                          {canEdit && canManageTarget && u.is_locked && (
                            <button
                              type="button"
                              className="ghost"
                              disabled={busyId === u.id}
                              onClick={() => void unlockAccount(u)}
                            >
                              Desbloquear
                            </button>
                          )}
                          {canEdit && canManageTarget && u.active && (
                            <button
                              type="button"
                              className="ghost"
                              disabled={busyId === u.id}
                              onClick={() => void revokeUserSessions(u)}
                              title="Invalidar tokens activos en todos los dispositivos"
                            >
                              Cerrar sesiones
                            </button>
                          )}
                          {((u.active && canDelete) || (!u.active && canEdit)) &&
                            canManageTarget &&
                            !isSelf && (
                              <button
                                type="button"
                                className="ghost"
                                disabled={busyId === u.id}
                                onClick={() => void toggleActive(u)}
                              >
                                {u.active ? 'Desactivar' : 'Reactivar'}
                              </button>
                            )}
                        </div>
                      </td>
                    </tr>
                  );
                })}
                {filtered.length === 0 && (
                  <tr>
                    <td colSpan={6} className="empty">
                      No se encontraron usuarios con los filtros seleccionados.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Modal: Crear / Editar usuario */}
      {modalOpen && (
        <Modal
          kicker="Seguridad y acceso"
          title={editing ? `Editar usuario · ${editing.full_name}` : 'Nuevo usuario'}
          onClose={() => !saving && setModalOpen(false)}
          wide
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
                onClick={() => void saveUser()}
              >
                <Icon name={saving ? 'loader' : 'save'} size={15} />{' '}
                {saving ? 'Guardando…' : editing ? 'Guardar cambios' : 'Crear usuario'}
              </button>
            </>
          }
        >
          <div className="form-stack">
            <div className="form-row">
              <div className="field">
                <label htmlFor="usr-fullname">Nombre completo *</label>
                <input
                  id="usr-fullname"
                  type="text"
                  maxLength={256}
                  placeholder="Ej. María Fernanda Pérez"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                />
              </div>
              <div className="field">
                <label htmlFor="usr-email">Correo electrónico *</label>
                <input
                  id="usr-email"
                  type="email"
                  maxLength={320}
                  disabled={Boolean(editing)}
                  placeholder="usuario@empresa.com"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                />
              </div>
            </div>

            {!editing && (
              <div className="field">
                <div
                  style={{
                    display: 'flex',
                    justifyContent: 'space-between',
                    alignItems: 'center',
                    marginBottom: 4,
                  }}
                >
                  <label htmlFor="usr-password" style={{ margin: 0 }}>
                    Contraseña temporal *
                  </label>
                  <div style={{ display: 'flex', gap: 8 }}>
                    <button
                      type="button"
                      className="ghost"
                      onClick={() => {
                        setPassword(generateSecurePassword());
                        setShowPwd(true);
                      }}
                    >
                      <Icon name="sparkles" size={14} /> Generar segura
                    </button>
                    <button type="button" className="ghost" onClick={() => setShowPwd((v) => !v)}>
                      {showPwd ? 'Ocultar' : 'Mostrar'}
                    </button>
                  </div>
                </div>
                <input
                  id="usr-password"
                  type={showPwd ? 'text' : 'password'}
                  autoComplete="new-password"
                  placeholder="Mínimo 10 caracteres con mayúscula, minúscula, número y símbolo"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                />
                <div className="pwd-rules">
                  {pwdRules.map((rule) => (
                    <span key={rule.label} className={`pwd-rule${rule.ok ? ' ok' : ''}`}>
                      <Icon name={rule.ok ? 'circle-check' : 'clock'} size={12} /> {rule.label}
                    </span>
                  ))}
                </div>
              </div>
            )}

            <div className="field">
              <div
                style={{
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'center',
                  marginBottom: 4,
                }}
              >
                <label htmlFor="usr-branch" style={{ margin: 0 }}>
                  Perfil de Sucursal / Tienda
                </label>
                <Link
                  to="/branches"
                  className="link-inline"
                  style={{ fontSize: 'var(--fs-secondary)' }}
                >
                  Gestionar sucursales / tiendas →
                </Link>
              </div>
              <select
                id="usr-branch"
                aria-label="Perfil de Sucursal / Tienda"
                value={selectedBranchId}
                onChange={(e) => setSelectedBranchId(e.target.value)}
              >
                <option value="">Acceso general (sin sucursal o tienda fija)</option>
                {branches
                  .filter((b) => b.activa || b.id === selectedBranchId)
                  .map((b) => (
                    <option key={b.id} value={b.id}>
                      {b.empresa_nombre ? `${b.empresa_nombre} · ` : ''}
                      {b.codigo} · {b.nombre} ({BRANCH_TYPE_LABEL[b.tipo] ?? b.tipo})
                    </option>
                  ))}
              </select>
              <span className="cell-sub">
                Asocia al usuario a una sucursal o tienda específica de la empresa; sus permisos
                efectivos se definen según el rol seleccionado abajo.
              </span>
            </div>

            <div className="field">
              <label>Roles y permisos asignados</label>
              <p className="card-sub" style={{ margin: '0 0 0.5rem' }}>
                Seleccione los roles configurados en{' '}
                <Link to="/rbac/roles" className="link-inline">
                  Roles y permisos
                </Link>
                . El usuario solo podrá acceder a los módulos y acciones marcados en esos roles.
              </p>
              <div className="role-picker">
                {roles.map((r) => {
                  const disabled = r.is_system && !me?.is_super_admin;
                  const checked = selectedRoleIds.includes(r.id);
                  const modCount = Object.keys(r.permissions.modulos ?? {}).length;
                  return (
                    <label
                      key={r.id}
                      className={`role-pick-card${checked ? ' checked' : ''}${disabled ? ' disabled' : ''}`}
                    >
                      <input
                        type="checkbox"
                        checked={checked}
                        disabled={disabled}
                        onChange={() => toggleRole(r.id)}
                      />
                      <div>
                        <div className="cell-main">
                          {r.name} {r.is_system && <span className="pill progress subtle">sistema</span>}
                        </div>
                        <div className="cell-sub">
                          {r.is_system
                            ? 'Acceso total al tenant (solo asignable por super_admin)'
                            : r.description || `${modCount} módulo(s) configurados`}
                        </div>
                      </div>
                    </label>
                  );
                })}
              </div>
            </div>

            {selectedRoleIds.length > 0 && (
              <div className="perm-preview">
                <div className="cell-main" style={{ marginBottom: 6 }}>
                  Alcance efectivo del usuario
                </div>
                {previewPermissions.isSuper ? (
                  <span className="pill progress">Acceso total a todos los módulos del tenant</span>
                ) : previewPermissions.modules.length === 0 ? (
                  <span className="cell-sub">
                    Los roles seleccionados aún no tienen permisos marcados. Configúrelos en Roles y
                    permisos.
                  </span>
                ) : (
                  <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
                    {previewPermissions.modules.map((m) => (
                      <span key={m.label} className="pill ok subtle">
                        {m.label} ({m.count})
                      </span>
                    ))}
                  </div>
                )}
              </div>
            )}

            {editing && me?.id !== editing.id && (
              <label className="inline-check">
                <input
                  type="checkbox"
                  checked={active}
                  onChange={(e) => setActive(e.target.checked)}
                />{' '}
                Usuario activo (al desactivar se revocan sus sesiones inmediatamente)
              </label>
            )}

            {formError && <div className="error">{formError}</div>}
          </div>
        </Modal>
      )}

      {/* Modal: Resetear contraseña */}
      {resetTarget && (
        <Modal
          kicker={`Cuenta ${resetTarget.email}`}
          title={`Resetear contraseña · ${resetTarget.full_name}`}
          onClose={() => !resetting && setResetTarget(null)}
          footer={
            <>
              <button
                type="button"
                className="ghost"
                onClick={() => setResetTarget(null)}
                disabled={resetting}
              >
                Cancelar
              </button>
              <button
                type="button"
                className="primary btn-inline"
                disabled={resetting}
                onClick={() => void confirmResetPassword()}
              >
                <Icon name={resetting ? 'loader' : 'lock'} size={15} />{' '}
                {resetting ? 'Aplicando…' : 'Confirmar reseteo'}
              </button>
            </>
          }
        >
          <div className="form-stack">
            <p className="card-sub" style={{ margin: 0 }}>
              Al resetear la contraseña se invalidarán todas las sesiones abiertas, se desbloqueará
              la cuenta y el usuario deberá elegir una nueva clave al iniciar sesión.
            </p>
            <div className="field">
              <div
                style={{
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'center',
                  marginBottom: 4,
                }}
              >
                <label htmlFor="rst-password" style={{ margin: 0 }}>
                  Nueva contraseña temporal *
                </label>
                <div style={{ display: 'flex', gap: 8 }}>
                  <button
                    type="button"
                    className="ghost"
                    onClick={() => {
                      setResetPwd(generateSecurePassword());
                      setShowResetPwd(true);
                    }}
                  >
                    <Icon name="sparkles" size={14} /> Generar segura
                  </button>
                  <button
                    type="button"
                    className="ghost"
                    onClick={() => setShowResetPwd((v) => !v)}
                  >
                    {showResetPwd ? 'Ocultar' : 'Mostrar'}
                  </button>
                </div>
              </div>
              <input
                id="rst-password"
                type={showResetPwd ? 'text' : 'password'}
                autoComplete="new-password"
                value={resetPwd}
                onChange={(e) => setResetPwd(e.target.value)}
              />
              <div className="pwd-rules">
                {resetRules.map((rule) => (
                  <span key={rule.label} className={`pwd-rule${rule.ok ? ' ok' : ''}`}>
                    <Icon name={rule.ok ? 'circle-check' : 'clock'} size={12} /> {rule.label}
                  </span>
                ))}
              </div>
            </div>
            {resetError && <div className="error">{resetError}</div>}
          </div>
        </Modal>
      )}
    </div>
  );
}
