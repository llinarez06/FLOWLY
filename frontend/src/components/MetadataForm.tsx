import { useId } from 'react';
import { dictionaryOptions, type Dictionary } from '../core/dictionaries';
import type { FieldDefinition, TableColumn } from '../core/taxonomy';

type Props = {
  fields: FieldDefinition[];
  value: Record<string, unknown>;
  onChange: (next: Record<string, unknown>) => void;
  disabled?: boolean;
  emptyMessage?: string;
  dictionaries?: Dictionary[];
};

type ScalarProps = {
  type: TableColumn['type'];
  value: unknown;
  options?: string[] | undefined;
  disabled?: boolean | undefined;
  id?: string | undefined;
  onChange: (value: unknown) => void;
};

function ScalarInput({ type, value, options, disabled, id, onChange }: ScalarProps) {
  if (type === 'checkbox') {
    return (
      <input
        id={id}
        type="checkbox"
        checked={Boolean(value)}
        disabled={disabled}
        onChange={(e) => onChange(e.target.checked)}
      />
    );
  }
  if (type === 'dictionary') {
    return (
      <select
        id={id}
        value={typeof value === 'string' ? value : ''}
        disabled={disabled}
        onChange={(e) => onChange(e.target.value)}
      >
        <option value="">Selecciona…</option>
        {(options ?? []).map((option) => (
          <option key={option} value={option}>
            {option}
          </option>
        ))}
      </select>
    );
  }
  if (type === 'number') {
    return (
      <input
        id={id}
        type="number"
        step="any"
        value={value === null || value === undefined ? '' : String(value)}
        disabled={disabled}
        onChange={(e) => onChange(e.target.value === '' ? '' : Number(e.target.value))}
      />
    );
  }
  if (type === 'date') {
    return (
      <input
        id={id}
        type="date"
        value={typeof value === 'string' ? value.slice(0, 10) : ''}
        disabled={disabled}
        onChange={(e) => onChange(e.target.value)}
      />
    );
  }
  if (type === 'datetime') {
    return (
      <input
        id={id}
        type="datetime-local"
        value={typeof value === 'string' ? value.slice(0, 16) : ''}
        disabled={disabled}
        onChange={(e) => onChange(e.target.value)}
      />
    );
  }
  return (
    <input
      id={id}
      type="text"
      value={typeof value === 'string' ? value : value === null || value === undefined ? '' : String(value)}
      disabled={disabled}
      onChange={(e) => onChange(e.target.value)}
    />
  );
}

export function MetadataForm({
  fields,
  value,
  onChange,
  disabled,
  emptyMessage,
  dictionaries = [],
}: Props) {
  const uid = useId();
  if (fields.length === 0) {
    return (
      <p className="muted">
        {emptyMessage ?? 'Este formulario no tiene campos de metadata configurados.'}
      </p>
    );
  }

  const ordered = [...fields].sort((a, b) => (a.order ?? 0) - (b.order ?? 0));

  function setField(key: string, nextValue: unknown) {
    onChange({ ...value, [key]: nextValue });
  }

  function tableRows(fieldKey: string): Record<string, unknown>[] {
    const current = value[fieldKey];
    return Array.isArray(current) ? (current as Record<string, unknown>[]) : [];
  }

  function setRows(fieldKey: string, rows: Record<string, unknown>[]) {
    setField(fieldKey, rows);
  }

  return (
    <div className="meta-grid">
      {ordered.map((field) => (
        <div
          key={field.key}
          className={`meta-field${field.type === 'table' ? ' wide' : ''}`}
        >
          <label htmlFor={`meta-${uid}-${field.key}`}>
            {field.label}
            {field.required && <span className="req"> *</span>}
          </label>

          {field.type === 'table' ? (
            <div className="table-editor">
              <table className="data compact">
                <thead>
                  <tr>
                    {(field.columns ?? []).map((column) => (
                      <th key={column.key}>
                        {column.label}
                        {column.required && <span className="req"> *</span>}
                      </th>
                    ))}
                    <th />
                  </tr>
                </thead>
                <tbody>
                  {tableRows(field.key).map((row, rowIndex) => (
                    <tr key={`${field.key}-${rowIndex}`}>
                      {(field.columns ?? []).map((column) => (
                        <td key={column.key}>
                          <ScalarInput
                            type={column.type}
                            value={row[column.key]}
                            options={dictionaryOptions(column, dictionaries)}
                            disabled={disabled}
                            onChange={(cell) => {
                              const rows = [...tableRows(field.key)];
                              rows[rowIndex] = { ...rows[rowIndex], [column.key]: cell };
                              setRows(field.key, rows);
                            }}
                          />
                        </td>
                      ))}
                      <td className="row-actions">
                        <button
                          type="button"
                          className="ghost"
                          disabled={disabled}
                          title="Quitar fila"
                          onClick={() =>
                            setRows(
                              field.key,
                              tableRows(field.key).filter((_, i) => i !== rowIndex),
                            )
                          }
                        >
                          ×
                        </button>
                      </td>
                    </tr>
                  ))}
                  {tableRows(field.key).length === 0 && (
                    <tr>
                      <td colSpan={(field.columns ?? []).length + 1} className="empty">
                        Sin filas.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
              <button
                type="button"
                className="ghost"
                disabled={disabled}
                onClick={() => setRows(field.key, [...tableRows(field.key), {}])}
              >
                + Agregar fila
              </button>
            </div>
          ) : (
            <ScalarInput
              type={field.type}
              value={value[field.key]}
              options={dictionaryOptions(field, dictionaries)}
              disabled={disabled}
              id={`meta-${uid}-${field.key}`}
              onChange={(next) => setField(field.key, next)}
            />
          )}

          {field.help_text && <span className="help">{field.help_text}</span>}
        </div>
      ))}
    </div>
  );
}
