import { useCallback, useEffect, useState } from 'react';
import { ApiError, apiGet, apiPost, apiPut } from '../../core/api';
import { formatDateTime } from '../../core/taxonomy';
import { toast } from '../../core/toast';
import { Icon } from '../../components/Icon';

type SmtpConfig = {
  activo: boolean;
  host: string;
  port: number;
  username: string;
  has_password: boolean;
  use_tls: boolean;
  use_ssl: boolean;
  from_email: string;
  from_name: string;
  reply_to: string;
  updated_at: string | null;
};

type EmailRule = {
  id: string;
  proceso: string;
  nombre: string;
  activo: boolean;
  asunto: string;
  cuerpo: string;
  enviar_a_contraparte: boolean;
  copia_emails: string;
  adjuntar_pdf: boolean;
  updated_at: string;
};

type EmailLog = {
  id: string;
  proceso: string;
  referencia_codigo: string;
  destinatarios: string;
  asunto: string;
  estado: 'enviado' | 'error' | 'omitido';
  detalle_error: string | null;
  created_at: string;
};

type TemplateVar = { key: string; label: string };

const PROCESS_LABELS: Record<string, string> = {
  orden_compra: 'Orden de compra',
  orden_venta: 'Orden de venta',
  factura_venta: 'Facturación fiscal (venta)',
  factura_compra: 'Factura de compra',
  nota_entrega: 'Nota de entrega',
  pago_proveedor: 'Pago a proveedor',
};

const EMPTY_SMTP: SmtpConfig = {
  activo: false,
  host: '',
  port: 587,
  username: '',
  has_password: false,
  use_tls: true,
  use_ssl: false,
  from_email: '',
  from_name: 'Flowly · Tesorería',
  reply_to: '',
  updated_at: null,
};

