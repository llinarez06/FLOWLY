import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { ApiError, apiGet, apiPost } from '../../core/api';
import { toast } from '../../core/toast';
import { useAuth } from '../../core/auth';
import {
  PRIORITY_LABEL,
  PRIORITY_PILL,
  TASK_STATE_LABEL,
  TASK_TYPE_LABEL,
  relativeDue,
  type Assignees,
  type InboxSummary,
  type Priority,
  type Task,
  type WorkflowInstance,
} from '../../core/ops';
import { formatDateTime, type Case } from '../../core/taxonomy';
import { Icon, type IconName } from '../../components/Icon';
import { Modal } from '../../components/Modal';
import { AssigneePicker, type AssigneeValue } from '../../components/ops/AssigneePicker';
import { FlowPreview } from '../../components/ops/FlowPreview';

type Scope = 'bandeja' | 'mias' | 'cola' | 'creadas' | 'historial' | 'todas';

const SCOPES: { key: Scope; label: string }[] = [
  { key: 'bandeja', label: 'Mi bandeja' },
  { key: 'mias', label: 'Asignadas a mí' },
  { key: 'cola', label: 'Cola de mis roles' },
  { key: 'creadas', label: 'Creadas por mí' },
  { key: 'historial', label: 'Historial' },
  { key: 'todas', label: 'Todas' },
];

const TYPE_ICON: Record<Task['tipo'], IconName> = {
  revision_documento: 'eye',
  paso_workflow: 'workflow',
  manual: 'list-checks',
};

function errorText(err: unknown) {
  return err instanceof ApiError ? err.message : String(err);
}

