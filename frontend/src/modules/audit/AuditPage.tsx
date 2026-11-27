import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { ApiError, apiGet, download } from '../../core/api';
import { ACTION_LABEL, actionIcon, fmtNum, type AuditEvent, type Trail } from '../../core/ops';
import { formatDateTime, type Case, type DocumentRecord } from '../../core/taxonomy';
import { Icon } from '../../components/Icon';

type Kind = 'todo' | 'documento' | 'tarea' | 'workflow' | 'acceso';

const KINDS: { key: Kind; label: string }[] = [
  { key: 'todo', label: 'Todo' },
  { key: 'documento', label: 'Documentos' },
  { key: 'tarea', label: 'Tareas' },
  { key: 'workflow', label: 'Workflow' },
  { key: 'acceso', label: 'Accesos y descargas' },
];

function matches(kind: Kind, e: AuditEvent): boolean {
  if (kind === 'todo') return true;
  if (kind === 'acceso')
    return ['caso.consultado', 'documento.visualizado', 'documento.descargado'].includes(e.accion);
  if (kind === 'workflow') return e.accion.startsWith('workflow.');
  if (kind === 'tarea') return e.accion.startsWith('tarea.');
  return e.accion.startsWith('documento.');
}

function tone(accion: string): string {
  if (accion.includes('rechaz') || accion.includes('eliminado') || accion.includes('fallido'))
    return 'reject';
  if (
    accion === 'documento.revisado' ||
    accion === 'tarea.completada' ||
    accion === 'workflow.finalizado'
  )
    return 'ok';
  if (accion.startsWith('workflow.') || accion.startsWith('tarea.')) return 'progress';
  if (
    accion.includes('consultado') ||
    accion.includes('visualizado') ||
    accion.includes('descargado')
  )
    return 'neutral';
  return 'total';
}

function errorText(err: unknown) {
  return err instanceof ApiError ? err.message : String(err);
}

