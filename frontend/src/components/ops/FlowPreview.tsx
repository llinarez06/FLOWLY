import type { WorkflowStep } from '../../core/ops';
import { Icon } from '../Icon';

const TYPE_ICON = { revision: 'eye', aprobacion: 'circle-check', tarea: 'list-checks' } as const;

function assignmentLabel(step: WorkflowStep, names?: Record<string, string>): string {
  const a = step.asignacion;
  if (a.tipo === 'iniciador') return 'Quien inicia';
  const name = (a.id ? names?.[a.id] : undefined) ?? a.nombre;
  return a.tipo === 'rol' ? `Cola: ${name ?? 'rol'}` : (name ?? 'Usuario');
}

/**
 * Vista del proceso como carril de pasos. El paso actual se resalta y los
 * completados se marcan; cada acción muestra a dónde lleva.
 */
export function FlowPreview({
  steps,
  start,
  current,
  done,
  names,
}: {
  steps: WorkflowStep[];
  start: string;
  current?: string | null;
  done?: Set<string>;
  names?: Record<string, string>;
}) {
  const ordered = [...steps].sort((a, b) => (a.key === start ? -1 : b.key === start ? 1 : 0));
  const nameOf = (key: string) =>
    key === '__fin__' ? 'Fin' : (steps.find((s) => s.key === key)?.nombre ?? key);

  return (
    <ol className="flow">
      <li className="flow-node terminal">
        <span className="flow-dot">
          <Icon name="play" size={12} />
        </span>
        <span className="flow-title">Inicio</span>
      </li>
      {ordered.map((step) => {
        const state = current === step.key ? 'current' : done?.has(step.key) ? 'done' : 'idle';
        return (
          <li key={step.key} className={`flow-node ${state}`}>
            <span className="flow-dot">
              <Icon name={state === 'done' ? 'check' : TYPE_ICON[step.tipo]} size={14} />
            </span>
            <div className="flow-card">
              <span className="flow-title">{step.nombre}</span>
              <span className="flow-meta">
                {assignmentLabel(step, names)}
                {step.sla_horas ? ` · SLA ${step.sla_horas} h` : ''}
              </span>
              <span className="flow-actions">
                {step.acciones.map((a) => (
                  <span
                    key={a.key}
                    className={`flow-action${a.resultado ? ` ${a.resultado}` : ''}`}
                  >
                    {a.etiqueta} → {nameOf(a.destino)}
                  </span>
                ))}
              </span>
            </div>
          </li>
        );
      })}
      <li className="flow-node terminal end">
        <span className="flow-dot">
          <Icon name="check" size={12} />
        </span>
        <span className="flow-title">Fin</span>
      </li>
    </ol>
  );
}
