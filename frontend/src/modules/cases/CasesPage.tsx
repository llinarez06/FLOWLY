import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { apiGet, apiPatch, apiPost, ApiError } from '../../core/api';
import { toast } from '../../core/toast';
import type { Dictionary } from '../../core/dictionaries';
import {
  formatDate,
  type Case,
  type CaseDefinition,
} from '../../core/taxonomy';
import { MetadataForm } from '../../components/MetadataForm';
import { Modal } from '../../components/Modal';
import { Icon } from '../../components/Icon';

type Props = {
  presetDefinitionName?: string;
  title?: string;
  subtitle?: string;
};

export function CasesPage({ presetDefinitionName, title, subtitle }: Props = {}) {
  const [definitions, setDefinitions] = useState<CaseDefinition[]>([]);
  const [dictionaries, setDictionaries] = useState<Dictionary[]>([]);
  const [cases, setCases] = useState<Case[]>([]);
  const [presetApplied, setPresetApplied] = useState(false);
  const [filterDefinition, setFilterDefinition] = useState('');
  const [filterActive, setFilterActive] = useState('');
  const [showForm, setShowForm] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const [formDefinition, setFormDefinition] = useState('');
  const [codigo, setCodigo] = useState('');
  const [nombre, setNombre] = useState('');
  const [datos, setDatos] = useState<Record<string, unknown>>({});

  const [editingCase, setEditingCase] = useState<Case | null>(null);
  const [editNombre, setEditNombre] = useState('');
  const [editActiva, setEditActiva] = useState(true);
  const [editDatos, setEditDatos] = useState<Record<string, unknown>>({});
  const [editError, setEditError] = useState<string | null>(null);
  const [editSaving, setEditSaving] = useState(false);

  const selectedDefinition = useMemo(
    () => definitions.find((definition) => definition.id === formDefinition) ?? null,
    [definitions, formDefinition],
  );

  const editingDefinition = useMemo(
    () =>
      editingCase
        ? (definitions.find((definition) => definition.id === editingCase.definicion_id) ?? null)
        : null,
    [definitions, editingCase],
  );

  const activeDefinitions = useMemo(
    () => definitions.filter((definition) => definition.activo),
    [definitions],
  );

  const load = useCallback(async () => {
    try {
      const [defs, items, dictionaryData] = await Promise.all([
        apiGet<CaseDefinition[]>('/case-definitions'),
        apiGet<Case[]>('/cases'),
        apiGet<Dictionary[]>('/dictionaries'),
      ]);
      setDefinitions(defs);
      setCases(items);
      setDictionaries(dictionaryData);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err));
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    if (presetApplied || !presetDefinitionName || definitions.length === 0) return;
    const match = definitions.find(
      (definition) => definition.nombre.toLowerCase() === presetDefinitionName.toLowerCase(),
    );
    if (match) {
      setFilterDefinition(match.id);
      setFormDefinition(match.id);
    }
    setPresetApplied(true);
  }, [definitions, presetApplied, presetDefinitionName]);

  const filtered = useMemo(
    () =>
      cases.filter((item) => {
        if (filterDefinition && item.definicion_id !== filterDefinition) return false;
        if (filterActive === 'activas' && !item.activa) return false;
        if (filterActive === 'inactivas' && item.activa) return false;
        return true;
      }),
    [cases, filterDefinition, filterActive],
  );

  function selectDefinition(id: string) {
    setFormDefinition(id);
    setDatos({});
  }

  function openEditCase(item: Case) {
    setEditingCase(item);
    setEditNombre(item.nombre);
    setEditActiva(item.activa);
    setEditDatos({ ...item.datos });
    setEditError(null);
  }

  async function saveEditCase() {
    if (!editingCase) return;
    if (!editNombre.trim()) {
      const msg = 'El nombre del expediente es obligatorio.';
      setEditError(msg);
      toast.error(msg, 'No se pudo guardar');
      return;
    }
    setEditSaving(true);
    setEditError(null);
    try {
      await apiPatch<Case>(`/cases/${editingCase.id}`, {
        nombre: editNombre.trim(),
        activa: editActiva,
        datos: editDatos,
      });
      const savedName = editNombre.trim();
      setEditingCase(null);
      await load();
      toast.success(`Expediente «${savedName}» actualizado correctamente.`);
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : String(err);
      setEditError(msg);
      toast.error(msg, 'Error al guardar expediente');
    } finally {
      setEditSaving(false);
    }
  }

  async function createCase() {
    if (!formDefinition || !codigo.trim() || !nombre.trim()) {
      const msg = 'Definición, código y nombre son obligatorios.';
      setError(msg);
      toast.error(msg, 'No se pudo guardar');
      return;
    }
    setSaving(true);
    setError(null);
    try {
      const createdName = nombre.trim();
      await apiPost<Case>('/cases', {
        definicion_id: formDefinition,
        codigo: codigo.trim(),
        nombre: createdName,
        datos,
      });
      setCodigo('');
      setNombre('');
      setDatos({});
      setFormDefinition('');
      setShowForm(false);
      await load();
      toast.success(`Expediente «${createdName}» creado correctamente.`);
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : String(err);
      setError(msg);
      toast.error(msg, 'Error al crear expediente');
    } finally {
      setSaving(false);
    }
  }

  return (
    <section>
      <header className="page-head">
        <div>
          <h2>{title ?? 'Casos y expedientes'}</h2>
          <p className="sub">
            {subtitle ??
              'Cada caso toma su taxonomía de una definición y agrupa documentos por categoría.'}
          </p>
        </div>
        <button className="primary" onClick={() => setShowForm((value) => !value)}>
          <span style={{ display: 'inline-flex', alignItems: 'center', gap: 8 }}>
            <Icon name="plus" size={16} /> Nuevo caso
          </span>
        </button>
      </header>

      {showForm && (
        <div className="card" style={{ marginBottom: '1.25rem' }}>
          <h3 className="block-title">Nuevo caso</h3>
          <div className="field-grid">
            <div className="field">
              <label htmlFor="case-def">Definición de caso</label>
              <select
                id="case-def"
                value={formDefinition}
                onChange={(e) => selectDefinition(e.target.value)}
              >
                <option value="">Selecciona…</option>
                {activeDefinitions.map((definition) => (
                  <option key={definition.id} value={definition.id}>
                    {definition.nombre}
                  </option>
                ))}
              </select>
              {activeDefinitions.length === 0 && (
                <span className="help">
                  No hay definiciones activas. Actívalas en «Definiciones de caso».
                </span>
              )}
            </div>
            <div className="field">
              <label htmlFor="case-codigo">Código</label>
              <input
                id="case-codigo"
                value={codigo}
                placeholder="PROV-001"
                style={{ fontFamily: 'var(--font-num)' }}
                onChange={(e) => setCodigo(e.target.value)}
              />
            </div>
            <div className="field">
              <label htmlFor="case-nombre">Nombre</label>
              <input
                id="case-nombre"
                value={nombre}
                placeholder="Alimentos ABC"
                onChange={(e) => setNombre(e.target.value)}
              />
            </div>
          </div>

          {selectedDefinition && (
            <>
              <h4 className="block-title spaced">Metadata del caso</h4>
              <MetadataForm
                fields={selectedDefinition.campos}
                value={datos}
                onChange={setDatos}
                disabled={saving}
                dictionaries={dictionaries}
                emptyMessage="Esta definición no tiene campos de metadata configurados."
              />
            </>
          )}

          <div className="actions-row">
            <button className="primary" onClick={() => void createCase()} disabled={saving}>
              {saving ? 'Guardando…' : 'Crear caso'}
            </button>
            <button className="ghost" onClick={() => setShowForm(false)}>
              Cancelar
            </button>
          </div>
          {error && <div className="error">{error}</div>}
        </div>
      )}

      <div className="filters">
        <div className="field">
          <label htmlFor="filtro-def">Definición</label>
          <select
            id="filtro-def"
            value={filterDefinition}
            onChange={(e) => setFilterDefinition(e.target.value)}
          >
            <option value="">Todas</option>
            {definitions.map((definition) => (
              <option key={definition.id} value={definition.id}>
                {definition.nombre}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label htmlFor="filtro-estado">Estado</label>
          <select
            id="filtro-estado"
            value={filterActive}
            onChange={(e) => setFilterActive(e.target.value)}
          >
            <option value="">Todos</option>
            <option value="activas">Activos</option>
            <option value="inactivas">Inactivos</option>
          </select>
        </div>
      </div>

      <div className="card table-card">
        <table className="data">
          <thead>
            <tr>
              <th>Código</th>
              <th>Nombre</th>
              <th>Definición</th>
              <th>Estado</th>
              <th>Creado</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {filtered.map((item) => (
              <tr key={item.id}>
                <td className="num" style={{ textAlign: 'left' }}>
                  {item.codigo}
                </td>
                <td>
                  <div className="cell-main">{item.nombre}</div>
                </td>
                <td>{item.definicion_nombre}</td>
                <td>
                  <span className={`pill ${item.activa ? 'ok' : 'neutral'}`}>
                    <span className="dot" />
                    {item.activa ? 'Activo' : 'Inactivo'}
                  </span>
                </td>
                <td>{formatDate(item.created_at)}</td>
                <td style={{ textAlign: 'right' }}>
                  <div className="row-actions">
                    <button
                      type="button"
                      className="ghost"
                      onClick={() => openEditCase(item)}
                      title="Editar expediente"
                    >
                      <Icon name="sliders-horizontal" size={15} /> Editar
                    </button>
                    <Link to={`/cases/${item.id}`} className="btn-link">
                      <Icon name="folder" size={16} /> Expediente
                    </Link>
                  </div>
                </td>
              </tr>
            ))}
            {filtered.length === 0 && (
              <tr>
                <td colSpan={6} className="empty">
                  Sin casos. Crea el primero para comenzar.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      {editingCase && (
        <Modal
          kicker={`${editingCase.codigo} · ${editingCase.definicion_nombre}`}
          title="Editar expediente"
          onClose={() => setEditingCase(null)}
          wide
          footer={
            <>
              <button
                type="button"
                className="ghost"
                onClick={() => setEditingCase(null)}
                disabled={editSaving}
              >
                Cancelar
              </button>
              <button
                type="button"
                className="primary"
                onClick={() => void saveEditCase()}
                disabled={editSaving}
              >
                {editSaving ? 'Guardando…' : 'Guardar cambios'}
              </button>
            </>
          }
        >
          <div className="form-stack">
            <div className="field-grid">
              <div className="field">
                <label htmlFor="edit-case-codigo">Código</label>
                <input
                  id="edit-case-codigo"
                  value={editingCase.codigo}
                  style={{ fontFamily: 'var(--font-num)' }}
                  disabled
                />
              </div>
              <div className="field">
                <label htmlFor="edit-case-nombre">Nombre del expediente</label>
                <input
                  id="edit-case-nombre"
                  value={editNombre}
                  onChange={(e) => setEditNombre(e.target.value)}
                  disabled={editSaving}
                />
              </div>
            </div>
            <label className="inline-check">
              <input
                type="checkbox"
                checked={editActiva}
                onChange={(e) => setEditActiva(e.target.checked)}
                disabled={editSaving}
              />{' '}
              Expediente activo
            </label>
            <h4 className="block-title spaced">Metadata del expediente</h4>
            <MetadataForm
              fields={editingDefinition?.campos ?? []}
              value={editDatos}
              onChange={setEditDatos}
              disabled={editSaving}
              dictionaries={dictionaries}
              emptyMessage="Esta definición no tiene campos de metadata configurados."
            />
            {editError && <div className="error">{editError}</div>}
          </div>
        </Modal>
      )}
    </section>
  );
}