export function EmailAutomationTab() {
  const [smtp, setSmtp] = useState<SmtpConfig>(EMPTY_SMTP);
  const [smtpPassword, setSmtpPassword] = useState('');
  const [rules, setRules] = useState<EmailRule[]>([]);
  const [vars, setVars] = useState<TemplateVar[]>([]);
  const [logs, setLogs] = useState<EmailLog[]>([]);
  const [selectedProceso, setSelectedProceso] = useState<string>('orden_compra');
  const [draft, setDraft] = useState<EmailRule | null>(null);
  const [preview, setPreview] = useState<{ asunto: string; cuerpo_texto: string } | null>(null);
  const [testEmail, setTestEmail] = useState('');

  const [loading, setLoading] = useState(true);
  const [savingSmtp, setSavingSmtp] = useState(false);
  const [testingSmtp, setTestingSmtp] = useState(false);
  const [savingRule, setSavingRule] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [cfg, rls, vrs, lgs] = await Promise.all([
        apiGet<SmtpConfig>('/workflows/email/config'),
        apiGet<EmailRule[]>('/workflows/email/rules'),
        apiGet<TemplateVar[]>('/workflows/email/variables'),
        apiGet<EmailLog[]>('/workflows/email/logs'),
      ]);
      setSmtp(cfg);
      setRules(rls);
      setVars(vrs);
      setLogs(lgs);
      setDraft((prev) => {
        const target = prev?.proceso ?? rls[0]?.proceso ?? 'orden_compra';
        const match = rls.find((r) => r.proceso === target) ?? rls[0] ?? null;
        if (match) setSelectedProceso(match.proceso);
        return match ? { ...match } : null;
      });
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : 'No se pudo cargar la configuración de correo automático.',
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  function selectRule(r: EmailRule) {
    setSelectedProceso(r.proceso);
    setDraft({ ...r });
    setPreview(null);
  }

  async function saveSmtp() {
    setSavingSmtp(true);
    setError(null);
    try {
      const saved = await apiPut<SmtpConfig>('/workflows/email/config', {
        activo: smtp.activo,
        host: smtp.host,
        port: Number(smtp.port) || 587,
        username: smtp.username,
        password: smtpPassword || null,
        use_tls: smtp.use_tls,
        use_ssl: smtp.use_ssl,
        from_email: smtp.from_email,
        from_name: smtp.from_name,
        reply_to: smtp.reply_to,
      });
      setSmtp(saved);
      setSmtpPassword('');
      toast.success('Configuración SMTP guardada correctamente.');
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : 'No se pudo guardar SMTP';
      setError(msg);
      toast.error(msg, 'Error al guardar SMTP');
    } finally {
      setSavingSmtp(false);
    }
  }

  async function sendTest() {
    if (!testEmail.trim()) {
      toast.error('Indique un correo de destino para la prueba.');
      return;
    }
    setTestingSmtp(true);
    setError(null);
    try {
      const res = await apiPost<{ ok: boolean; detail: string }>('/workflows/email/test', {
        to_email: testEmail.trim(),
        proceso: selectedProceso,
      });
      toast.success(res.detail);
      setLogs(await apiGet<EmailLog[]>('/workflows/email/logs'));
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : 'Error al enviar correo de prueba';
      setError(msg);
      toast.error(msg, 'Fallo en envío de prueba');
      setLogs(await apiGet<EmailLog[]>('/workflows/email/logs').catch(() => logs));
    } finally {
      setTestingSmtp(false);
    }
  }

  async function saveRule() {
    if (!draft) return;
    setSavingRule(true);
    setError(null);
    try {
      const saved = await apiPut<EmailRule>(`/workflows/email/rules/${draft.proceso}`, {
        activo: draft.activo,
        nombre: draft.nombre,
        asunto: draft.asunto,
        cuerpo: draft.cuerpo,
        enviar_a_contraparte: draft.enviar_a_contraparte,
        copia_emails: draft.copia_emails,
        adjuntar_pdf: draft.adjuntar_pdf,
      });
      setRules((prev) => prev.map((r) => (r.proceso === saved.proceso ? saved : r)));
      setDraft({ ...saved });
      toast.success(`Plantilla «${saved.nombre}» guardada correctamente.`);
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : 'No se pudo guardar la plantilla';
      setError(msg);
      toast.error(msg, 'Error al guardar plantilla');
    } finally {
      setSavingRule(false);
    }
  }

  async function togglePreview() {
    if (!draft) return;
    if (preview) {
      setPreview(null);
      return;
    }
    try {
      const res = await apiPost<{ asunto: string; cuerpo_texto: string }>(
        `/workflows/email/rules/${draft.proceso}/preview`,
        { asunto: draft.asunto, cuerpo: draft.cuerpo },
      );
      setPreview(res);
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : 'No se pudo generar la vista previa');
    }
  }

  function insertVar(key: string) {
    if (!draft) return;
    setDraft({ ...draft, cuerpo: `${draft.cuerpo}{{${key}}}` });
  }

  if (loading) {
    return (
      <div className="card loading" style={{ padding: '2rem' }}>
        <Icon name="loader" size={20} /> Cargando configuración de correo automático…
      </div>
    );
  }

  return (
    <div className="stack">
      {error && <div className="error">{error}</div>}

      {/* 1. Configuración SMTP */}
      <div className="card">
        <div className="table-head" style={{ padding: '0 0 0.9rem 0', borderBottom: '1px solid var(--line-soft)' }}>
          <div>
            <h3>Servidor de correo automático (SMTP)</h3>
            <p className="card-sub">
              Configura la cuenta saliente de tu organización (Gmail con clave de aplicación,
              Microsoft 365, Zoho o SMTP propio) para enviar notificaciones automáticas a
              proveedores y clientes.
            </p>
          </div>
          <label className="check" style={{ margin: 0 }}>
            <input
              type="checkbox"
              checked={smtp.activo}
              onChange={(e) => setSmtp((s) => ({ ...s, activo: e.target.checked }))}
            />
            <strong>Activar envío automático</strong>
          </label>
        </div>

        <div className="form-grid" style={{ marginTop: '1rem' }}>
          <label>
            Servidor SMTP (Host) *
            <input
              placeholder="Ej. smtp.gmail.com / smtp.office365.com"
              value={smtp.host}
              onChange={(e) => setSmtp((s) => ({ ...s, host: e.target.value }))}
            />
          </label>
          <label>
            Puerto
            <input
              type="number"
              min={1}
              max={65535}
              value={smtp.port}
              onChange={(e) => setSmtp((s) => ({ ...s, port: Number(e.target.value) || 587 }))}
            />
          </label>
          <label>
            Usuario SMTP
            <input
              placeholder="Ej. tesoreria@miempresa.com"
              value={smtp.username}
              onChange={(e) => setSmtp((s) => ({ ...s, username: e.target.value }))}
            />
          </label>
          <label>
            Contraseña / Clave de aplicación
            <input
              type="password"
              autoComplete="new-password"
              placeholder={
                smtp.has_password
                  ? '•••••••••• (guardada cifrada — dejar vacío para conservar)'
                  : 'Clave SMTP o App Password'
              }
              value={smtpPassword}
              onChange={(e) => setSmtpPassword(e.target.value)}
            />
          </label>
          <label>
            Correo remitente (From) *
            <input
              type="email"
              placeholder="notificaciones@miempresa.com"
              value={smtp.from_email}
              onChange={(e) => setSmtp((s) => ({ ...s, from_email: e.target.value }))}
            />
          </label>
          <label>
            Nombre visible remitente
            <input
              placeholder="Flowly · Tesorería"
              value={smtp.from_name}
              onChange={(e) => setSmtp((s) => ({ ...s, from_name: e.target.value }))}
            />
          </label>
          <label>
            Responder a (Reply-To, opcional)
            <input
              type="email"
              placeholder="compras@miempresa.com"
              value={smtp.reply_to}
              onChange={(e) => setSmtp((s) => ({ ...s, reply_to: e.target.value }))}
            />
          </label>
          <div style={{ display: 'flex', alignItems: 'flex-end', gap: '1rem', paddingBottom: 6 }}>
            <label className="check" style={{ margin: 0 }}>
              <input
                type="checkbox"
                checked={smtp.use_tls}
                onChange={(e) =>
                  setSmtp((s) => ({
                    ...s,
                    use_tls: e.target.checked,
                    use_ssl: e.target.checked ? false : s.use_ssl,
                  }))
                }
              />
              STARTTLS (587)
            </label>
            <label className="check" style={{ margin: 0 }}>
              <input
                type="checkbox"
                checked={smtp.use_ssl}
                onChange={(e) =>
                  setSmtp((s) => ({
                    ...s,
                    use_ssl: e.target.checked,
                    use_tls: e.target.checked ? false : s.use_tls,
                  }))
                }
              />
              SSL/TLS (465)
            </label>
          </div>
        </div>

        <div className="actions-row" style={{ marginTop: '1rem', flexWrap: 'wrap', gap: '0.6rem' }}>
          <button
            type="button"
            className="primary btn-inline"
            disabled={savingSmtp}
            onClick={() => void saveSmtp()}
          >
            <Icon name="save" size={15} /> {savingSmtp ? 'Guardando…' : 'Guardar SMTP'}
          </button>
          <span className="spacer" />
          <input
            aria-label="Correo de prueba"
            type="email"
            placeholder="tu-correo@empresa.com"
            value={testEmail}
            onChange={(e) => setTestEmail(e.target.value)}
            style={{ width: 230, height: 36 }}
          />
          <button
            type="button"
            className="ghost btn-inline"
            disabled={testingSmtp}
            onClick={() => void sendTest()}
          >
            <Icon name="sparkles" size={15} />{' '}
            {testingSmtp ? 'Enviando prueba…' : 'Enviar correo de prueba'}
          </button>
        </div>
      </div>

      {/* 2. Plantillas automáticas por proceso de Pagos y tesorería */}
      <div className="split">
        <aside className="card" style={{ padding: '1rem' }}>
          <h3 style={{ fontSize: 'var(--fs-block)', margin: '0 0 0.35rem' }}>
            Procesos de Pagos y tesorería
          </h3>
          <p className="card-sub" style={{ marginBottom: '0.75rem' }}>
            Activa y personaliza la plantilla de correo que se dispara automáticamente en cada
            evento.
          </p>
          <ul className="role-list">
            {rules.map((r) => (
              <li key={r.proceso}>
                <button
                  type="button"
                  className={selectedProceso === r.proceso ? 'selected' : ''}
                  onClick={() => selectRule(r)}
                >
                  <Icon name="file-text" size={15} />
                  <span style={{ flex: 1, textAlign: 'left' }}>
                    {PROCESS_LABELS[r.proceso] ?? r.nombre}
                  </span>
                  <span className={`pill ${r.activo ? 'ok' : 'neutral'} subtle`}>
                    {r.activo ? 'Activa' : 'Inactiva'}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </aside>

        {draft && (
          <div className="card">
            <div
              className="table-head"
              style={{ padding: '0 0 0.85rem 0', borderBottom: '1px solid var(--line-soft)' }}
            >
              <div>
                <h3>{PROCESS_LABELS[draft.proceso] ?? draft.nombre}</h3>
                <p className="card-sub">
                  Se dispara automáticamente al completar este proceso en Pagos y tesorería.
                </p>
              </div>
              <label className="check" style={{ margin: 0 }}>
                <input
                  type="checkbox"
                  checked={draft.activo}
                  onChange={(e) => setDraft({ ...draft, activo: e.target.checked })}
                />
                <strong>Notificación activa</strong>
              </label>
            </div>

            <div className="form-stack" style={{ marginTop: '1rem' }}>
              <div className="form-row">
                <label className="check" style={{ margin: 0 }}>
                  <input
                    type="checkbox"
                    checked={draft.enviar_a_contraparte}
                    onChange={(e) =>
                      setDraft({ ...draft, enviar_a_contraparte: e.target.checked })
                    }
                  />
                  Enviar al correo del proveedor / cliente (tomado de su expediente)
                </label>
                <label className="check" style={{ margin: 0 }}>
                  <input
                    type="checkbox"
                    checked={draft.adjuntar_pdf}
                    onChange={(e) => setDraft({ ...draft, adjuntar_pdf: e.target.checked })}
                  />
                  Adjuntar comprobante PDF (facturas y notas de entrega)
                </label>
              </div>

              <div className="field">
                <label htmlFor="wf-mail-cc">Correos en copia / internos (CC, separados por coma)</label>
                <input
                  id="wf-mail-cc"
                  placeholder="Ej. compras@miempresa.com, tesoreria@miempresa.com"
                  value={draft.copia_emails}
                  onChange={(e) => setDraft({ ...draft, copia_emails: e.target.value })}
                />
              </div>

              <div className="field">
                <label htmlFor="wf-mail-subject">Asunto del correo *</label>
                <input
                  id="wf-mail-subject"
                  value={draft.asunto}
                  onChange={(e) => setDraft({ ...draft, asunto: e.target.value })}
                />
              </div>

              <div className="field">
                <label htmlFor="wf-mail-body">Plantilla del mensaje *</label>
                <div className="chips" style={{ marginBottom: 6 }}>
                  {vars.map((v) => (
                    <button
                      key={v.key}
                      type="button"
                      className="chip-toggle"
                      title={v.label}
                      onClick={() => insertVar(v.key)}
                    >
                      {`{{${v.key}}}`}
                    </button>
                  ))}
                </div>
                <textarea
                  id="wf-mail-body"
                  rows={9}
                  value={draft.cuerpo}
                  onChange={(e) => setDraft({ ...draft, cuerpo: e.target.value })}
                />
              </div>

              {preview && (
                <div
                  className="card"
                  style={{
                    background: 'var(--bg-soft, #f8fafc)',
                    border: '1px solid var(--line)',
                    padding: '1rem',
                  }}
                >
                  <div className="cell-sub" style={{ marginBottom: 4 }}>
                    Vista previa con datos de ejemplo
                  </div>
                  <div className="cell-main" style={{ marginBottom: 8 }}>
                    Asunto: {preview.asunto}
                  </div>
                  <pre
                    style={{
                      margin: 0,
                      whiteSpace: 'pre-wrap',
                      fontFamily: 'inherit',
                      fontSize: 'var(--fs-secondary)',
                      lineHeight: 1.5,
                    }}
                  >
                    {preview.cuerpo_texto}
                  </pre>
                </div>
              )}

              <div className="actions-row">
                <button
                  type="button"
                  className="primary btn-inline"
                  disabled={savingRule}
                  onClick={() => void saveRule()}
                >
                  <Icon name="save" size={15} />{' '}
                  {savingRule ? 'Guardando…' : 'Guardar plantilla'}
                </button>
                <button type="button" className="ghost btn-inline" onClick={() => void togglePreview()}>
                  <Icon name="eye" size={15} /> {preview ? 'Ocultar vista previa' : 'Vista previa'}
                </button>
              </div>
            </div>
          </div>
        )}
      </div>

      {/* 3. Historial de envíos */}
      <div className="card table-card">
        <div className="table-head">
          <div>
            <h3>Historial de correos automáticos</h3>
            <p className="card-sub">
              Registro de notificaciones disparadas desde Pagos y tesorería y pruebas de envío.
            </p>
          </div>
          <button
            type="button"
            className="ghost btn-inline"
            onClick={() =>
              void apiGet<EmailLog[]>('/workflows/email/logs').then(setLogs).catch(() => undefined)
            }
          >
            <Icon name="clock" size={15} /> Actualizar historial
          </button>
        </div>
        <div className="table-scroll">
          <table className="data">
            <thead>
              <tr>
                <th>Fecha</th>
                <th>Proceso</th>
                <th>Referencia</th>
                <th>Destinatarios</th>
                <th>Asunto</th>
                <th>Estado</th>
              </tr>
            </thead>
            <tbody>
              {logs.map((l) => (
                <tr key={l.id}>
                  <td>{formatDateTime(l.created_at)}</td>
                  <td>{PROCESS_LABELS[l.proceso] ?? l.proceso}</td>
                  <td className="mono">{l.referencia_codigo || '—'}</td>
                  <td>{l.destinatarios || '—'}</td>
                  <td>
                    <div>{l.asunto}</div>
                    {l.detalle_error && <div className="cell-sub">{l.detalle_error}</div>}
                  </td>
                  <td>
                    <span
                      className={`pill ${
                        l.estado === 'enviado'
                          ? 'ok'
                          : l.estado === 'error'
                            ? 'reject'
                            : 'alert'
                      } subtle`}
                    >
                      {l.estado === 'enviado'
                        ? 'Enviado'
                        : l.estado === 'error'
                          ? 'Error'
                          : 'Omitido'}
                    </span>
                  </td>
                </tr>
              ))}
              {logs.length === 0 && (
                <tr>
                  <td colSpan={6} className="empty">
                    Aún no se han registrado envíos automáticos.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
