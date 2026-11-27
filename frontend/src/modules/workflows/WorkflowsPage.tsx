import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { ApiError, apiGet, apiPost, apiPut } from '../../core/api';
import { toast } from '../../core/toast';
import {
  PRIORITY_LABEL,
  slugKey,
  type Assignees,
  type Priority,
  type StepAction,
  type Workflow,
  type WorkflowInstance,
  type WorkflowStep,
} from '../../core/ops';
import { formatDateTime, type CaseDefinition } from '../../core/taxonomy';
import { Icon, type IconName } from '../../components/Icon';
import { FlowPreview } from '../../components/ops/FlowPreview';

type Draft = {
  id: string | null;
  nombre: string;
  descripcion: string;
  definicion_caso_id: string;
  paso_inicial: string;
  activo: boolean;
  pasos: WorkflowStep[];
};

const FIN = '__fin__';
const GUIDE_KEY = 'flowly.workflows.guide';

const GUIDE_STEPS: { icon: IconName; title: string; body: string }[] = [
  {
    icon: 'sliders-horizontal',
    title: '1. Defina el flujo y el inicio',
    body: 'Asigne un nombre, elija a qué tipo de expediente aplica y seleccione el paso inicial del proceso.',
  },
  {
    icon: 'user-check',
    title: '2. Asigne responsables y SLA',
    body: 'En cada paso indique si la tarea va a la cola de un rol, a un usuario o a quien inicia, con su plazo en horas.',
  },
  {
    icon: 'arrow-left-right',
    title: '3. Conecte las acciones entre pasos',
    body: 'En «Acciones disponibles» defina si cada botón lleva a otro paso (→ Paso 2) o termina (→ Fin del proceso). Todo paso debe recibir al menos una flecha.',
  },
  {
    icon: 'play',
    title: '4. Guarde e inicie en expedientes',
    body: 'Al guardar se genera una nueva versión sin alterar procesos en curso. Los flujos activos se inician desde un caso y llegan a Tareas y bandeja.',
  },
];

export function appendConnectedStep(pasos: WorkflowStep[]): WorkflowStep[] {
  const taken = new Set(pasos.map((p) => p.key));
  let n = pasos.length + 1;
  while (taken.has(`paso_${n}`)) n += 1;
  const added = newStep(n);
  if (pasos.length === 0) return [added];

  const lastIdx = pasos.length - 1;
  const prev = pasos[lastIdx]!;
  let linkIdx = prev.acciones.findIndex(
    (a) => a.destino === FIN && a.resultado !== 'rechazado',
  );
  if (linkIdx === -1) {
    linkIdx = prev.acciones.findIndex((a) => a.destino === FIN);
  }

  if (linkIdx === -1) return [...pasos, added];

  const updatedPrev: WorkflowStep = {
    ...prev,
    acciones: prev.acciones.map((a, idx) =>
      idx === linkIdx
        ? {
            ...a,
            destino: added.key,
            resultado: a.resultado === 'aprobado' ? null : a.resultado,
          }
        : a,
    ),
  };
  return [...pasos.slice(0, lastIdx), updatedPrev, added];
}

export function findUnreachableSteps(pasos: WorkflowStep[], startKey: string): Set<string> {
  const graph = new Map(pasos.map((p) => [p.key, p.acciones.map((a) => a.destino)]));
  const seen = new Set<string>();
  const queue = [startKey];
  while (queue.length > 0) {
    const node = queue.shift()!;
    if (node === FIN || seen.has(node)) continue;
    const next = graph.get(node);
    if (!next) continue;
    seen.add(node);
    queue.push(...next);
  }
  return new Set(pasos.map((p) => p.key).filter((k) => !seen.has(k)));
}

function newStep(index: number): WorkflowStep {
  return {
    key: `paso_${index}`,
    nombre: `Paso ${index}`,
    tipo: 'revision',
    asignacion: { tipo: 'iniciador', id: null },
    sla_horas: 24,
    prioridad: 'media',
    instrucciones: null,
    acciones: [
      {
        key: 'aprobar',
        etiqueta: 'Aprobar',
        destino: FIN,
        resultado: 'aprobado',
        requiere_comentario: false,
      },
      {
        key: 'rechazar',
        etiqueta: 'Rechazar',
        destino: FIN,
        resultado: 'rechazado',
        requiere_comentario: true,
      },
    ],
  };
}