export function TasksPage() {
  const me = useAuth((s) => s.me);
  const [scope, setScope] = useState<Scope>('bandeja');
  const [tasks, setTasks] = useState<Task[]>([]);
  const [summary, setSummary] = useState<InboxSummary | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [query, setQuery] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [list, sum] = await Promise.all([
        apiGet<Task[]>(`/tasks?alcance=${scope}`),
        apiGet<InboxSummary>('/tasks/summary'),
      ]);
      setTasks(list);
      setSummary(sum);
      setSelectedId((current) =>
        current && list.some((t) => t.id === current) ? current : (list[0]?.id ?? null),
      );
    } catch (err) {
      setTasks([]);
      setError(errorText(err));
    } finally {
      setLoading(false);
    }
  }, [scope]);

  useEffect(() => {
    void load();
  }, [load]);

  const visible = useMemo(() => {
    const term = query.trim().toLowerCase();
    if (!term) return tasks;
    return tasks.filter((t) =>
      [t.titulo, t.caso_codigo, t.caso_nombre, t.documento_nombre, t.asignado_usuario_nombre]
        .filter(Boolean)
        .some((v) => String(v).toLowerCase().includes(term)),
    );
  }, [tasks, query]);

  const selected = tasks.find((t) => t.id === selectedId) ?? null;

  const stats: {
    key: keyof InboxSummary;
    label: string;
    icon: IconName;
    tone: string;
    scope: Scope;
  }[] = [
    { key: 'mias', label: 'Asignadas a mí', icon: 'user-check', tone: 'total', scope: 'mias' },
    { key: 'cola', label: 'En cola de mis roles', icon: 'inbox', tone: 'progress', scope: 'cola' },
    { key: 'vencen_hoy', label: 'Vencen en 24 h', icon: 'clock', tone: 'alert', scope: 'bandeja' },
    {
      key: 'vencidas',
      label: 'Fuera de SLA',
      icon: 'triangle-alert',
      tone: 'reject',
      scope: 'bandeja',
    },
  ];

  return (
    <section>
      <header className="page-head">
        <div>
          <h2>Tareas y bandeja</h2>
          <p className="sub">
            Revisiones de documentos y pasos de workflow asignados a usted o a la cola de sus roles.
          </p>
        </div>
        <button className="primary" onClick={() => setCreating(true)}>
          <span className="btn-inline">
            <Icon name="plus" size={16} /> Nueva tarea
          </span>
        </button>
      </header>

      <div className="stat-row">
        {stats.map((s) => (
          <button
            key={s.key}
            type="button"
            className={`stat-tile tone-${s.tone}`}
            onClick={() => setScope(s.scope)}
          >
            <span className="icon-chip">
              <Icon name={s.icon} size={18} />
            </span>
            <span className="stat-value">{summary ? summary[s.key] : '—'}</span>
            <span className="stat-label">{s.label}</span>
          </button>
        ))}
      </div>

      <div className="toolbar">
        <div className="segmented scroll" role="tablist" aria-label="Alcance">
          {SCOPES.map((s) => (
            <button
              key={s.key}
              type="button"
              role="tab"
              aria-selected={scope === s.key}
              className={scope === s.key ? 'on' : ''}
              onClick={() => setScope(s.key)}
            >
              {s.label}
            </button>
          ))}
        </div>
        <label className="search-input" htmlFor="task-search">
          <Icon name="search" size={15} />
          <input
            id="task-search"
            placeholder="Buscar tarea, expediente o documento…"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </label>
      </div>

      {error && <div className="error">{error}</div>}

      <div className="inbox">
        <div className="inbox-list card">
          {loading && <p className="empty">Cargando…</p>}
          {!loading && visible.length === 0 && (
            <div className="empty-state">
              <span className="icon-chip tone-ok">
                <Icon name="circle-check" size={20} />
              </span>
              <strong>Bandeja al día</strong>
              <span className="muted small">No hay tareas en esta vista.</span>
            </div>
          )}
          {visible.map((t) => {
            const due = relativeDue(t.estado === 'completada' ? null : t.vence_en);
            return (
              <button
                key={t.id}
                type="button"
                className={`task-item prio-${t.prioridad}${t.id === selectedId ? ' selected' : ''}`}
                onClick={() => setSelectedId(t.id)}
              >
                <span className="task-type">
                  <Icon name={TYPE_ICON[t.tipo]} size={16} />
                </span>
                <span className="task-body">
                  <span className="task-title">{t.titulo}</span>
                  <span className="task-meta">
                    {t.asignado_usuario_nombre ??
                      (t.asignado_rol_nombre ? `Cola: ${t.asignado_rol_nombre}` : '—')}
                    {' · '}
                    {TASK_TYPE_LABEL[t.tipo]}
                  </span>
                </span>
                <span className="task-side">
                  {t.estado === 'completada' || t.estado === 'cancelada' ? (
                    <span className={`pill ${t.estado === 'completada' ? 'ok' : 'neutral'}`}>
                      <span className="dot" />
                      {TASK_STATE_LABEL[t.estado]}
                    </span>
                  ) : (
                    <span className={`due ${due.tone}`}>{due.text}</span>
                  )}
                  <span className={`pill ${PRIORITY_PILL[t.prioridad]} subtle`}>
                    {PRIORITY_LABEL[t.prioridad]}
                  </span>
                </span>
              </button>
            );
          })}
        </div>

        <div className="inbox-detail">
          {selected ? (
            <TaskDetail key={selected.id} task={selected} meId={me?.id ?? ''} onChanged={load} />
          ) : (
            <div className="card empty-state">
              <span className="icon-chip tone-neutral">
                <Icon name="inbox" size={20} />
              </span>
              <span className="muted">Seleccione una tarea para ver el detalle.</span>
            </div>
          )}
        </div>
      </div>

      {creating && (
        <NewTaskModal
          onClose={() => setCreating(false)}
          onDone={() => {
            setCreating(false);
            void load();
          }}
        />
      )}
    </section>
  );
}

