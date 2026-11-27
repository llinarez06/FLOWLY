import { useId, useRef } from 'react';
import { type Dictionary } from '../core/dictionaries';
import {
  FIELD_TYPE_LABELS,
  slugify,
  type FieldDefinition,
  type FieldType,
  type TableColumn,
  type TableColumnType,
} from '../core/taxonomy';

type Props = {
  fields: FieldDefinition[];
  onChange: (fields: FieldDefinition[]) => void;
  disabled?: boolean;
  hint?: string;
  dictionaries?: Dictionary[];
};

const COLUMN_TYPES: TableColumnType[] = [
  'text',
  'number',
  'date',
  'datetime',
  'dictionary',
  'checkbox',
];

const COLUMN_TYPE_LABELS: Record<TableColumnType, string> = {
  text: 'Texto',
  number: 'Numérico',
  date: 'Fecha',
  datetime: 'Fecha y hora',
  dictionary: 'Diccionario',
  checkbox: 'Checkbox',
};

function newColumn(index: number): TableColumn {
  return {
    key: `columna_${index + 1}`,
    label: `Columna ${index + 1}`,
    type: 'text',
    required: false,
    options: [],
    dictionary_id: null,
  };
}

export function FieldBuilder({ fields, onChange, disabled, hint, dictionaries = [] }: Props) {
  const uid = useId();
  // Identificadores estables por fila: la clave interna cambia mientras se escribe el
  // nombre, así que no puede usarse como `key` de React (se remontaba el campo y se
  // perdía el foco en cada letra).
  const rowIds = useRef<string[]>([]);
  const rowSeq = useRef(0);
  while (rowIds.current.length < fields.length) {
    rowSeq.current += 1;
    rowIds.current.push(`fila-${rowSeq.current}`);
  }
  if (rowIds.current.length > fields.length) rowIds.current.length = fields.length;

  function findDictionary(dictionaryId: string | null | undefined) {
    return dictionaryId
      ? (dictionaries.find((dictionary) => dictionary.id === dictionaryId) ?? null)
      : null;
  }

  function update(index: number, patch: Partial<FieldDefinition>) {
    onChange(fields.map((field, i) => (i === index ? { ...field, ...patch } : field)));
  }

  function updateColumn(fieldIndex: number, columnIndex: number, patch: Partial<TableColumn>) {
    const field = fields[fieldIndex];
    const columns = (field.columns ?? []).map((column, i) =>
      i === columnIndex ? { ...column, ...patch } : column,
    );
    update(fieldIndex, { columns });
  }

  function addField() {
    const index = fields.length;
    onChange([
      ...fields,
      {
        key: '',
        label: '',
        type: 'text',
        required: false,
        options: [],
        columns: [],
        dictionary_id: null,
        order: index,
      },
    ]);
  }

  function removeField(index: number) {
    rowIds.current = rowIds.current.filter((_, i) => i !== index);
    onChange(fields.filter((_, i) => i !== index));
  }

  function moveField(index: number, direction: -1 | 1) {
    const target = index + direction;
    if (target < 0 || target >= fields.length) return;
    const next = [...fields];
    [next[index], next[target]] = [next[target], next[index]];
    const ids = [...rowIds.current];
    [ids[index], ids[target]] = [ids[target], ids[index]];
    rowIds.current = ids;
    onChange(next);
  }

  function changeType(index: number, type: FieldType) {
    const field = fields[index];
    const patch: Partial<FieldDefinition> = { type };
    if (type === 'table') {
      patch.columns = field.columns?.length ? field.columns : [newColumn(0)];
      patch.options = [];
      patch.dictionary_id = null;
    } else if (type === 'dictionary') {
      patch.options = field.options ?? [];
      patch.columns = [];
      patch.dictionary_id = field.dictionary_id ?? null;
    } else {
      patch.columns = [];
      patch.options = [];
      patch.dictionary_id = null;
    }
    update(index, patch);
  }

  return (
    <div className="field-builder">
      {hint && <p className="muted small">{hint}</p>}
      {fields.length === 0 && (
        <p className="muted">
          Sin campos. Agrega los campos de metadata que se pedirán en este formulario.
        </p>
      )}

      {fields.map((field, index) => (
        <div className="field-card" key={rowIds.current[index]}>
          <div className="field-card-head">
            <span className="field-index">{index + 1}</span>
            <span className="field-title">{field.label || 'Campo sin nombre'}</span>
            <div className="field-actions">
              <button
                type="button"
                className="ghost"
                disabled={disabled || index === 0}
                title="Subir"
                aria-label="Subir campo"
                onClick={() => moveField(index, -1)}
              >
                ↑
              </button>
              <button
                type="button"
                className="ghost"
                disabled={disabled || index === fields.length - 1}
                title="Bajar"
                aria-label="Bajar campo"
                onClick={() => moveField(index, 1)}
              >
                ↓
              </button>
              <button
                type="button"
                className="ghost danger-text"
                disabled={disabled}
                title="Eliminar campo"
                aria-label="Eliminar campo"
                onClick={() => removeField(index)}
              >
                ×
              </button>
            </div>
          </div>

          <div className="field-grid">
            <div className="field">
              <label htmlFor={`f-label-${uid}-${index}`}>Nombre del campo</label>
              <input
                id={`f-label-${uid}-${index}`}
                value={field.label}
                disabled={disabled}
                placeholder="Ej. RIF, Fecha de emisión…"
                onChange={(e) => {
                  const label = e.target.value;
                  const previous = slugify(field.label);
                  const patch: Partial<FieldDefinition> = { label };
                  if (!field.key || field.key === previous) {
                    patch.key = slugify(label);
                  }
                  update(index, patch);
                }}
              />
            </div>

            <div className="field">
              <label htmlFor={`f-key-${uid}-${index}`}>Clave interna</label>
              <input
                id={`f-key-${uid}-${index}`}
                value={field.key}
                disabled={disabled}
                placeholder="se_genera_del_nombre"
                title="Se genera automáticamente desde el nombre. Se usa en la API."
                style={{ fontFamily: 'var(--font-num)' }}
                onChange={(e) => update(index, { key: slugify(e.target.value) })}
              />
            </div>

            <div className="field">
              <label htmlFor={`f-type-${uid}-${index}`}>Tipo</label>
              <select
                id={`f-type-${uid}-${index}`}
                value={field.type}
                disabled={disabled}
                onChange={(e) => changeType(index, e.target.value as FieldType)}
              >
                {(Object.keys(FIELD_TYPE_LABELS) as FieldType[]).map((type) => (
                  <option key={type} value={type}>
                    {FIELD_TYPE_LABELS[type]}
                  </option>
                ))}
              </select>
            </div>

            <div className="field field-check">
              <label>
                <input
                  type="checkbox"
                  checked={Boolean(field.required)}
                  disabled={disabled}
                  onChange={(e) => update(index, { required: e.target.checked })}
                />{' '}
                Obligatorio
              </label>
            </div>

            <div className="field field-wide">
              <label htmlFor={`f-help-${uid}-${index}`}>Ayuda (opcional)</label>
              <input
                id={`f-help-${uid}-${index}`}
                value={field.help_text ?? ''}
                disabled={disabled}
                placeholder="Texto de apoyo para el usuario"
                onChange={(e) => update(index, { help_text: e.target.value })}
              />
            </div>
          </div>

          {field.type === 'dictionary' && (
            <div className="dictionary-config">
              <div className="field">
                <label htmlFor={`f-dict-${uid}-${index}`}>Diccionario</label>
                <select
                  id={`f-dict-${uid}-${index}`}
                  value={field.dictionary_id ?? ''}
                  disabled={disabled}
                  onChange={(e) => {
                    const dictionaryId = e.target.value;
                    update(index, {
                      dictionary_id: dictionaryId || null,
                      options: dictionaryId ? [] : (field.options ?? []),
                    });
                  }}
                >
                  <option value="">Opciones manuales</option>
                  {dictionaries.map((dictionary) => (
                    <option key={dictionary.id} value={dictionary.id} disabled={!dictionary.activo}>
                      {dictionary.nombre}
                      {dictionary.activo ? '' : ' (inactivo)'}
                    </option>
                  ))}
                </select>
              </div>

              {field.dictionary_id ? (
                <div className="field">
                  <span className="field-label">Opciones del diccionario</span>
                  <div className="chips dictionary-preview">
                    {findDictionary(field.dictionary_id)
                      ?.items.filter((item) => item.activo)
                      .sort((a, b) => a.orden - b.orden || a.valor.localeCompare(b.valor, 'es'))
                      .map((item) => (
                        <span className="chip" key={item.id}>
                          {item.valor}
                        </span>
                      ))}
                    {findDictionary(field.dictionary_id)?.items.filter((item) => item.activo)
                      .length === 0 && (
                      <span className="help">Este diccionario no tiene elementos activos.</span>
                    )}
                  </div>
                  <span className="help">Se administran desde «Diccionarios documentales».</span>
                </div>
              ) : (
                <div className="field">
                  <label htmlFor={`f-options-${uid}-${index}`}>
                    Opciones manuales (separadas por coma)
                  </label>
                  <input
                    id={`f-options-${uid}-${index}`}
                    value={(field.options ?? []).join(', ')}
                    disabled={disabled}
                    placeholder="Contrato, Poder, Acta constitutiva"
                    onChange={(e) =>
                      update(index, {
                        options: e.target.value
                          .split(',')
                          .map((option) => option.trim())
                          .filter(Boolean),
                      })
                    }
                  />
                </div>
              )}
            </div>
          )}

          {field.type === 'table' && (
            <div className="columns-editor">
              <div className="columns-head">
                <span>Columnas de la tabla</span>
                <button
                  type="button"
                  className="ghost"
                  disabled={disabled}
                  onClick={() =>
                    update(index, {
                      columns: [...(field.columns ?? []), newColumn((field.columns ?? []).length)],
                    })
                  }
                >
                  + Columna
                </button>
              </div>

              <div className="column-row column-head" aria-hidden="true">
                <span>Nombre</span>
                <span>Clave</span>
                <span>Tipo</span>
                <span>Obligatoria</span>
                <span />
              </div>

              {(field.columns ?? []).map((column, columnIndex) => (
                <div className="column-row" key={`${rowIds.current[index]}-col-${columnIndex}`}>
                  <input
                    aria-label="Nombre de columna"
                    value={column.label}
                    disabled={disabled}
                    placeholder="Nombre"
                    onChange={(e) => {
                      const label = e.target.value;
                      const previous = slugify(column.label);
                      const patch: Partial<TableColumn> = { label };
                      if (!column.key || column.key === previous) patch.key = slugify(label);
                      updateColumn(index, columnIndex, patch);
                    }}
                  />
                  <input
                    aria-label="Clave de columna"
                    value={column.key}
                    disabled={disabled}
                    placeholder="clave"
                    style={{ fontFamily: 'var(--font-num)' }}
                    onChange={(e) =>
                      updateColumn(index, columnIndex, { key: slugify(e.target.value) })
                    }
                  />
                  <select
                    aria-label="Tipo de columna"
                    value={column.type}
                    disabled={disabled}
                    onChange={(e) =>
                      updateColumn(index, columnIndex, {
                        type: e.target.value as TableColumnType,
                        ...(e.target.value === 'dictionary'
                          ? {
                              options: column.options ?? [],
                              dictionary_id: column.dictionary_id ?? null,
                            }
                          : { options: [], dictionary_id: null }),
                      })
                    }
                  >
                    {COLUMN_TYPES.map((type) => (
                      <option key={type} value={type}>
                        {COLUMN_TYPE_LABELS[type]}
                      </option>
                    ))}
                  </select>
                  <label className="inline-check">
                    <input
                      type="checkbox"
                      checked={Boolean(column.required)}
                      disabled={disabled}
                      onChange={(e) =>
                        updateColumn(index, columnIndex, { required: e.target.checked })
                      }
                    />
                    Obligatoria
                  </label>
                  <button
                    type="button"
                    className="ghost danger-text"
                    disabled={disabled}
                    title="Quitar columna"
                    onClick={() =>
                      update(index, {
                        columns: (field.columns ?? []).filter((_, i) => i !== columnIndex),
                      })
                    }
                  >
                    ×
                  </button>

                  {column.type === 'dictionary' && (
                    <div className="column-options column-dictionary">
                      <select
                        aria-label="Diccionario de columna"
                        value={column.dictionary_id ?? ''}
                        disabled={disabled}
                        onChange={(e) => {
                          const dictionaryId = e.target.value;
                          updateColumn(index, columnIndex, {
                            dictionary_id: dictionaryId || null,
                            options: dictionaryId ? [] : (column.options ?? []),
                          });
                        }}
                      >
                        <option value="">Opciones manuales</option>
                        {dictionaries.map((dictionary) => (
                          <option
                            key={dictionary.id}
                            value={dictionary.id}
                            disabled={!dictionary.activo}
                          >
                            {dictionary.nombre}
                            {dictionary.activo ? '' : ' (inactivo)'}
                          </option>
                        ))}
                      </select>
                      {column.dictionary_id ? (
                        <span className="help">
                          {dictionaries
                            .find((dictionary) => dictionary.id === column.dictionary_id)
                            ?.items.filter((item) => item.activo).length ?? 0}{' '}
                          opciones del diccionario
                        </span>
                      ) : (
                        <input
                          aria-label="Opciones de columna"
                          value={(column.options ?? []).join(', ')}
                          disabled={disabled}
                          placeholder="Opciones separadas por coma"
                          onChange={(e) =>
                            updateColumn(index, columnIndex, {
                              options: e.target.value
                                .split(',')
                                .map((option) => option.trim())
                                .filter(Boolean),
                            })
                          }
                        />
                      )}
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      ))}

      <button type="button" className="primary" disabled={disabled} onClick={addField}>
        + Agregar campo
      </button>
    </div>
  );
}