export function AuditPage() {
  const [params, setParams] = useSearchParams();
  const casoId = params.get('caso') ?? '';
  const documentoId = params.get('documento') ?? '';
  const [cases, setCases] = useState<Case[]>([]);
  const [documents, setDocuments] = useState<DocumentRecord[]>([]);
  const [trail, setTrail] = useState<Trail | null>(null);
  const [recent, setRecent] = useState<AuditEvent[]>([]);
  const [kind, setKind] = useState<Kind>('todo');
  const [verify, setVerify] = useState<{ integra: boolean; eventos_verificados: number } | null>(
    null,
  );
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiGet<Case[]>('/cases')
      .then(setCases)
      .catch((e) => setError(errorText(e)));
  }, []);

  const load = useCallback(async () => {
    setError(null);
    try {
      if (documentoId) {
        setTrail(await apiGet<Trail>(`/audit/documents/${documentoId}/trail`));
      } else if (casoId) {
        setTrail(await apiGet<Trail>(`/audit/cases/${casoId}/trail`));
      } else {
        setTrail(null);
        setRecent(await apiGet<AuditEvent[]>('/audit/events?limit=100'));
      }
      if (casoId) setDocuments(await apiGet<DocumentRecord[]>(`/cases/${casoId}/documents`));
      else setDocuments([]);
    } catch (err) {
      setError(errorText(err));
    }
  }, [casoId, documentoId]);

  useEffect(() => {
    void load();
  }, [load]);

  const docNames = useMemo(
    () => Object.fromEntries(documents.map((d) => [d.id, d.nombre])),
    [documents],
  );
  const events = useMemo(() => {
    const list = trail ? [...trail.eventos].reverse() : recent;
    return list.filter((e) => matches(kind, e));
  }, [trail, recent, kind]);
  const selectedCase = cases.find((c) => c.id === casoId);

  async function runVerify() {
    try {
      setVerify(await apiGet('/audit/verify'));
    } catch (err) {
      setError(errorText(err));
    }
  }

  async function exportCsv() {
    try {
      const q = documentoId ? `?documento_id=${documentoId}` : casoId ? `?caso_id=${casoId}` : '';
      const blob = await download(`/audit/events.csv${q}`);
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = 'auditoria.csv';
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(errorText(err));
    }
  }

  return (
    <section>
      <header className="page-head">
        <div>
          <h2>Auditoría y trazabilidad</h2>
          <p className="sub">
            Quién consultó, cargó, revisó o aprobó cada expediente y documento, desde dónde y
            cuándo. La bitácora es inmutable y está encadenada por hash.
          </p>
        </div>
        <div className="hero-actions">
          <button onClick={() => void runVerify()}>
            <span className="btn-inline">
              <Icon name="shield-check" size={15} /> Verificar integridad
            </span>
          </button>
          <button onClick={() => void exportCsv()}>
            <span className="btn-inline">
              <Icon name="download" size={15} /> Exportar CSV
            </span>
          </button>
        </div>
      </header>

      {verify && (
        <div className={verify.integra ? 'notice' : 'error'}>
          {verify.integra
            ? `Cadena íntegra: ${fmtNum(verify.eventos_verificados)} eventos verificados sin alteraciones.`
            : 'La cadena de auditoría presenta alteraciones. Escale a seguridad de la información.'}
        </div>
      )}
      {error && <div className="error">{error}</div>}

      <div className="card filters-card">
        <div className="builder-row">
          <div>
            <label htmlFor="au-case">Expediente</label>
            <select
              id="au-case"
              value={casoId}
              onChange={(e) => setParams(e.target.value ? { caso: e.target.value } : {})}
            >
              <option value="">Actividad reciente del tenant</option>
              {cases.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.codigo} · {c.nombre}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="au-doc">Documento</label>
            <select
              id="au-doc"
              value={documentoId}
              disabled={!casoId}
              onChange={(e) =>
                setParams(
                  e.target.value ? { caso: casoId, documento: e.target.value } : { caso: casoId },
                )
              }
            >
              <option value="">Todo el expediente</option>
              {documents.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.nombre} · {d.categoria_nombre}
                </option>
              ))}
            </select>
          </div>
          <div>
            <span className="field-label">Tipo de evento</span>
            <div className="status-chips">
              {KINDS.map((k) => (
                <button
                  key={k.key}
                  type="button"
                  className={`status-chip${kind === k.key ? ' on' : ''}`}
                  onClick={() => setKind(k.key)}
                >
                  {k.label}
                </button>
              ))}
            </div>
          </div>
        </div>
      </div>

      <div className={trail ? 'audit-layout' : ''}>
        {trail && (
          <aside className="card">
            <h3 className="block-title">
              {documentoId ? 'Quién ha tocado el documento' : 'Quién ha trabajado el expediente'}
            </h3>
            {selectedCase && (
              <Link className="btn-link" to={`/cases/${selectedCase.id}`}>
                <span className="mono">{selectedCase.codigo}</span> · {selectedCase.nombre}
              </Link>
            )}
            <ul className="actors">
              {trail.actores.map((a) => (
                <li key={a.actor_id ?? 'sistema'} className="actor">
                  <span className="avatar">{a.actor_nombre.charAt(0).toUpperCase()}</span>
                  <div className="actor-body">
                    <span className="actor-name">
                      {a.actor_nombre}
                      {a.reviso && (
                        <span className="pill ok subtle">
                          <Icon name="circle-check" size={11} /> Revisó
                        </span>
                      )}
                    </span>
                    <span className="actor-meta">
                      {Object.entries(a.acciones)
                        .map(([k, n]) => `${ACTION_LABEL[k] ?? k}${n > 1 ? ` ×${n}` : ''}`)
                        .join(' · ')}
                    </span>
                    <span className="actor-meta">
                      {formatDateTime(a.primera_vez)} → {formatDateTime(a.ultima_vez)}
                    </span>
                  </div>
                </li>
              ))}
              {trail.actores.length === 0 && <li className="muted small">Sin actividad.</li>}
            </ul>
          </aside>
        )}

        <div className="card">
          <h3 className="block-title">
            {trail ? 'Línea de tiempo' : 'Actividad reciente'}{' '}
            <span className="muted small">· {fmtNum(events.length)} eventos</span>
          </h3>
          <ol className="timeline">
            {events.map((e) => (
              <li key={e.id} className={`tl-item tone-${tone(e.accion)}`}>
                <span className="tl-icon">
                  <Icon name={actionIcon(e.accion)} size={15} />
                </span>
                <div className="tl-body">
                  <div className="tl-head">
                    <strong>{ACTION_LABEL[e.accion] ?? e.accion}</strong>
                    <span className="tl-time">{formatDateTime(e.created_at)}</span>
                  </div>
                  <p className="tl-desc">{e.descripcion}</p>
                  <div className="tl-meta">
                    <span>
                      <Icon name="user" size={12} /> {e.actor_nombre || 'Sistema'}
                    </span>
                    {e.documento_id && docNames[e.documento_id] && (
                      <span>
                        <Icon name="file-text" size={12} /> {docNames[e.documento_id]}
                      </span>
                    )}
                    {!trail && e.caso_id && (
                      <button
                        type="button"
                        className="link-btn"
                        onClick={() => setParams({ caso: e.caso_id ?? '' })}
                      >
                        Ver expediente
                      </button>
                    )}
                    {e.ip && <span className="mono">IP {e.ip}</span>}
                    <span className="mono" title={`Hash ${e.hash}`}>
                      #{e.seq} · {e.hash.slice(0, 10)}…
                    </span>
                  </div>
                  {typeof e.detalles.comentario === 'string' && e.detalles.comentario && (
                    <p className="tl-comment">«{e.detalles.comentario}»</p>
                  )}
                </div>
              </li>
            ))}
            {events.length === 0 && <li className="empty">Sin eventos para este filtro.</li>}
          </ol>
        </div>
      </div>
    </section>
  );
}
