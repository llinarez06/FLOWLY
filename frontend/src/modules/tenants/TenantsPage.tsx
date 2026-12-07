import { useCallback, useEffect, useMemo, useState, type CSSProperties } from 'react';
import { ApiError, apiGet, apiPatch, apiPost } from '../../core/api';
import { useAuth } from '../../core/auth';
import { formatDate } from '../../core/taxonomy';
import { toast } from '../../core/toast';
import { Icon } from '../../components/Icon';
import { Modal } from '../../components/Modal';

type TenantItem = {
  id: string;
  slug: string;
  name: string;
  active: boolean;
  created_at: string;
};

type CreatedCredentials = {
  name: string;
  slug: string;
  email: string;
  password: string;
};

function toSlug(name: string): string {
  return name
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, 64);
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

function evaluatePassword(password: string) {
  const bytes = new TextEncoder().encode(password).length;
  return [
    { label: 'Mínimo 10 caracteres', ok: password.length >= 10 },
    { label: 'Una mayúscula', ok: /[A-Z]/.test(password) },
    { label: 'Una minúscula', ok: /[a-z]/.test(password) },
    { label: 'Un número', ok: /[0-9]/.test(password) },
    { label: 'Un símbolo', ok: /[^A-Za-z0-9]/.test(password) },
    { label: 'Máximo 72 bytes', ok: bytes > 0 && bytes <= 72 },
  ];
}