function TaskDetail({
  task,
  meId,
  onChanged,
}: {
  task: Task;
  meId: string;
  onChanged: () => void;
}) {
  const [comment, setComment] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [instance, setInstance] = useState<WorkflowInstance | null>(null);
  const [reassigning, setReassigning] = useState(false);
  const open = task.estado === 'pendiente' || task.estado === 'en_progreso';
  const inQueue = open && !task.asignado_usuario_id && !!task.asignado_rol_id;
  const mineFromQueue = open && task.asignado_usuario_id === meId && !!task.asignado_rol_id;

  useEffect(() => {
    if (!task.instancia_id) return;
    apiGet<WorkflowInstance>(`/workflows/instances/${task.instancia_id}`)
      .then(setInstance)
      .catch(() => setInstance(null));
  }, [task.instancia_id]);

  async function run(fn: () => Promise<unknown>) {
    setBusy(true);
    setError(null);
    try {
      await fn();
      setComment('');
      toast.success('Acción registrada correctamente.');
      onChanged();
    } catch (err) {
      const msg = errorText(err);
      setError(msg);
      toast.error(msg, 'Error al actualizar tarea');
    } finally {
      setBusy(false);
    }
  }

  const due = relativeDue(open ? task.vence_en : null);
  const done = new Set(
    (instance?.tareas ?? []).filter((t) => t.estado === 'completada').map((t) => t.paso_key ?? ''),
  );

  return (
    <article className="card task-detail">
      <div className="detail-head">
        <span className={`pill ${PRIORITY_PILL[task.prioridad]}`}>
          <span className="dot" />
          Prioridad {PRIORITY_LABEL[task.prioridad].toLowerCase()}
        </span>
        <span
          className={`pill ${open ? 'progress' : task.estado === 'completada' ? 'ok' : 'neutral'}`}
        >
          <span className="dot" />
          {TASK_STATE_LABEL[task.estado]}
        </span>
      </div>
      <h3 className="detail-title">{task.titulo}</h3>
      <p className="muted small">{TASK_TYPE_LABEL[task.tipo]}</p>

      <dl className="detail-grid">
        <div>
          <dt>Responsable</dt>
          <dd>
            {task.asignado_usuario_nombre ?? '—'}
            {task.asignado_rol_nombre && (
              <span className="muted small"> · cola {task.asignado_rol_nombre}</span>
            )}
          </dd>
        </div>
        <div>
          <dt>Fecha límite</dt>
          <dd>
            {task.vence_en ? formatDateTime(task.vence_en) : 'Sin SLA'}
            {open && task.vence_en && <span className={`due ${due.tone}`}>{due.text}</span>}
          </dd>
        </div>
        <div>
          <dt>Expediente</dt>
          <dd>
            {task.caso_id ? (
              <Link className="btn-link" to={`/cases/${task.caso_id}`}>
                <span className="mono">{task.caso_codigo}</span> · {task.caso_nombre}
              </Link>
            ) : (
              '—'
            )}
          </dd>
        </div>
        <div>
          <dt>Documento</dt>
          <dd>{task.documento_nombre ?? '—'}</dd>
        </div>
      </dl>

      {task.descripcion && (
        <div className="instructions">
          <Icon name="message-square" size={15} />
          <p>{task.descripcion}</p>
        </div>
      )}

      {instance && (
        <div className="detail-section">
          <h4 className="section-title">
            Proceso: {instance.workflow_nombre}
            <span className={`pill ${instance.estado === 'en_curso' ? 'progress' : 'ok'} subtle`}>
              {instance.estado.replace('_', ' ')}
            </span>
          </h4>
          <FlowPreview
            steps={instance.pasos}
            start={instance.paso_inicial}
            current={instance.paso_actual}
            done={done}
          />
        </div>
      )}

      {open ? (
        <div className="detail-section">
          {inQueue && (
            <div className="callout">
              <Icon name="inbox" size={16} />
              <span>Esta tarea está en la cola del rol. Tómela para trabajarla en exclusiva.</span>
              <button
                className="primary"
                disabled={busy}
                onClick={() => void run(() => apiPost(`/tasks/${task.id}/claim`))}
              >
                Tomar tarea
              </button>
            </div>
          )}
          <label htmlFor="task-comment">Comentario</label>
          <textarea
            id="task-comment"
            rows={3}
            value={comment}
            placeholder="Observaciones de la revisión (obligatorio para rechazar o devolver)"
            onChange={(e) => setComment(e.target.value)}
          />
          <div className="actions-row">
            {task.acciones.map((a) => (
              <button
                key={a.key}
                className={
                  a.resultado === 'rechazado'
                    ? 'danger'
                    : a.resultado === 'aprobado' || a === task.acciones[0]
                      ? 'primary'
                      : ''
                }
                disabled={busy || (a.requiere_comentario && !comment.trim())}
                title={a.requiere_comentario ? 'Requiere comentario' : undefined}
                onClick={() =>
                  void run(() =>
                    apiPost(`/tasks/${task.id}/complete`, {
                      accion: a.key,
                      comentario: comment.trim() || null,
                    }),
                  )
                }
              >
                {a.etiqueta}
              </button>
            ))}
            <span className="spacer" />
            {mineFromQueue && (
              <button
                className="ghost"
                disabled={busy}
                onClick={() => void run(() => apiPost(`/tasks/${task.id}/release`))}
              >
                <Icon name="rotate-ccw" size={15} /> Devolver a la cola
              </button>
            )}
            <button className="ghost" disabled={busy} onClick={() => setReassigning(true)}>
              <Icon name="arrow-left-right" size={15} /> Reasignar
            </button>
          </div>
        </div>
      ) : (
        <div className="detail-section">
          <div className="callout neutral">
            <Icon name="circle-check" size={16} />
            <span>
              {task.completada_por_nombre ?? '—'} cerró la tarea con «{task.resultado ?? '—'}»
              {task.completada_at ? ` el ${formatDateTime(task.completada_at)}` : ''}.
              {task.comentario ? ` Comentario: ${task.comentario}` : ''}
            </span>
          </div>
        </div>
      )}

      {task.caso_id && (
        <Link className="btn-link" to={`/audit?caso=${task.caso_id}`}>
          <Icon name="fingerprint" size={14} /> Ver trazabilidad del expediente
        </Link>
      )}
      {error && <div className="error">{error}</div>}

      {reassigning && (
        <ReassignModal
          task={task}
          onClose={() => setReassigning(false)}
          onDone={() => {
            setReassigning(false);
            onChanged();
          }}
        />
      )}
    </article>
  );
}

