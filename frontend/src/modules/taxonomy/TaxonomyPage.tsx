import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { apiDelete, apiGet, apiPatch, apiPost, ApiError } from '../../core/api';
import { toast } from '../../core/toast';
import type { Dictionary } from '../../core/dictionaries';
import {
  type CaseDefinition,
  type Category,
  type FieldDefinition,
  validateFieldDefinitions,
} from '../../core/taxonomy';
import { FieldBuilder } from '../../components/FieldBuilder';
import { Icon } from '../../components/Icon';

type Draft = {
  nombre: string;
  descripcion: string;
  activo: boolean;
  campos: FieldDefinition[];
};

type CategoryDraft = {
  id?: string;
  nombre: string;
  descripcion: string;
  orden: number;
  guardar_factura_proveedor: boolean;
  campos: FieldDefinition[];
};

const EMPTY_DRAFT: Draft = { nombre: '', descripcion: '', activo: true, campos: [] };

const toDraft = (definition: CaseDefinition): Draft => ({
  nombre: definition.nombre,
  descripcion: definition.descripcion ?? '',
  activo: definition.activo,
  campos: definition.campos,
});

export function TaxonomyPage() {
  const [definitions, setDefinitions] = useState<CaseDefinition[]>([]);
  const [dictionaries, setDictionaries] = useState<Dictionary[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [isNew, setIsNew] = useState(false);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [categoryDraft, setCategoryDraft] = useState<CategoryDraft | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [categoryError, setCategoryError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const categoryEditorRef = useRef<HTMLDivElement>(null);

  const selected = useMemo(
    () => definitions.find((definition) => definition.id === selectedId) ?? null,
    [definitions, selectedId],
  );

  const categoryEditorOpen = Boolean(categoryDraft);
  const editingCategoryId = categoryDraft?.id ?? null;

  const load = useCallback(async () => {
    try {
      const [data, dictionaryData] = await Promise.all([
        apiGet<CaseDefinition[]>('/case-definitions'),
        apiGet<Dictionary[]>('/dictionaries'),
      ]);
      setDefinitions(data);
      setDictionaries(dictionaryData);
      setSelectedId((current) => {
        if (!current) return null;
        return data.some((definition) => definition.id === current) ? current : null;
      });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err));
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    if (!selectedId && !isNew && definitions.length > 0) {
      const first = definitions[0];
      setSelectedId(first.id);
      setDraft(toDraft(first));
    }
  }, [definitions, selectedId, isNew]);

  useEffect(() => {
    if (!categoryEditorOpen) return;
    categoryEditorRef.current?.scrollIntoView?.({ behavior: 'smooth', block: 'center' });
    document.getElementById('cat-nombre')?.focus();
  }, [categoryEditorOpen, editingCategoryId]);

  function selectDefinition(definition: CaseDefinition) {
    setSelectedId(definition.id);
    setIsNew(false);
    setDraft(toDraft(definition));
    setCategoryDraft(null);
    setError(null);
  }

  function startNew() {
    setSelectedId(null);
    setIsNew(true);
    setDraft({ ...EMPTY_DRAFT, campos: [] });
    setCategoryDraft(null);
    setError(null);
  }

  async function saveDefinition() {
    if (!draft) return;
    const issues = validateFieldDefinitions(draft.campos);
    if (!draft.nombre.trim()) issues.push('El nombre de la definición es obligatorio.');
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
        campos: draft.campos.map((field, index) => ({ ...field, order: index })),
        ...(isNew ? {} : { activo: draft.activo }),
      };
      const saved = isNew
        ? await apiPost<CaseDefinition>('/case-definitions', payload)
        : await apiPatch<CaseDefinition>(`/case-definitions/${selectedId}`, payload);
      await load();
      selectDefinition(saved);
      toast.success(
        isNew
          ? `Definición «${saved.nombre}» creada correctamente.`
          : `Cambios en «${saved.nombre}» guardados correctamente.`,
      );
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : String(err);
      setError(msg);
      toast.error(msg, 'Error al guardar definición');
    } finally {
      setSaving(false);
    }
  }

  async function deactivateDefinition() {
    if (!selectedId) return;
    if (!confirm('¿Desactivar esta definición? Los casos existentes se conservan.')) return;
    try {
      await apiDelete<void>(`/case-definitions/${selectedId}`);
      setSelectedId(null);
      setDraft(null);
      await load();
      toast.success('Definición desactivada correctamente.');
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : String(err);
      setError(msg);
      toast.error(msg, 'Error al desactivar');
    }
  }

  function startNewCategory() {
    const nextOrder = selected
      ? Math.max(-1, ...selected.categorias.map((category) => category.orden)) + 1
      : 0;
    setCategoryDraft({
      nombre: '',
      descripcion: '',
      orden: nextOrder,
      guardar_factura_proveedor: false,
      campos: [],
    });
    setCategoryError(null);
  }

  function editCategory(category: Category) {
    setCategoryDraft({
      id: category.id,
      nombre: category.nombre,
      descripcion: category.descripcion ?? '',
      orden: category.orden,
      guardar_factura_proveedor: Boolean(category.guardar_factura_proveedor),
      campos: category.campos,
    });
    setCategoryError(null);
  }

  async function moveCategory(category: Category, direction: -1 | 1) {
    if (!selectedId || !selected || saving) return;
    const ordered = [...selected.categorias];
    const index = ordered.findIndex((item) => item.id === category.id);
    const target = index + direction;
    if (index < 0 || target < 0 || target >= ordered.length) return;

    [ordered[index], ordered[target]] = [ordered[target], ordered[index]];
    setSaving(true);
    setCategoryError(null);
    try {
      await Promise.all(
        ordered.map((item, position) =>
          apiPatch<Category>(
            `/case-definitions/${selectedId}/categories/${item.id}`,
            { orden: position },
          ),
        ),
      );
      setCategoryDraft((current) =>
        current?.id === category.id ? { ...current, orden: target } : current,
      );
      await load();
    } catch (err) {
      setCategoryError(err instanceof ApiError ? err.message : String(err));
    } finally {
      setSaving(false);
    }
  }

  async function saveCategory() {
    if (!categoryDraft || !selectedId) return;
    const issues = validateFieldDefinitions(categoryDraft.campos);
    if (!categoryDraft.nombre.trim()) issues.push('El nombre de la categoría es obligatorio.');
    if (issues.length) {
      const msg = issues.join(' ');
      setCategoryError(msg);
      toast.error(msg, 'No se pudo guardar la categoría');
      return;
    }
    setSaving(true);
    setCategoryError(null);
    try {
      const payload = {
        nombre: categoryDraft.nombre.trim(),
        descripcion: categoryDraft.descripcion.trim() || null,
        orden: categoryDraft.orden,
        guardar_factura_proveedor: categoryDraft.guardar_factura_proveedor,
        campos: categoryDraft.campos.map((field, index) => ({ ...field, order: index })),
      };
      const wasEdit = Boolean(categoryDraft.id);
      if (categoryDraft.id) {
        await apiPatch<Category>(
          `/case-definitions/${selectedId}/categories/${categoryDraft.id}`,
          payload,
        );
      } else {
        await apiPost<Category>(`/case-definitions/${selectedId}/categories`, payload);
      }
      setCategoryDraft(null);
      await load();
      toast.success(
        wasEdit
          ? `Categoría «${payload.nombre}» actualizada correctamente.`
          : `Categoría «${payload.nombre}» creada correctamente.`,
      );
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : String(err);
      setCategoryError(msg);
      toast.error(msg, 'Error al guardar categoría');
    } finally {
      setSaving(false);
    }
  }

  async function removeCategory(category: Category) {
    if (!selectedId) return;
    if (!confirm(`¿Eliminar la categoría "${category.nombre}"?`)) return;
    try {
      await apiDelete<void>(`/case-definitions/${selectedId}/categories/${category.id}`);
      await load();
      toast.success(`Categoría «${category.nombre}» eliminada correctamente.`);
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : String(err);
      setCategoryError(msg);
      toast.error(msg, 'Error al eliminar categoría');
    }
  }

  const issues = draft ? validateFieldDefinitions(draft.campos) : [];

  return (
    <section>
      <header className="page-head">
        <div>
          <h2>Definiciones de caso</h2>
          <p className="sub">
            Configura la taxonomía: campos del caso, categorías y metadata de cada categoría.
          </p>
        </div>
        <button className="primary" onClick={startNew}>
          <span style={{ display: 'inline-flex', alignItems: 'center', gap: 8 }}>
            <Icon name="plus" size={16} /> Nueva definición
          </span>
        </button>
      </header>

      <div className="split taxonomy-split">
        <aside className="card definition-list">
          <h3 className="block-title">Definiciones del tenant</h3>
          <ul className="role-list">
            {definitions.map((definition) => (
              <li key={definition.id}>
                <button
                  className={selectedId === definition.id ? 'selected' : ''}
                  onClick={() => selectDefinition(definition)}
                >
                  <Icon name="clipboard-check" size={16} />
                  <span className="definition-name">{definition.nombre}</span>
                  <span className="badge-count">{definition.categorias.length}</span>
                </button>
              </li>
            ))}
            {definitions.length === 0 && (
              <li className="muted small">Sin definiciones. Crea la primera.</li>
            )}
          </ul>
        </aside>

        <div className="stack">
          {!draft ? (
            <div className="card">
              <p className="empty">Selecciona una definición o crea una nueva.</p>
            </div>
          ) : (
            <div className="card">
              <div className="section-head">
                <h3 className="block-title">{isNew ? 'Nueva definición' : draft.nombre}</h3>
                {!isNew && (
                  <span className={`pill ${draft.activo ? 'ok' : 'neutral'}`}>
                    <span className="dot" />
                    {draft.activo ? 'Activa' : 'Inactiva'}
                  </span>
                )}
              </div>

              <div className="field-grid">
                <div className="field">
                  <label htmlFor="def-nombre">Nombre de la definición</label>
                  <input
                    id="def-nombre"
                    value={draft.nombre}
                    placeholder="Proveedor, Cliente, Empleado…"
                    onChange={(e) => setDraft({ ...draft, nombre: e.target.value })}
                  />
                </div>
                <div className="field field-wide">
                  <label htmlFor="def-desc">Descripción</label>
                  <input
                    id="def-desc"
                    value={draft.descripcion}
                    placeholder="Para qué sirve esta definición"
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
                      Activa
                    </label>
                  </div>
                )}
              </div>

              <h4 className="block-title spaced">Campos de metadata del caso</h4>
              <FieldBuilder
                fields={draft.campos}
                onChange={(campos) => setDraft({ ...draft, campos })}
                disabled={saving}
                dictionaries={dictionaries}
                hint="Estos campos se completan al crear un expediente de esta definición."
              />

              {issues.length > 0 && (
                <div className="error">
                  {issues.map((issue) => (
                    <div key={issue}>{issue}</div>
                  ))}
                </div>
              )}

              <div className="actions-row">
                <button
                  className="primary"
                  onClick={() => void saveDefinition()}
                  disabled={saving || issues.length > 0 || !draft.nombre.trim()}
                >
                  {saving ? 'Guardando…' : isNew ? 'Crear definición' : 'Guardar cambios'}
                </button>
                {!isNew && (
                  <button className="danger" onClick={() => void deactivateDefinition()}>
                    Desactivar
                  </button>
                )}
              </div>
              {error && <div className="error">{error}</div>}
            </div>
          )}

          {selected && (
            <div className="card">
              <div className="section-head">
                <div>
                  <h3 className="block-title">Categorías</h3>
                  <p className="muted small">
                    Cada categoría define su propia metadata y agrupa documentos.
                  </p>
                </div>
                <button className="primary" onClick={startNewCategory} disabled={!selected.activo}>
                  + Nueva categoría
                </button>
              </div>

              <div className="category-list">
                {selected.categorias.map((category, index) => (
                  <article className="category-card" key={category.id}>
                    <div className="category-head">
                      <div>
                        <strong>{category.nombre}</strong>
                        {category.guardar_factura_proveedor && (
                          <span
                            className="pill ok subtle"
                            style={{ marginLeft: '0.5rem' }}
                            title="Las facturas fiscales generadas en Pagos y tesorería se guardan aquí"
                          >
                            <span className="dot" /> Guarda factura de proveedor
                          </span>
                        )}
                        {category.descripcion && (
                          <span className="muted small"> · {category.descripcion}</span>
                        )}
                      </div>
                      <div className="row-actions">
                        <span className="badge-count">
                          {category.campos.length}{' '}
                          {category.campos.length === 1 ? 'campo' : 'campos'}
                        </span>
                        <button
                          className="ghost"
                          title="Subir categoría"
                          aria-label="Subir categoría"
                          disabled={saving || index === 0}
                          onClick={() => void moveCategory(category, -1)}
                        >
                          ↑
                        </button>
                        <button
                          className="ghost"
                          title="Bajar categoría"
                          aria-label="Bajar categoría"
                          disabled={saving || index === selected.categorias.length - 1}
                          onClick={() => void moveCategory(category, 1)}
                        >
                          ↓
                        </button>
                        <button className="ghost" onClick={() => editCategory(category)}>
                          Editar
                        </button>
                        <button
                          className="ghost danger-text"
                          onClick={() => void removeCategory(category)}
                        >
                          Eliminar
                        </button>
                      </div>
                    </div>
                    {category.campos.length > 0 && (
                      <div className="chips">
                        {category.campos.map((field) => (
                          <span className="chip" key={field.key}>
                            {field.label}
                          </span>
                        ))}
                      </div>
                    )}
                  </article>
                ))}
                {selected.categorias.length === 0 && (
                  <p className="empty">Esta definición aún no tiene categorías.</p>
                )}
              </div>

              {categoryDraft && (
                <div className="category-editor" ref={categoryEditorRef}>
                  <h4 className="block-title">
                    {categoryDraft.id ? 'Editar categoría' : 'Nueva categoría'}
                  </h4>
                  <div className="field-grid">
                    <div className="field">
                      <label htmlFor="cat-nombre">Nombre</label>
                      <input
                        id="cat-nombre"
                        value={categoryDraft.nombre}
                        placeholder="Legal, Fiscal, Comercial…"
                        onChange={(e) =>
                          setCategoryDraft({ ...categoryDraft, nombre: e.target.value })
                        }
                      />
                    </div>
                    <div className="field">
                      <span className="field-label">Posición</span>
                      <p className="muted small" style={{ margin: 0, paddingTop: '0.55rem' }}>
                        {categoryDraft.orden + 1} · usa ↑ ↓ en la lista para reordenar
                      </p>
                    </div>
                    <div className="field field-wide">
                      <label htmlFor="cat-desc">Descripción</label>
                      <input
                        id="cat-desc"
                        value={categoryDraft.descripcion}
                        placeholder="Qué documentos se guardan aquí"
                        onChange={(e) =>
                          setCategoryDraft({ ...categoryDraft, descripcion: e.target.value })
                        }
                      />
                    </div>
                  </div>

                  <div className="fiscal-impact-note" style={{ marginTop: '0.75rem' }}>
                    <label className="inline-check" style={{ margin: 0 }}>
                      <input
                        id="cat-guardar-factura"
                        type="checkbox"
                        checked={categoryDraft.guardar_factura_proveedor}
                        onChange={(e) =>
                          setCategoryDraft({
                            ...categoryDraft,
                            guardar_factura_proveedor: e.target.checked,
                          })
                        }
                      />{' '}
                      <strong>Guardar factura de proveedor</strong>
                    </label>
                    <span className="muted small">
                      Al tildar esta opción, cada factura generada en Pagos y tesorería (compra o
                      venta) para un expediente de esta definición se archivará automáticamente en
                      PDF dentro de esta categoría.
                    </span>
                  </div>

                  <h4 className="block-title spaced">Campos de metadata de la categoría</h4>
                  <FieldBuilder
                    fields={categoryDraft.campos}
                    onChange={(campos) => setCategoryDraft({ ...categoryDraft, campos })}
                    disabled={saving}
                    dictionaries={dictionaries}
                    hint="Estos campos se completan al cargar un documento en esta categoría."
                  />

                  <div className="actions-row">
                    <button
                      className="primary"
                      onClick={() => void saveCategory()}
                      disabled={saving}
                    >
                      {saving ? 'Guardando…' : 'Guardar categoría'}
                    </button>
                    <button className="ghost" onClick={() => setCategoryDraft(null)}>
                      Cancelar
                    </button>
                  </div>
                  {categoryError && <div className="error">{categoryError}</div>}
                </div>
              )}
              {!categoryDraft && categoryError && (
                <div className="error">{categoryError}</div>
              )}
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
