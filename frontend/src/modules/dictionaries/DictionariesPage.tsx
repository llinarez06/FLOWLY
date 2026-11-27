import { useCallback, useEffect, useMemo, useState } from 'react';
import { apiDelete, apiGet, apiPatch, apiPost, ApiError } from '../../core/api';
import { toast } from '../../core/toast';
import type { Dictionary } from '../../core/dictionaries';
import { Icon } from '../../components/Icon';

type DraftItem = {
  key: string;
  valor: string;
  activo: boolean;
};

type Draft = {
  nombre: string;
  descripcion: string;
  activo: boolean;
  items: DraftItem[];
};

let itemSequence = 0;

function newDraftItem(valor = '', activo = true): DraftItem {
  itemSequence += 1;
  return { key: `item-${itemSequence}`, valor, activo };
}

const EMPTY_DRAFT: Draft = { nombre: '', descripcion: '', activo: true, items: [] };

const toDraft = (dictionary: Dictionary): Draft => ({
  nombre: dictionary.nombre,
  descripcion: dictionary.descripcion ?? '',
  activo: dictionary.activo,
  items: [...dictionary.items]
    .sort((a, b) => a.orden - b.orden || a.valor.localeCompare(b.valor, 'es'))
    .map((item) => ({ key: item.id, valor: item.valor, activo: item.activo })),
});

function draftIssues(draft: Draft): string[] {
  const issues: string[] = [];
  if (!draft.nombre.trim()) issues.push('El nombre del diccionario es obligatorio.');
  const values = draft.items
    .map((item) => item.valor.trim().toLocaleLowerCase('es'))
    .filter(Boolean);
  if (values.length !== new Set(values).size) {
    issues.push('No se permiten valores duplicados.');
  }
  if (draft.items.some((item) => !item.valor.trim())) {
    issues.push('Todos los elementos deben tener un valor.');
  }
  return issues;
}