function ReassignModal({
  task,
  onClose,
  onDone,
}: {
  task: Task;
  onClose: () => void;
  onDone: () => void;
}) {
  const [assignees, setAssignees] = useState<Assignees | null>(null);
  const [who, setWho] = useState<AssigneeValue>({ tipo: 'usuario', id: '' });
  const [motivo, setMotivo] = useState('');
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiGet<Assignees>('/tasks/assignees')
      .then(setAssignees)
      .catch((e) => setError(errorText(e)));
  }, []);

  async function submit() {
    if (!who.id) {
      setError('Seleccione el nuevo responsable.');
      return;
    }
    try {
      await apiPost(`/tasks/${task.id}/reassign`, {
        asignado_usuario_id: who.tipo === 'usuario' ? who.id : null,
        asignado_rol_id: who.tipo === 'rol' ? who.id : null,
        motivo: motivo.trim() || null,
      });
      toast.success('Tarea reasignada correctamente.');
      onDone();
    } catch (err) {
      const msg = errorText(err);
      setError(msg);
      toast.error(msg, 'Error al reasignar tarea');
    }
  }

  return (
    <Modal
      kicker="Reasignar tarea"
      title={task.titulo}
      onClose={onClose}
      footer={
        <>
          <button className="ghost" onClick={onClose}>
            Cancelar
          </button>
          <button className="primary" onClick={() => void submit()}>
            Reasignar
          </button>
        </>
      }
    >
      <div className="form-stack">
        <AssigneePicker assignees={assignees} value={who} onChange={setWho} idPrefix="reassign" />
        <div>
          <label htmlFor="reassign-why">Motivo</label>
          <input
            id="reassign-why"
            value={motivo}
            placeholder="Ej. Vacaciones del responsable"
            onChange={(e) => setMotivo(e.target.value)}
          />
        </div>
        {error && <div className="error">{error}</div>}
      </div>
    </Modal>
  );
}

