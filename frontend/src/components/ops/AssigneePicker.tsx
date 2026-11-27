import type { Assignees } from '../../core/ops';

export type AssigneeValue = { tipo: 'usuario' | 'rol'; id: string };

/** Selector de responsable: un usuario concreto o la cola de un rol. */
export function AssigneePicker({
  assignees,
  value,
  onChange,
  idPrefix,
}: {
  assignees: Assignees | null;
  value: AssigneeValue;
  onChange: (value: AssigneeValue) => void;
  idPrefix: string;
}) {
  const options = value.tipo === 'usuario' ? assignees?.usuarios : assignees?.roles;
  return (
    <div className="assignee-picker">
      <div className="segmented small" role="tablist" aria-label="Tipo de responsable">
        {(['usuario', 'rol'] as const).map((tipo) => (
          <button
            key={tipo}
            type="button"
            role="tab"
            aria-selected={value.tipo === tipo}
            className={value.tipo === tipo ? 'on' : ''}
            onClick={() => onChange({ tipo, id: '' })}
          >
            {tipo === 'usuario' ? 'Usuario' : 'Cola de un rol'}
          </button>
        ))}
      </div>
      <select
        id={`${idPrefix}-assignee`}
        value={value.id}
        onChange={(e) => onChange({ ...value, id: e.target.value })}
      >
        <option value="">
          {value.tipo === 'usuario' ? 'Seleccione un usuario…' : 'Seleccione un rol…'}
        </option>
        {(options ?? []).map((o) => (
          <option key={o.id} value={o.id}>
            {o.nombre}
            {o.email ? ` · ${o.email}` : ''}
          </option>
        ))}
      </select>
      <p className="help">
        {value.tipo === 'rol'
          ? 'La tarea entra a la cola del rol: cualquier miembro puede tomarla.'
          : 'La tarea llega directamente a la bandeja del usuario.'}
      </p>
    </div>
  );
}