export function TenantsPage() {
  const me = useAuth((s) => s.me);
  const [tenants, setTenants] = useState<TenantItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useState('');

  // Modal crear organización
  const [createOpen, setCreateOpen] = useState(false);
  const [name, setName] = useState('');
  const [slug, setSlug] = useState('');
  const [slugEdited, setSlugEdited] = useState(false);
  const [adminName, setAdminName] = useState('');
  const [adminEmail, setAdminEmail] = useState('');
  const [adminPassword, setAdminPassword] = useState('');
  const [showPwd, setShowPwd] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  // Modal editar nombre
  const [editing, setEditing] = useState<TenantItem | null>(null);
  const [editName, setEditName] = useState('');
  const [editError, setEditError] = useState<string | null>(null);

  // Modal credenciales recién creadas
  const [createdCreds, setCreatedCreds] = useState<CreatedCredentials | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await apiGet<TenantItem[]>('/tenants');
      setTenants(data);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'No se pudieron cargar las organizaciones');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return tenants;
    return tenants.filter(
      (t) => t.name.toLowerCase().includes(q) || t.slug.toLowerCase().includes(q),
    );
  }, [tenants, query]);

  const activeCount = useMemo(() => tenants.filter((t) => t.active).length, [tenants]);
  const pwdRules = useMemo(() => evaluatePassword(adminPassword), [adminPassword]);

  function openCreate() {
    setName('');
    setSlug('');
    setSlugEdited(false);
    setAdminName('');
    setAdminEmail('');
    setAdminPassword(generateSecurePassword());
    setShowPwd(true);
    setFormError(null);
    setCreateOpen(true);
  }

  async function saveCreate() {
    const cleanName = name.trim();
    const cleanSlug = slug.trim().toLowerCase();
    const cleanAdminName = adminName.trim();
    const cleanAdminEmail = adminEmail.trim().toLowerCase();

    if (cleanName.length < 2) {
      setFormError('Ingrese el nombre de la empresa (mínimo 2 caracteres).');
      return;
    }
    if (!/^[a-z0-9][a-z0-9-]{1,63}$/.test(cleanSlug)) {
      setFormError('El código Tenant debe usar solo minúsculas, números y guiones (mín. 2).');
      return;
    }
    if (cleanAdminName.length < 2 || !cleanAdminEmail.includes('@')) {
      setFormError('Indique el nombre y correo válido del administrador inicial.');
      return;
    }
    if (evaluatePassword(adminPassword).some((r) => !r.ok)) {
      setFormError('La contraseña temporal no cumple todos los requisitos de seguridad.');
      return;
    }

    setSaving(true);
    setFormError(null);
    try {
      const created = await apiPost<TenantItem>('/tenants', {
        name: cleanName,
        slug: cleanSlug,
        admin_full_name: cleanAdminName,
        admin_email: cleanAdminEmail,
        admin_password: adminPassword,
      });
      setTenants((prev) => [...prev, created].sort((a, b) => a.name.localeCompare(b.name)));
      setCreateOpen(false);
      setCreatedCreds({
        name: created.name,
        slug: created.slug,
        email: cleanAdminEmail,
        password: adminPassword,
      });
      toast.success(`Organización «${created.name}» creada con entorno 100% aislado.`);
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : 'No se pudo crear la organización.';
      setFormError(msg);
      toast.error(msg, 'Error al crear organización');
    } finally {
      setSaving(false);
    }
  }

  function openEdit(t: TenantItem) {
    setEditing(t);
    setEditName(t.name);
    setEditError(null);
  }

  async function saveEdit() {
    if (!editing) return;
    const cleanName = editName.trim();
    if (cleanName.length < 2) {
      setEditError('El nombre debe tener al menos 2 caracteres.');
      return;
    }
    setSaving(true);
    setEditError(null);
    try {
      const updated = await apiPatch<TenantItem>(`/tenants/${editing.id}`, { name: cleanName });
      setTenants((prev) => prev.map((x) => (x.id === updated.id ? updated : x)));
      setEditing(null);
      toast.success(`Organización «${updated.name}» actualizada.`);
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : 'No se pudo actualizar.';
      setEditError(msg);
      toast.error(msg);
    } finally {
      setSaving(false);
    }
  }

  async function toggleActive(t: TenantItem) {
    setBusyId(t.id);
    try {
      const updated = await apiPatch<TenantItem>(`/tenants/${t.id}`, { active: !t.active });
      setTenants((prev) => prev.map((x) => (x.id === updated.id ? updated : x)));
      toast.success(
        updated.active
          ? `Organización «${updated.name}» activada.`
          : `Organización «${updated.name}» suspendida.`,
      );
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : 'No se pudo cambiar el estado.');
    } finally {
      setBusyId(null);
    }
  }

  async function copyCredentials(creds: CreatedCredentials) {
    const loginUrl =
      typeof window !== 'undefined' ? `${window.location.origin}/login` : '/login';
    const text = [
      `Acceso a Flowly — ${creds.name}`,
      `URL: ${loginUrl}`,
      `Empresa / Tenant: ${creds.slug}`,
      `Correo: ${creds.email}`,
      `Contraseña temporal: ${creds.password}`,
      '(Al ingresar por primera vez el sistema pedirá cambiar la contraseña.)',
    ].join('\n');
    try {
      await navigator.clipboard.writeText(text);
      toast.success('Credenciales copiadas al portapapeles.');
    } catch {
      toast.error('No se pudo copiar automáticamente; seleccione el texto manualmente.');
    }
  }

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <span className="kicker">Plataforma · Multiempresa SaaS</span>
          <h1>Organizaciones (Tenants)</h1>
          <p className="subtitle">
            Cree empresas clientes independientes. Cada organización tiene su propio código de
            acceso (Tenant), su administrador inicial y aislamiento total en base de datos (RLS)
            para expedientes, documentos, usuarios, roles y Pagos y tesorería.
          </p>
        </div>
        <div className="actions-row">
          <button type="button" className="primary btn-inline" onClick={openCreate}>
            <Icon name="plus" size={16} /> Nueva organización
          </button>
        </div>
      </div>

      <div className="kpi-grid">
        <div className="kpi tone-total">
          <div className="kpi-top">
            <span className="icon-circle">
              <Icon name="building-2" size={20} />
            </span>
            <span className="pill ok subtle">RLS activo</span>
          </div>
          <div className="figure mono">{tenants.length}</div>
          <div className="label">Organizaciones registradas</div>
          <div className="amount">Entornos completamente aislados</div>
        </div>

        <div className="kpi tone-ok" style={{ '--kpi-accent': 'var(--green)' } as CSSProperties}>
          <div className="kpi-top">
            <span className="icon-circle">
              <Icon name="circle-check" size={20} />
            </span>
            <span className="pill progress subtle">Operando</span>
          </div>
          <div className="figure mono">{activeCount}</div>
          <div className="label">Organizaciones activas</div>
          <div className="amount">{tenants.length - activeCount} suspendidas</div>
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
            <h3>Empresas clientes en la plataforma</h3>
            <p className="card-sub">
              Cada cliente inicia sesión con su código <strong>Tenant</strong> y solo ve su propia
              información.
            </p>
          </div>
          <div className="table-tools">
            <label className="search-input" htmlFor="tenant-search">
              <Icon name="search" size={15} />
              <input
                id="tenant-search"
                type="search"
                placeholder="Buscar por nombre o código Tenant…"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
              />
            </label>
          </div>
        </div>

        {loading ? (
          <div className="loading" style={{ padding: '2rem' }}>
            <Icon name="loader" size={20} /> Cargando organizaciones…
          </div>
        ) : (
          <div className="table-scroll">
            <table className="data">
              <thead>
                <tr>
                  <th>Organización / Empresa</th>
                  <th>Código de ingreso (Tenant)</th>
                  <th>Estado</th>
                  <th>Creada</th>
                  <th style={{ textAlign: 'right' }}>Acciones</th>
                </tr>
              </thead>
              <tbody>
                {filtered.map((t) => {
                  const isPlatform = me?.tenant_slug === t.slug;
                  return (
                    <tr key={t.id}>
                      <td>
                        <div className="cell-main">
                          {t.name}{' '}
                          {isPlatform && <span className="pill progress subtle">Plataforma</span>}
                        </div>
                      </td>
                      <td className="mono">{t.slug}</td>
                      <td>
                        <span className={`pill ${t.active ? 'ok' : 'alert'}`}>
                          <span className="dot" />
                          {t.active ? 'Activa' : 'Suspendida'}
                        </span>
                      </td>
                      <td>{formatDate(t.created_at)}</td>
                      <td style={{ textAlign: 'right' }}>
                        <div className="row-actions" style={{ justifyContent: 'flex-end' }}>
                          <button type="button" className="ghost" onClick={() => openEdit(t)}>
                            Editar
                          </button>
                          {!isPlatform && (
                            <button
                              type="button"
                              className="ghost"
                              disabled={busyId === t.id}
                              onClick={() => void toggleActive(t)}
                            >
                              {t.active ? 'Suspender' : 'Activar'}
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })}
                {filtered.length === 0 && (
                  <tr>
                    <td colSpan={5} className="empty">
                      No se encontraron organizaciones.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Modal: Nueva organización */}
      {createOpen && (
        <Modal
          kicker="Alta de empresa cliente"
          title="Nueva organización (Tenant)"
          onClose={() => !saving && setCreateOpen(false)}
          wide
          footer={
            <>
              <button
                type="button"
                className="ghost"
                onClick={() => setCreateOpen(false)}
                disabled={saving}
              >
                Cancelar
              </button>
              <button
                type="button"
                className="primary btn-inline"
                disabled={saving}
                onClick={() => void saveCreate()}
              >
                <Icon name={saving ? 'loader' : 'save'} size={15} />{' '}
                {saving ? 'Creando…' : 'Crear organización y administrador'}
              </button>
            </>
          }
        >
          <div className="form-stack">
            <div className="form-row">
              <div className="field">
                <label htmlFor="tnt-name">Nombre de la empresa cliente *</label>
                <input
                  id="tnt-name"
                  placeholder="Ej. Distribuidora Andina, C.A."
                  value={name}
                  onChange={(e) => {
                    const next = e.target.value;
                    setName(next);
                    if (!slugEdited) setSlug(toSlug(next));
                  }}
                />
              </div>
              <div className="field">
                <label htmlFor="tnt-slug">Código de ingreso (Tenant) *</label>
                <input
                  id="tnt-slug"
                  placeholder="Ej. andina"
                  value={slug}
                  onChange={(e) => {
                    setSlugEdited(true);
                    setSlug(e.target.value.toLowerCase().replace(/[^a-z0-9-]/g, ''));
                  }}
                />
              </div>
            </div>

            <div className="form-row">
              <div className="field">
                <label htmlFor="tnt-admin-name">Nombre del administrador inicial *</label>
                <input
                  id="tnt-admin-name"
                  placeholder="Ej. Carlos Mendoza"
                  value={adminName}
                  onChange={(e) => setAdminName(e.target.value)}
                />
              </div>
              <div className="field">
                <label htmlFor="tnt-admin-email">Correo del administrador *</label>
                <input
                  id="tnt-admin-email"
                  type="email"
                  placeholder="admin@empresa.com"
                  value={adminEmail}
                  onChange={(e) => setAdminEmail(e.target.value)}
                />
              </div>
            </div>

            <div className="field">
              <div
                style={{
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'center',
                  marginBottom: 4,
                }}
              >
                <label htmlFor="tnt-admin-pwd" style={{ margin: 0 }}>
                  Contraseña temporal del administrador *
                </label>
                <div style={{ display: 'flex', gap: 8 }}>
                  <button
                    type="button"
                    className="ghost"
                    onClick={() => {
                      setAdminPassword(generateSecurePassword());
                      setShowPwd(true);
                    }}
                  >
                    <Icon name="sparkles" size={14} /> Generar otra
                  </button>
                  <button type="button" className="ghost" onClick={() => setShowPwd((v) => !v)}>
                    {showPwd ? 'Ocultar' : 'Mostrar'}
                  </button>
                </div>
              </div>
              <input
                id="tnt-admin-pwd"
                type={showPwd ? 'text' : 'password'}
                value={adminPassword}
                onChange={(e) => setAdminPassword(e.target.value)}
              />
              <div className="pwd-rules">
                {pwdRules.map((rule) => (
                  <span key={rule.label} className={`pwd-rule${rule.ok ? ' ok' : ''}`}>
                    <Icon name={rule.ok ? 'circle-check' : 'clock'} size={12} /> {rule.label}
                  </span>
                ))}
              </div>
            </div>

            {formError && <div className="error">{formError}</div>}
          </div>
        </Modal>
      )}

      {/* Modal: Editar nombre */}
      {editing && (
        <Modal
          kicker={`Tenant ${editing.slug}`}
          title="Editar organización"
          onClose={() => !saving && setEditing(null)}
          footer={
            <>
              <button type="button" className="ghost" onClick={() => setEditing(null)}>
                Cancelar
              </button>
              <button
                type="button"
                className="primary btn-inline"
                disabled={saving}
                onClick={() => void saveEdit()}
              >
                <Icon name="save" size={15} /> Guardar
              </button>
            </>
          }
        >
          <div className="form-stack">
            <div className="field">
              <label htmlFor="tnt-edit-name">Nombre de la organización</label>
              <input
                id="tnt-edit-name"
                value={editName}
                onChange={(e) => setEditName(e.target.value)}
              />
            </div>
            {editError && <div className="error">{editError}</div>}
          </div>
        </Modal>
      )}

      {/* Modal: Credenciales generadas para entregar al cliente */}
      {createdCreds && (
        <Modal
          kicker="Organización lista"
          title={`Credenciales de ${createdCreds.name}`}
          onClose={() => setCreatedCreds(null)}
          footer={
            <>
              <button
                type="button"
                className="ghost"
                onClick={() => void copyCredentials(createdCreds)}
              >
                Copiar credenciales
              </button>
              <button
                type="button"
                className="primary"
                onClick={() => setCreatedCreds(null)}
              >
                Entendido
              </button>
            </>
          }
        >
          <div className="form-stack">
            <p className="card-sub" style={{ margin: 0 }}>
              Entregue estos datos al administrador de la empresa cliente. Al iniciar sesión por
              primera vez, Flowly le pedirá definir una contraseña propia y luego podrá crear sus
              propios usuarios y roles aislados.
            </p>
            <div className="perm-preview">
              <div>
                <strong>Empresa / Tenant:</strong> <span className="mono">{createdCreds.slug}</span>
              </div>
              <div>
                <strong>Correo:</strong> <span className="mono">{createdCreds.email}</span>
              </div>
              <div>
                <strong>Contraseña temporal:</strong>{' '}
                <span className="mono">{createdCreds.password}</span>
              </div>
            </div>
          </div>
        </Modal>
      )}
    </div>
  );
}