function NewTaskModal({ onClose, onDone }: { onClose: () => void; onDone: () => void }) {
  const [assignees, setAssignees] = useState<Assignees | null>(null);
  const [cases, setCases] = useState<Case[]>([]);
  const [titulo, setTitulo] = useState('');
  const [descripcion, setDescripcion] = useState('');
  const [casoId, setCasoId] = useState('');
  const [who, setWho] = useState<AssigneeValue>({ tipo: 'usuario', id: '' });
  const [prioridad, setPrioridad] = useState<Priority>('media');
  const [vence, setVence] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    Promise.all([apiGet<Assignees>('/tasks/assignees'), apiGet<Case[]>('/cases?activa=true')])
      .then(([a, c]) => {
        setAssignees(a);
        setCases(c);
      })
      .catch((e) => setError(errorText(e)));
  }, []);

  async function submit() {
    if (titulo.trim().length < 3 || !who.id) {
      setError('Indique un título y el responsable.');
      return;
    }
    setSaving(true);
    try {
      await apiPost('/tasks', {
        titulo: titulo.trim(),
        descripcion: descripcion.trim() || null,
        caso_id: casoId || null,
        asignado_usuario_id: who.tipo === 'usuario' ? who.id : null,
        asignado_rol_id: who.tipo === 'rol' ? who.id : null,
        prioridad,
        vence_en: vence ? new Date(`${vence}T23:59:00`).toISOString() : null,
      });
      toast.success(`Tarea «${titulo.trim()}» creada correctamente.`);
      onDone();
    } catch (err) {
      const msg = errorText(err);
      setError(msg);
      toast.error(msg, 'Error al crear tarea');
    } finally {
      setSaving(false);
    }
  }

  return (
    <Modal
      kicker="Nueva tarea"
      title="Asignar trabajo"
      onClose={onClose}
      footer={
        <>
          <button className="ghost" onClick={onClose}>
            Cancelar
          </button>
          <button className="primary" disabled={saving} onClick={() => void submit()}>
            {saving ? 'Creando…' : 'Crear tarea'}
          </button>
        </>
      }
    >
      <div className="form-stack">
        <div>
          <label htmlFor="nt-title">Título</label>
          <input id="nt-title" value={titulo} onChange={(e) => setTitulo(e.target.value)} />
        </div>
        <div>
          <label htmlFor="nt-desc">Descripción</label>
          <textarea
            id="nt-desc"
            rows={3}
            value={descripcion}
            onChange={(e) => setDescripcion(e.target.value)}
          />
        </div>
        <div>
          <label htmlFor="nt-case">Expediente (opcional)</label>
          <select id="nt-case" value={casoId} onChange={(e) => setCasoId(e.target.value)}>
            <option value="">Sin expediente</option>
            {cases.map((c) => (
              <option key={c.id} value={c.id}>
                {c.codigo} · {c.nombre}
              </option>
            ))}
          </select>
        </div>
        <div>
          <label htmlFor="nt-assignee">Responsable</label>
          <AssigneePicker assignees={assignees} value={who} onChange={setWho} idPrefix="nt" />
        </div>
        <div className="form-row">
          <div>
            <label htmlFor="nt-prio">Prioridad</label>
            <select
              id="nt-prio"
              value={prioridad}
              onChange={(e) => setPrioridad(e.target.value as Priority)}
            >
              {(Object.keys(PRIORITY_LABEL) as Priority[]).map((p) => (
                <option key={p} value={p}>
                  {PRIORITY_LABEL[p]}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="nt-due">Fecha límite</label>
            <input
              id="nt-due"
              type="date"
              value={vence}
              onChange={(e) => setVence(e.target.value)}
            />
          </div>
        </div>
        {error && <div className="error">{error}</div>}
      </div>
    </Modal>
  );
}