function emptyDraft(): Draft {
  const first = newStep(1);
  return {
    id: null,
    nombre: '',
    descripcion: '',
    definicion_caso_id: '',
    paso_inicial: first.key,
    activo: true,
    pasos: [first],
  };
}

function toDraft(w: Workflow): Draft {
  return {
    id: w.id,
    nombre: w.nombre,
    descripcion: w.descripcion ?? '',
    definicion_caso_id: w.definicion_caso_id ?? '',
    paso_inicial: w.paso_inicial,
    activo: w.activo,
    pasos: structuredClone(w.pasos),
  };
}

export function WorkflowsPage() {
  const [tab, setTab] = useState<'disenador' | 'procesos'>('disenador');
  const [workflows, setWorkflows] = useState<Workflow[]>([]);
  const [definitions, setDefinitions] = useState<CaseDefinition[]>([]);
  const [assignees, setAssignees] = useState<Assignees | null>(null);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [instances, setInstances] = useState<WorkflowInstance[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [showGuide, setShowGuide] = useState(() => {
    if (typeof window === 'undefined') return true;
    try {
      return window.localStorage.getItem(GUIDE_KEY) !== '0';
    } catch {
      return true;
    }
  });

  function toggleGuide() {
    setShowGuide((open) => {
      const next = !open;
      try {
        window.localStorage.setItem(GUIDE_KEY, next ? '1' : '0');
      } catch {
        // almacenamiento no disponible
      }
      return next;
    });
  }

  const load = useCallback(async () => {
    try {
      const [wf, defs, people, inst] = await Promise.all([
        apiGet<Workflow[]>('/workflows'),
        apiGet<CaseDefinition[]>('/case-definitions'),
        apiGet<Assignees>('/tasks/assignees'),
        apiGet<WorkflowInstance[]>('/workflows/instances'),
      ]);
      setWorkflows(wf);
      setDefinitions(defs);
      setAssignees(people);
      setInstances(inst);
      setDraft((current) => current ?? (wf[0] ? toDraft(wf[0]) : emptyDraft()));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err));
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const names = useMemo(() => {
    const map: Record<string, string> = {};
    assignees?.usuarios.forEach((u) => (map[u.id] = u.nombre));
    assignees?.roles.forEach((r) => (map[r.id] = r.nombre));
    return map;
  }, [assignees]);

  function patch(update: Partial<Draft>) {
    setDraft((d) => (d ? { ...d, ...update } : d));
  }

  function patchStep(index: number, update: Partial<WorkflowStep>) {
    setDraft((d) => {
      if (!d) return d;
      const pasos = d.pasos.map((p, i) => (i === index ? { ...p, ...update } : p));
      return { ...d, pasos };
    });
  }

  function renameStep(index: number, nombre: string) {
    setDraft((d) => {
      if (!d) return d;
      const old = d.pasos[index]!;
      const taken = new Set(d.pasos.filter((_, i) => i !== index).map((p) => p.key));
      let key = slugKey(nombre);
      let n = 2;
      while (taken.has(key)) key = `${slugKey(nombre)}_${n++}`;
      const pasos = d.pasos.map((p, i) => {
        const base = i === index ? { ...p, nombre, key } : p;
        return {
          ...base,
          acciones: base.acciones.map((a) => (a.destino === old.key ? { ...a, destino: key } : a)),
        };
      });
      return { ...d, pasos, paso_inicial: d.paso_inicial === old.key ? key : d.paso_inicial };
    });
  }

  function patchAction(stepIndex: number, actionIndex: number, update: Partial<StepAction>) {
    const step = draft?.pasos[stepIndex];
    if (!step) return;
    const acciones = step.acciones.map((a, i) => {
      if (i !== actionIndex) return a;
      const next = { ...a, ...update };
      if (update.etiqueta !== undefined) next.key = slugKey(update.etiqueta);
      return next;
    });
    patchStep(stepIndex, { acciones });
  }

  const unreachable = useMemo(
    () => (draft ? findUnreachableSteps(draft.pasos, draft.paso_inicial) : new Set<string>()),
    [draft],
  );

  function addStep() {
    setError(null);
    setDraft((d) => (d ? { ...d, pasos: appendConnectedStep(d.pasos) } : d));
  }

  function removeStep(index: number) {
    setDraft((d) => {
      if (!d || d.pasos.length <= 1) return d;
      const removed = d.pasos[index]!.key;
      const pasos = d.pasos
        .filter((_, i) => i !== index)
        .map((p) => ({
          ...p,
          acciones: p.acciones.map((a) => (a.destino === removed ? { ...a, destino: FIN } : a)),
        }));
      return {
        ...d,
        pasos,
        paso_inicial: d.paso_inicial === removed ? pasos[0]!.key : d.paso_inicial,
      };
    });
  }

  async function save() {
    if (!draft) return;
    setSaving(true);
    setError(null);
    setNotice(null);
    const payload = {
      nombre: draft.nombre.trim(),
      descripcion: draft.descripcion.trim() || null,
      definicion_caso_id: draft.definicion_caso_id || null,
      paso_inicial: draft.paso_inicial,
      activo: draft.activo,
      pasos: draft.pasos.map((p) => ({
        ...p,
        instrucciones: p.instrucciones?.trim() || null,
        sla_horas: p.sla_horas || null,
        asignacion: {
          tipo: p.asignacion.tipo,
          id: p.asignacion.tipo === 'iniciador' ? null : p.asignacion.id,
        },
      })),
    };
    try {
      const saved = draft.id
        ? await apiPut<Workflow>(`/workflows/${draft.id}`, payload)
        : await apiPost<Workflow>('/workflows', payload);
      setDraft(toDraft(saved));
      const msg = `Workflow «${saved.nombre}» guardado correctamente (versión ${saved.version}). Los procesos en curso conservan su versión.`;
      setNotice(msg);
      toast.success(msg);
      const wf = await apiGet<Workflow[]>('/workflows');
      setWorkflows(wf);
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : String(err);
      setError(msg);
      toast.error(msg, 'Error al guardar workflow');
    } finally {
      setSaving(false);
    }
  }

  return (
    <section>
      <header className="page-head">
        <div>
          <h2>Workflows</h2>
          <p className="sub">
            Diseñe procesos tipo BPM: cada paso se asigna a un rol o usuario y aparece en su
            bandeja.
          </p>
        </div>
        <div className="segmented" role="tablist">
          <button
            type="button"
            className={tab === 'disenador' ? 'on' : ''}
            onClick={() => setTab('disenador')}
          >
            Diseñador
          </button>
          <button
            type="button"
            className={tab === 'procesos' ? 'on' : ''}
            onClick={() => setTab('procesos')}
          >
            Procesos ({instances.filter((i) => i.estado === 'en_curso').length} en curso)
          </button>
        </div>
      </header>

      {error && <div className="error">{error}</div>}
      {notice && <div className="notice">{notice}</div>}

      {tab === 'procesos' ? (
        <div className="card table-card">
          <div className="table-scroll">
            <table className="data">
              <thead>
                <tr>
                  <th>Proceso</th>
                  <th>Expediente</th>
                  <th>Paso actual</th>
                  <th>Estado</th>
                  <th>Iniciado</th>
                </tr>
              </thead>
              <tbody>
                {instances.map((i) => (
                  <tr key={i.id}>
                    <td>
                      <div className="cell-main">{i.workflow_nombre}</div>
                      <div className="cell-sub">{i.documento_nombre ?? 'Todo el expediente'}</div>
                    </td>
                    <td>
                      <Link className="btn-link" to={`/cases/${i.caso_id}`}>
                        <span className="mono">{i.caso_codigo}</span> · {i.caso_nombre}
                      </Link>
                    </td>
                    <td>{i.paso_actual_nombre ?? '—'}</td>
                    <td>
                      <span
                        className={`pill ${i.estado === 'en_curso' ? 'progress' : i.estado === 'completado' ? 'ok' : 'neutral'}`}
                      >
                        <span className="dot" />
                        {i.estado === 'en_curso'
                          ? 'En curso'
                          : i.estado === 'completado'
                            ? 'Completado'
                            : 'Cancelado'}
                      </span>
                    </td>
                    <td>{formatDateTime(i.created_at)}</td>
                  </tr>
                ))}
                {instances.length === 0 && (
                  <tr>
                    <td colSpan={5} className="empty">
                      Aún no hay procesos. Inícielos desde el detalle de un expediente.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      ) : (
        <>
          <section className={`card wf-guide${showGuide ? '' : ' compact'}`} aria-label="Cómo funciona">
            <div className="wf-guide-head">
              <div className="wf-guide-title">
                <span className="icon-chip tone-total">
                  <Icon name="workflow" size={16} />
                </span>
                <div>
                  <h3>¿Cómo funciona este módulo?</h3>
                  <p className="card-sub">
                    Guía rápida para diseñar, conectar y activar un workflow sin pasos sueltos.
                  </p>
                </div>
              </div>
              <button
                type="button"
                className="ghost btn-inline"
                onClick={toggleGuide}
                aria-expanded={showGuide}
              >
                {showGuide ? 'Ocultar guía' : 'Ver cómo funciona'}
                <Icon name={showGuide ? 'chevron-up' : 'chevron-down'} size={15} />
              </button>
            </div>
            {showGuide && (
              <>
                <ol className="wf-guide-grid">
                  {GUIDE_STEPS.map((g) => (
                    <li key={g.title} className="wf-guide-step">
                      <span className="wf-guide-ico">
                        <Icon name={g.icon} size={15} />
                      </span>
                      <strong>{g.title}</strong>
                      <p>{g.body}</p>
                    </li>
                  ))}
                </ol>
                <p className="wf-guide-tip">
                  <Icon name="sparkles" size={14} />
                  <span>
                    <strong>Consejo:</strong> al pulsar <strong>+ Agregar paso</strong>, la acción
                    principal del paso anterior se enlaza automáticamente con el nuevo paso. Puede
                    comprobar todas las flechas en <strong>Vista del proceso</strong> antes de
                    guardar.
                  </span>
                </p>
              </>
            )}
          </section>

          <div className="split">
          <aside className="card definition-list">
            <h3 className="block-title">Workflows del tenant</h3>
            <ul className="role-list">
              {workflows.map((w) => (
                <li key={w.id}>
                  <button
                    className={draft?.id === w.id ? 'selected' : ''}
                    onClick={() => setDraft(toDraft(w))}
                  >
                    <Icon name="workflow" size={16} />
                    <span className="definition-name">{w.nombre}</span>
                    <span className="badge-count">v{w.version}</span>
                  </button>
                </li>
              ))}
            </ul>
            <button className="ghost block" onClick={() => setDraft(emptyDraft())}>
              <Icon name="plus" size={15} /> Nuevo workflow
            </button>
          </aside>

          {draft && (
            <div className="stack">
              <div className="card">
                <div className="form-row three">
                  <div>
                    <label htmlFor="wf-name">Nombre</label>
                    <input
                      id="wf-name"
                      value={draft.nombre}
                      placeholder="Ej. Validación de proveedor"
                      onChange={(e) => patch({ nombre: e.target.value })}
                    />
                  </div>
                  <div>
                    <label htmlFor="wf-def">Aplica a</label>
                    <select
                      id="wf-def"
                      value={draft.definicion_caso_id}
                      onChange={(e) => patch({ definicion_caso_id: e.target.value })}
                    >
                      <option value="">Cualquier expediente</option>
                      {definitions.map((d) => (
                        <option key={d.id} value={d.id}>
                          {d.nombre}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label htmlFor="wf-start">Paso inicial</label>
                    <select
                      id="wf-start"
                      value={draft.paso_inicial}
                      onChange={(e) => patch({ paso_inicial: e.target.value })}
                    >
                      {draft.pasos.map((p) => (
                        <option key={p.key} value={p.key}>
                          {p.nombre}
                        </option>
                      ))}
                    </select>
                  </div>
                </div>
                <div style={{ marginTop: '0.9rem' }}>
                  <label htmlFor="wf-desc">Descripción</label>
                  <textarea
                    id="wf-desc"
                    rows={2}
                    value={draft.descripcion}
                    onChange={(e) => patch({ descripcion: e.target.value })}
                  />
                </div>
                <label className="inline-check" style={{ marginTop: '0.75rem' }}>
                  <input
                    type="checkbox"
                    checked={draft.activo}
                    onChange={(e) => patch({ activo: e.target.checked })}
                  />{' '}
                  Activo (disponible para iniciar procesos)
                </label>
              </div>

              <div className="card">
                <h3 className="block-title">Vista del proceso</h3>
                <FlowPreview steps={draft.pasos} start={draft.paso_inicial} names={names} />
              </div>

              {draft.pasos.map((step, index) => (
                <div
                  className={`card step-card${unreachable.has(step.key) ? ' unreachable' : ''}`}
                  key={index}
                >
                  <div className="step-head">
                    <span className="field-index">{index + 1}</span>
                    <input
                      className="step-name"
                      aria-label="Nombre del paso"
                      value={step.nombre}
                      onChange={(e) => renameStep(index, e.target.value)}
                    />
                    <span className="mono muted small">{step.key}</span>
                    <button
                      className="ghost danger-text"
                      disabled={draft.pasos.length <= 1}
                      onClick={() => removeStep(index)}
                      aria-label="Eliminar paso"
                    >
                      <Icon name="trash-2" size={15} />
                    </button>
                  </div>
                  {unreachable.has(step.key) && (
                    <p className="step-warn">
                      <Icon name="triangle-alert" size={14} />
                      <span>
                        Paso sin conexión desde el inicio: en un paso anterior, seleccione{' '}
                        <strong>→ {step.nombre}</strong> en el destino de una acción.
                      </span>
                    </p>
                  )}
                  <div className="form-row four">
                    <div>
                      <label htmlFor={`st-type-${index}`}>Tipo</label>
                      <select
                        id={`st-type-${index}`}
                        value={step.tipo}
                        onChange={(e) =>
                          patchStep(index, { tipo: e.target.value as WorkflowStep['tipo'] })
                        }
                      >
                        <option value="revision">Revisión</option>
                        <option value="aprobacion">Aprobación</option>
                        <option value="tarea">Tarea</option>
                      </select>
                    </div>
                    <div>
                      <label htmlFor={`st-who-${index}`}>Asignado a</label>
                      <select
                        id={`st-who-${index}`}
                        value={step.asignacion.tipo}
                        onChange={(e) =>
                          patchStep(index, {
                            asignacion: {
                              tipo: e.target.value as WorkflowStep['asignacion']['tipo'],
                              id: null,
                            },
                          })
                        }
                      >
                        <option value="rol">Cola de un rol</option>
                        <option value="usuario">Usuario</option>
                        <option value="iniciador">Quien inicia el proceso</option>
                      </select>
                    </div>
                    <div>
                      <label htmlFor={`st-actor-${index}`}>Responsable</label>
                      {step.asignacion.tipo === 'iniciador' ? (
                        <input id={`st-actor-${index}`} value="Automático" disabled />
                      ) : (
                        <select
                          id={`st-actor-${index}`}
                          value={step.asignacion.id ?? ''}
                          onChange={(e) =>
                            patchStep(index, {
                              asignacion: { ...step.asignacion, id: e.target.value || null },
                            })
                          }
                        >
                          <option value="">Seleccione…</option>
                          {(step.asignacion.tipo === 'rol'
                            ? assignees?.roles
                            : assignees?.usuarios
                          )?.map((o) => (
                            <option key={o.id} value={o.id}>
                              {o.nombre}
                            </option>
                          ))}
                        </select>
                      )}
                    </div>
                    <div className="form-row">
                      <div>
                        <label htmlFor={`st-sla-${index}`}>SLA (h)</label>
                        <input
                          id={`st-sla-${index}`}
                          type="number"
                          min={1}
                          value={step.sla_horas ?? ''}
                          onChange={(e) =>
                            patchStep(index, {
                              sla_horas: e.target.value ? Number(e.target.value) : null,
                            })
                          }
                        />
                      </div>
                      <div>
                        <label htmlFor={`st-prio-${index}`}>Prioridad</label>
                        <select
                          id={`st-prio-${index}`}
                          value={step.prioridad}
                          onChange={(e) =>
                            patchStep(index, { prioridad: e.target.value as Priority })
                          }
                        >
                          {(Object.keys(PRIORITY_LABEL) as Priority[]).map((p) => (
                            <option key={p} value={p}>
                              {PRIORITY_LABEL[p]}
                            </option>
                          ))}
                        </select>
                      </div>
                    </div>
                  </div>
                  <div style={{ marginTop: '0.75rem' }}>
                    <label htmlFor={`st-ins-${index}`}>Instrucciones para el responsable</label>
                    <input
                      id={`st-ins-${index}`}
                      value={step.instrucciones ?? ''}
                      onChange={(e) => patchStep(index, { instrucciones: e.target.value })}
                    />
                  </div>

                  <div className="columns-editor">
                    <div className="columns-head">
                      <span>Acciones disponibles</span>
                      <button
                        className="ghost"
                        onClick={() =>
                          patchStep(index, {
                            acciones: [
                              ...step.acciones,
                              {
                                key: `accion_${step.acciones.length + 1}`,
                                etiqueta: `Acción ${step.acciones.length + 1}`,
                                destino: FIN,
                                resultado: null,
                                requiere_comentario: false,
                              },
                            ],
                          })
                        }
                      >
                        <Icon name="plus" size={14} /> Acción
                      </button>
                    </div>
                    <div className="action-head" aria-hidden="true">
                      <span>Acción</span>
                      <span>Siguiente paso</span>
                      <span>Estado del documento</span>
                    </div>
                    {step.acciones.map((action, ai) => (
                      <div className="action-row" key={ai}>
                        <input
                          aria-label="Etiqueta"
                          value={action.etiqueta}
                          onChange={(e) => patchAction(index, ai, { etiqueta: e.target.value })}
                        />
                        <select
                          aria-label="Lleva a"
                          value={action.destino}
                          onChange={(e) => patchAction(index, ai, { destino: e.target.value })}
                        >
                          {draft.pasos.map((p) => (
                            <option key={p.key} value={p.key}>
                              → {p.nombre}
                            </option>
                          ))}
                          <option value={FIN}>→ Fin del proceso</option>
                        </select>
                        <select
                          aria-label="Resultado sobre el documento"
                          value={action.resultado ?? ''}
                          onChange={(e) =>
                            patchAction(index, ai, {
                              resultado: (e.target.value || null) as StepAction['resultado'],
                            })
                          }
                        >
                          <option value="">Documento: sin cambio</option>
                          <option value="aprobado">Documento → aprobado</option>
                          <option value="rechazado">Documento → rechazado</option>
                        </select>
                        <label className="inline-check">
                          <input
                            type="checkbox"
                            checked={action.requiere_comentario}
                            onChange={(e) =>
                              patchAction(index, ai, { requiere_comentario: e.target.checked })
                            }
                          />{' '}
                          Comentario obligatorio
                        </label>
                        <button
                          className="ghost danger-text"
                          aria-label="Quitar acción"
                          disabled={step.acciones.length <= 1}
                          onClick={() =>
                            patchStep(index, {
                              acciones: step.acciones.filter((_, i) => i !== ai),
                            })
                          }
                        >
                          <Icon name="x" size={14} />
                        </button>
                      </div>
                    ))}
                  </div>
                </div>
              ))}

              <div className="actions-row sticky-actions">
                <button className="ghost" onClick={addStep}>
                  <Icon name="plus" size={15} /> Agregar paso
                </button>
                <span className="spacer" />
                <button className="primary" disabled={saving} onClick={() => void save()}>
                  <span className="btn-inline">
                    <Icon name="save" size={15} /> {saving ? 'Guardando…' : 'Guardar workflow'}
                  </span>
                </button>
              </div>
            </div>
          )}
          </div>
        </>
      )}
    </section>
  );
}