export function DictionariesPage() {
  const [dictionaries, setDictionaries] = useState<Dictionary[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [isNew, setIsNew] = useState(false);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const selected = useMemo(
    () => dictionaries.find((dictionary) => dictionary.id === selectedId) ?? null,
    [dictionaries, selectedId],
  );

  const load = useCallback(async () => {
    try {
      const data = await apiGet<Dictionary[]>('/dictionaries');
      setDictionaries(data);
      setSelectedId((current) => {
        if (!current) return null;
        return data.some((dictionary) => dictionary.id === current) ? current : null;
      });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err));
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  function selectDictionary(dictionary: Dictionary) {
    setSelectedId(dictionary.id);
    setIsNew(false);
    setDraft(toDraft(dictionary));
    setError(null);
  }

  function startNew() {
    setSelectedId(null);
    setIsNew(true);
    setDraft({ ...EMPTY_DRAFT, items: [] });
    setError(null);
  }

  function updateItem(index: number, patch: Partial<DraftItem>) {
    if (!draft) return;
    setDraft({
      ...draft,
      items: draft.items.map((item, i) => (i === index ? { ...item, ...patch } : item)),
    });
  }

  function addItem() {
    if (!draft) return;
    setDraft({ ...draft, items: [...draft.items, newDraftItem()] });
  }

  function removeItem(index: number) {
    if (!draft) return;
    setDraft({ ...draft, items: draft.items.filter((_, i) => i !== index) });
  }

  function moveItem(index: number, direction: -1 | 1) {
    if (!draft) return;
    const target = index + direction;
    if (target < 0 || target >= draft.items.length) return;
    const items = [...draft.items];
    [items[index], items[target]] = [items[target], items[index]];
    setDraft({ ...draft, items });
  }

  async function saveDictionary() {
    if (!draft) return;
    const issues = draftIssues(draft);
    if (issues.length) {
      const msg = issues.join(' ');
      setError(msg);
      toast.error(msg, 'No se pudo guardar');
      return;
    }
    setSaving(true);
    setError(null);
    try {
      const payload = {
        nombre: draft.nombre.trim(),
        descripcion: draft.descripcion.trim() || null,
        items: draft.items.map((item, index) => ({
          valor: item.valor.trim(),
          orden: index,
          activo: item.activo,
        })),
      };
      const saved = isNew
        ? await apiPost<Dictionary>('/dictionaries', { ...payload, activo: draft.activo })
        : await apiPatch<Dictionary>(`/dictionaries/${selectedId}`, {
            ...payload,
            activo: draft.activo,
          });
      await load();
      selectDictionary(saved);
      toast.success(
        isNew
          ? `Diccionario «${saved.nombre}» creado correctamente.`
          : `Diccionario «${saved.nombre}» guardado correctamente.`,
      );
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : String(err);
      setError(msg);
      toast.error(msg, 'Error al guardar diccionario');
    } finally {
      setSaving(false);
    }
  }

  async function deactivateDictionary() {
    if (!selectedId) return;
    if (
      !confirm(
        '¿Desactivar este diccionario? Los campos que lo usan dejarán de recibir nuevos valores.',
      )
    ) {
      return;
    }
    try {
      await apiDelete<void>(`/dictionaries/${selectedId}`);
      setSelectedId(null);
      setDraft(null);
      await load();
      toast.success('Diccionario desactivado correctamente.');
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : String(err);
      setError(msg);
      toast.error(msg, 'Error al desactivar diccionario');
    }
  }

  const issues = draft ? draftIssues(draft) : [];

  return (
    <section>
      <header className="page-head">
        <div>
          <h2>Diccionarios documentales</h2>
          <p className="sub">
            Listas reutilizables para los campos desplegables, por ejemplo «Tipo de documento».
          </p>
        </div>
        <button className="primary" onClick={startNew}>
          <span style={{ display: 'inline-flex', alignItems: 'center', gap: 8 }}>
            <Icon name="plus" size={16} /> Nuevo diccionario
          </span>
        </button>
      </header>

      <div className="split taxonomy-split">
        <aside className="card definition-list">
          <h3 className="block-title">Diccionarios del tenant</h3>
          <ul className="role-list">
            {dictionaries.map((dictionary) => (
              <li key={dictionary.id}>
                <button
                  className={selectedId === dictionary.id ? 'selected' : ''}
                  onClick={() => selectDictionary(dictionary)}
                >
                  <Icon name="database" size={16} />
                  <span className="definition-name">{dictionary.nombre}</span>
                  <span className="badge-count">
                    {dictionary.items.filter((item) => item.activo).length}
                  </span>
                </button>
              </li>
            ))}
            {dictionaries.length === 0 && (
              <li className="muted small">Sin diccionarios. Crea el primero.</li>
            )}
          </ul>
        </aside>

        <div className="stack">
          {!draft ? (
            <div className="card">
              <p className="empty">Selecciona un diccionario o crea uno nuevo.</p>
            </div>
          ) : (
            <div className="card">
              <div className="section-head">
                <h3 className="block-title">
                  {isNew ? 'Nuevo diccionario' : draft.nombre}
                </h3>
                {!isNew && (
                  <span className={`pill ${draft.activo ? 'ok' : 'neutral'}`}>
                    <span className="dot" />
                    {draft.activo ? 'Activo' : 'Inactivo'}
                  </span>
                )}
              </div>

              <div className="field-grid">
                <div className="field">
                  <label htmlFor="dict-nombre">Nombre</label>
                  <input
                    id="dict-nombre"
                    value={draft.nombre}
                    placeholder="Tipo de documento, Departamento…"
                    onChange={(e) => setDraft({ ...draft, nombre: e.target.value })}
                  />
                </div>
                <div className="field field-wide">
                  <label htmlFor="dict-desc">Descripción</label>
                  <input
                    id="dict-desc"
                    value={draft.descripcion}
                    placeholder="Para qué se usa esta lista"
                    onChange={(e) => setDraft({ ...draft, descripcion: e.target.value })}
                  />
                </div>
                {!isNew && (
                  <div className="field field-check">
                    <label>
                      <input
                        type="checkbox"
                        checked={draft.activo}
                        onChange={(e) => setDraft({ ...draft, activo: e.target.checked })}
                      />{' '}
                      Activo
                    </label>
                  </div>
                )}
              </div>

              <h4 className="block-title spaced">Elementos del diccionario</h4>
              <p className="muted small">
                Estos son los valores que aparecerán en los desplegables de los formularios.
              </p>

              <div className="dict-items">
                {draft.items.map((item, index) => (
                  <div className="dict-item" key={item.key}>
                    <span className="field-index">{index + 1}</span>
                    <input
                      aria-label={`Valor del elemento ${index + 1}`}
                      value={item.valor}
                      placeholder="Ej. Contrato"
                      onChange={(e) => updateItem(index, { valor: e.target.value })}
                    />
                    <label className="inline-check">
                      <input
                        type="checkbox"
                        checked={item.activo}
                        onChange={(e) => updateItem(index, { activo: e.target.checked })}
                      />
                      Activo
                    </label>
                    <div className="row-actions">
                      <button
                        type="button"
                        className="ghost"
                        title="Subir"
                        aria-label="Subir elemento"
                        disabled={saving || index === 0}
                        onClick={() => moveItem(index, -1)}
                      >
                        ↑
                      </button>
                      <button
                        type="button"
                        className="ghost"
                        title="Bajar"
                        aria-label="Bajar elemento"
                        disabled={saving || index === draft.items.length - 1}
                        onClick={() => moveItem(index, 1)}
                      >
                        ↓
                      </button>
                      <button
                        type="button"
                        className="ghost danger-text"
                        title="Quitar elemento"
                        aria-label="Quitar elemento"
                        onClick={() => removeItem(index)}
                      >
                        ×
                      </button>
                    </div>
                  </div>
                ))}
                {draft.items.length === 0 && (
                  <p className="empty small">Sin elementos. Agrega el primero.</p>
                )}
              </div>

              {issues.length > 0 && (
                <div className="error">
                  {issues.map((issue) => (
                    <div key={issue}>{issue}</div>
                  ))}
                </div>
              )}

              <div className="actions-row">
                <button className="ghost" disabled={saving} onClick={addItem}>
                  + Agregar elemento
                </button>
                <button
                  className="primary"
                  disabled={saving || issues.length > 0 || !draft.nombre.trim()}
                  onClick={() => void saveDictionary()}
                >
                  {saving ? 'Guardando…' : isNew ? 'Crear diccionario' : 'Guardar cambios'}
                </button>
                {!isNew && (
                  <button className="danger" onClick={() => void deactivateDictionary()}>
                    Desactivar
                  </button>
                )}
                {isNew && (
                  <button className="ghost" onClick={() => setDraft(null)}>
                    Cancelar
                  </button>
                )}
              </div>
              {error && <div className="error">{error}</div>}
              {selected && !selected.activo && (
                <p className="muted small">
                  Este diccionario está inactivo: no aparece para nuevos campos, pero sus valores
                  existentes se conservan.
                </p>
              )}
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
