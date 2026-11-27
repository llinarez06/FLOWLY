import { useCallback, useEffect, useRef, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import {
  apiDelete,
  apiForm,
  apiGet,
  apiPatch,
  apiPost,
  ApiError,
  download as downloadBlob,
} from '../../core/api';
import { toast } from '../../core/toast';
import type { Dictionary } from '../../core/dictionaries';
import {
  fieldDisplayValue,
  formatBytes,
  formatDateTime,
  type CaseDetail,
  type Category,
  type DocumentRecord,
  type FieldDefinition,
  type OcrResult,
  formatDate,
} from '../../core/taxonomy';
import { OCR_TYPE_LABEL, REVIEW_LABEL, type WorkflowInstance } from '../../core/ops';
import { AssignReviewModal } from '../../components/ops/AssignReviewModal';
import {
  DocumentViewerModal,
  fromDocumentRecord,
} from '../../components/ops/DocumentViewerModal';
import { StartWorkflowModal } from '../../components/ops/StartWorkflowModal';
import { FlowPreview } from '../../components/ops/FlowPreview';
import { MetadataForm } from '../../components/MetadataForm';
import { Modal } from '../../components/Modal';
import { Icon } from '../../components/Icon';

function MetadataSummary({
  fields,
  data,
}: {
  fields: FieldDefinition[];
  data: Record<string, unknown>;
}) {
  if (fields.length === 0) return <p className="muted small">Sin metadata configurada.</p>;
  return (
    <dl className="meta-summary">
      {[...fields]
        .sort((a, b) => (a.order ?? 0) - (b.order ?? 0))
        .map((field) => (
          <div key={field.key} className={field.type === 'table' ? 'wide' : ''}>
            <dt>{field.label}</dt>
            <dd>
              {field.type === 'table' ? (
                <TableValue field={field} value={data[field.key]} />
              ) : (
                fieldDisplayValue(field, data[field.key])
              )}
            </dd>
          </div>
        ))}
    </dl>
  );
}

function TableValue({ field, value }: { field: FieldDefinition; value: unknown }) {
  if (!Array.isArray(value) || value.length === 0) return <span className="muted">—</span>;
  const rows = value as Record<string, unknown>[];
  return (
    <table className="data compact">
      <thead>
        <tr>
          {(field.columns ?? []).map((column) => (
            <th key={column.key}>{column.label}</th>
          ))}
        </tr>
      </thead>
      <tbody>
        {rows.map((row, index) => (
          <tr key={index}>
            {(field.columns ?? []).map((column) => (
              <td key={column.key}>
                {fieldDisplayValue({ ...column, key: column.key }, row[column.key])}
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function expiryInfo(iso: string | null | undefined): { text: string; pill: string } | null {
  if (!iso) return null;
  const days = Math.round(
    (new Date(`${iso}T00:00:00`).getTime() - new Date(new Date().toDateString()).getTime()) / 864e5,
  );
  if (days < 0) return { text: `Vencido hace ${Math.abs(days)} d`, pill: 'reject' };
  if (days <= 30) return { text: `Vence en ${days} d`, pill: 'alert' };
  return { text: `Vigente hasta ${formatDate(iso)}`, pill: 'ok' };
}

export function CaseDetailPage() {
  const { id } = useParams<{ id: string }>();
  const [caseData, setCaseData] = useState<CaseDetail | null>(null);
  const [documents, setDocuments] = useState<DocumentRecord[]>([]);
  const [dictionaries, setDictionaries] = useState<Dictionary[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [editing, setEditing] = useState(false);
  const [editName, setEditName] = useState('');
  const [editDatos, setEditDatos] = useState<Record<string, unknown>>({});
  const [uploadCategoryId, setUploadCategoryId] = useState<string | null>(null);
  const [uploadMetadata, setUploadMetadata] = useState<Record<string, unknown>>({});
  const [uploadName, setUploadName] = useState('');
  const fileRef = useRef<HTMLInputElement>(null);
  const [uploadExpiry, setUploadExpiry] = useState('');
  const [uploadOcr, setUploadOcr] = useState(true);
  const [ocrPreview, setOcrPreview] = useState<OcrResult | null>(null);
  const [ocrBusy, setOcrBusy] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [instances, setInstances] = useState<WorkflowInstance[]>([]);
  const [viewingDoc, setViewingDoc] = useState<DocumentRecord | null>(null);
  const [editingDoc, setEditingDoc] = useState<{ doc: DocumentRecord; category: Category } | null>(
    null,
  );
  const [editDocName, setEditDocName] = useState('');
  const [editDocExpiry, setEditDocExpiry] = useState('');
  const [editDocDatos, setEditDocDatos] = useState<Record<string, unknown>>({});
  const [editDocError, setEditDocError] = useState<string | null>(null);
  const [editDocSaving, setEditDocSaving] = useState(false);
  const [reviewDoc, setReviewDoc] = useState<DocumentRecord | null>(null);
  const [workflowDoc, setWorkflowDoc] = useState<string | null | undefined>(undefined);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (!id) return;
    setError(null);
    try {
      const [detail, docs, dictionaryData] = await Promise.all([
        apiGet<CaseDetail>(`/cases/${id}`),
        apiGet<DocumentRecord[]>(`/cases/${id}/documents`),
        apiGet<Dictionary[]>('/dictionaries'),
      ]);
      setCaseData(detail);
      setDocuments(docs);
      setDictionaries(dictionaryData);
      apiGet<WorkflowInstance[]>(`/workflows/instances?caso_id=${id}`)
        .then(setInstances)
        .catch(() => setInstances([]));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err));
    }
  }, [id]);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    setEditing(false);
  }, [id]);

  function startEditing() {
    if (!caseData) return;
    setEditName(caseData.nombre);
    setEditDatos({ ...caseData.datos });
    setError(null);
    setEditing(true);
  }

  async function saveCase() {
    if (!id) return;
    if (!editName.trim()) {
      const msg = 'El nombre del caso es obligatorio.';
      setError(msg);
      toast.error(msg, 'No se pudo guardar');
      return;
    }
    setSaving(true);
    setError(null);
    try {
      await apiPatch(`/cases/${id}`, { nombre: editName.trim(), datos: editDatos });
      setEditing(false);
      await load();
      toast.success('Cambios del expediente guardados correctamente.');
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : String(err);
      setError(msg);
      toast.error(msg, 'Error al guardar expediente');
    } finally {
      setSaving(false);
    }
  }

  async function toggleCaseActive() {
    if (!id || !caseData) return;
    setSaving(true);
    setError(null);
    try {
      const next = !caseData.activa;
      await apiPatch(`/cases/${id}`, { activa: next });
      await load();
      toast.success(
        next ? 'Expediente reactivado correctamente.' : 'Expediente desactivado correctamente.',
      );
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : String(err);
      setError(msg);
      toast.error(msg, 'Error al actualizar estado');
    } finally {
      setSaving(false);
    }
  }

  function startUpload(category: Category) {
    setUploadCategoryId(category.id);
    setUploadMetadata({});
    setUploadName('');
    setUploadExpiry('');
    setOcrPreview(null);
    setUploadError(null);
    setError(null);
  }

  function cancelUpload() {
    setUploadCategoryId(null);
    setUploadMetadata({});
    setUploadName('');
    setUploadExpiry('');
    setOcrPreview(null);
    setUploadError(null);
    if (fileRef.current) fileRef.current.value = '';
  }

  async function previewOcr() {
    const file = fileRef.current?.files?.[0];
    if (!file) {
      setUploadError('Selecciona primero el archivo de la cédula o el RIF.');
      return;
    }
    setOcrBusy(true);
    setUploadError(null);
    setError(null);
    try {
      const form = new FormData();
      form.append('file', file);
      const result = await apiForm<OcrResult>('/ocr/preview', form);
      setOcrPreview(result);
      if (result.fecha_vencimiento) setUploadExpiry(result.fecha_vencimiento);
    } catch (err) {
      setUploadError(err instanceof ApiError ? err.message : String(err));
    } finally {
      setOcrBusy(false);
    }
  }

  async function runOcr(document: DocumentRecord) {
    setError(null);
    try {
      const updated = await apiPost<DocumentRecord>(`/documents/${document.id}/ocr`, {
        aplicar_vencimiento: true,
      });
      setNotice(
        updated.fecha_vencimiento
          ? `OCR: ${OCR_TYPE_LABEL[updated.ocr_tipo ?? ''] ?? 'documento'} vence el ${formatDate(updated.fecha_vencimiento)}.`
          : 'OCR completado, pero no se detectó la fecha de vencimiento.',
      );
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err));
    }
  }

  async function submitUpload(category: Category) {
    if (!id) return;
    const file = fileRef.current?.files?.[0];
    if (!file) {
      setUploadError('Selecciona un archivo.');
      return;
    }
    setSaving(true);
    setUploadError(null);
    setError(null);
    try {
      const form = new FormData();
      form.append('file', file);
      form.append('datos', JSON.stringify(uploadMetadata));
      if (uploadName.trim()) form.append('nombre', uploadName.trim());
      if (uploadExpiry) form.append('fecha_vencimiento', uploadExpiry);
      form.append('ocr', uploadOcr ? 'true' : 'false');
      await apiForm<DocumentRecord>(`/cases/${id}/categories/${category.id}/documents`, form);
      cancelUpload();
      await load();
      toast.success(`Documento guardado correctamente en «${category.nombre}».`);
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : String(err);
      setUploadError(msg);
      toast.error(msg, 'Error al cargar documento');
    } finally {
      setSaving(false);
    }
  }

  async function downloadDocument(document: DocumentRecord) {
    try {
      const blob = await downloadBlob(`/documents/${document.id}/download`);
      const url = URL.createObjectURL(blob);
      const link = window.document.createElement('a');
      link.href = url;
      link.download = document.file_name;
      link.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err));
    }
  }

  function openEditDocument(document: DocumentRecord, category: Category) {
    setEditingDoc({ doc: document, category });
    setEditDocName(document.nombre);
    setEditDocExpiry(document.fecha_vencimiento ?? '');
    setEditDocDatos({ ...document.datos });
    setEditDocError(null);
  }

  async function saveEditDocument() {
    if (!editingDoc) return;
    if (!editDocName.trim()) {
      setEditDocError('El nombre del documento es obligatorio.');
      return;
    }
    setEditDocSaving(true);
    setEditDocError(null);
    try {
      await apiPatch<DocumentRecord>(`/documents/${editingDoc.doc.id}`, {
        nombre: editDocName.trim(),
        fecha_vencimiento: editDocExpiry || null,
        datos: editDocDatos,
      });
      setEditingDoc(null);
      const msg = `Documento «${editDocName.trim()}» actualizado correctamente.`;
      setNotice(msg);
      toast.success(msg);
      await load();
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : String(err);
      setEditDocError(msg);
      toast.error(msg, 'Error al guardar documento');
    } finally {
      setEditDocSaving(false);
    }
  }

  async function deleteDocument(document: DocumentRecord) {
    if (!confirm(`¿Eliminar el documento "${document.nombre}"?`)) return;
    try {
      await apiDelete<void>(`/documents/${document.id}`);
      await load();
      toast.success(`Documento «${document.nombre}» eliminado correctamente.`);
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : String(err);
      setError(msg);
      toast.error(msg, 'Error al eliminar documento');
    }
  }

  if (!caseData) {
    return (
      <section>
        {error ? <div className="error">{error}</div> : <p className="empty">Cargando caso…</p>}
        <Link to="/cases" className="btn-link">
          ← Volver a casos
        </Link>
      </section>
    );
  }

  return (
    <section>
      <header className="page-head">
        <div>
          <div className="breadcrumb">
            <Link to="/cases" className="btn-link">
              ← Casos
            </Link>
            <span className={`pill ${caseData.activa ? 'ok' : 'neutral'}`}>
              <span className="dot" />
              {caseData.activa ? 'Activo' : 'Inactivo'}
            </span>
          </div>
          <h2 style={{ marginTop: '0.5rem' }}>{caseData.nombre}</h2>
          <p className="sub">
            <span style={{ fontFamily: 'var(--font-num)' }}>{caseData.codigo}</span> ·{' '}
            {caseData.definicion_nombre}
          </p>
        </div>
        <div className="hero-actions">
          <Link className="btn-link-action" to={`/audit?caso=${caseData.id}`}>
            <Icon name="fingerprint" size={16} /> Trazabilidad
          </Link>
          <button
            className={caseData.activa ? 'danger' : 'primary'}
            onClick={() => void toggleCaseActive()}
            disabled={saving}
          >
            {caseData.activa ? 'Desactivar' : 'Reactivar'}
          </button>
          {caseData.activa && (
            <button className="primary" onClick={() => setWorkflowDoc(null)}>
              <span className="btn-inline">
                <Icon name="workflow" size={16} /> Iniciar workflow
              </span>
            </button>
          )}
        </div>
      </header>

      {notice && <div className="notice">{notice}</div>}

      {instances.length > 0 && (
        <div className="card process-card">
          <div className="section-head">
            <h3 className="block-title">Procesos del expediente</h3>
            <Link className="btn-link" to="/tasks">
              Ir a la bandeja <Icon name="arrow-right" size={14} />
            </Link>
          </div>
          <div className="process-list">
            {instances.map((inst) => (
              <div className="process-item" key={inst.id}>
                <div className="process-head">
                  <strong>{inst.workflow_nombre}</strong>
                  <span className="muted small">
                    {inst.documento_nombre ?? 'Todo el expediente'} ·{' '}
                    {formatDateTime(inst.created_at)}
                  </span>
                  <span
                    className={`pill ${inst.estado === 'en_curso' ? 'progress' : inst.estado === 'completado' ? 'ok' : 'neutral'}`}
                  >
                    <span className="dot" />
                    {inst.estado === 'en_curso'
                      ? `En curso · ${inst.paso_actual_nombre ?? ''}`
                      : inst.estado === 'completado'
                        ? 'Completado'
                        : 'Cancelado'}
                  </span>
                </div>
                {inst.estado === 'en_curso' && (
                  <FlowPreview
                    steps={inst.pasos}
                    start={inst.paso_inicial}
                    current={inst.paso_actual}
                  />
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      <div className="card">
        <div className="section-head">
          <h3 className="block-title">Metadata del caso</h3>
          {!editing && (
            <button className="ghost" onClick={startEditing}>
              <Icon name="sliders-horizontal" size={16} /> Editar
            </button>
          )}
        </div>

        {editing ? (
          <>
            <div className="field" style={{ maxWidth: 460, marginBottom: '0.9rem' }}>
              <label htmlFor="case-nombre-edit">Nombre del caso</label>
              <input
                id="case-nombre-edit"
                value={editName}
                onChange={(e) => setEditName(e.target.value)}
                disabled={saving}
              />
            </div>
            <MetadataForm
              fields={caseData.campos_definicion}
              value={editDatos}
              onChange={setEditDatos}
              disabled={saving}
              dictionaries={dictionaries}
              emptyMessage="Esta definición no tiene campos de metadata configurados."
            />
            <div className="actions-row">
              <button className="primary" onClick={() => void saveCase()} disabled={saving}>
                {saving ? 'Guardando…' : 'Guardar cambios'}
              </button>
              <button className="ghost" onClick={() => setEditing(false)} disabled={saving}>
                Cancelar
              </button>
            </div>
          </>
        ) : (
          <MetadataSummary fields={caseData.campos_definicion} data={caseData.datos} />
        )}
      </div>

      <h3 className="block-title spaced">Categorías y documentos</h3>
      {caseData.categorias.length === 0 && (
        <div className="card">
          <p className="empty">
            La definición {caseData.definicion_nombre} no tiene categorías configuradas.
          </p>
        </div>
      )}

      <div className="category-docs">
        {caseData.categorias.map((category) => {
          const categoryDocuments = documents.filter(
            (document) => document.categoria_id === category.id,
          );
          return (
            <article className="card" key={category.id}>
              <div className="section-head">
                <div>
                  <h3 className="block-title">{category.nombre}</h3>
                  {category.descripcion && <p className="muted small">{category.descripcion}</p>}
                </div>
                <button className="primary" onClick={() => startUpload(category)}>
                  <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
                    <Icon name="plus" size={16} /> Cargar documento
                  </span>
                </button>
              </div>

              {uploadCategoryId === category.id && (
                <div className="upload-panel">
                  <div className="field">
                    <label htmlFor={`file-${category.id}`}>Archivo</label>
                    <input
                      id={`file-${category.id}`}
                      ref={fileRef}
                      type="file"
                      onChange={() => {
                        setOcrPreview(null);
                        setUploadError(null);
                      }}
                    />
                  </div>
                  <div className="field">
                    <label htmlFor={`name-${category.id}`}>Nombre visible (opcional)</label>
                    <input
                      id={`name-${category.id}`}
                      value={uploadName}
                      placeholder="Ej. Contrato firmado 2026"
                      onChange={(e) => setUploadName(e.target.value)}
                    />
                  </div>
                  <div className="ocr-panel">
                    <div className="form-row">
                      <div>
                        <label htmlFor={`exp-${category.id}`}>Fecha de vencimiento</label>
                        <input
                          id={`exp-${category.id}`}
                          type="date"
                          value={uploadExpiry}
                          onChange={(e) => setUploadExpiry(e.target.value)}
                        />
                      </div>
                      <div className="ocr-actions">
                        <button type="button" onClick={() => void previewOcr()} disabled={ocrBusy}>
                          <span className="btn-inline">
                            <Icon name={ocrBusy ? 'loader' : 'sparkles'} size={15} />
                            {ocrBusy ? 'Leyendo…' : 'Leer cédula / RIF con OCR'}
                          </span>
                        </button>
                        <label className="inline-check">
                          <input
                            type="checkbox"
                            checked={uploadOcr}
                            onChange={(e) => setUploadOcr(e.target.checked)}
                          />{' '}
                          Guardar lectura OCR con el documento
                        </label>
                      </div>
                    </div>
                    {ocrPreview && (
                      <div className={`ocr-result conf-${ocrPreview.confianza}`}>
                        <span className="icon-chip tone-total">
                          <Icon name="sparkles" size={16} />
                        </span>
                        <div>
                          <strong>
                            {OCR_TYPE_LABEL[ocrPreview.tipo] ?? ocrPreview.tipo}
                            {ocrPreview.numero && (
                              <span className="mono"> · {ocrPreview.numero}</span>
                            )}
                          </strong>
                          <div className="muted small">
                            {ocrPreview.fecha_expedicion && (
                              <>Expedición: {formatDate(ocrPreview.fecha_expedicion)} · </>
                            )}
                            Vencimiento:{' '}
                            {ocrPreview.fecha_vencimiento
                              ? formatDate(ocrPreview.fecha_vencimiento)
                              : 'no detectado'}{' '}
                            · confianza {ocrPreview.confianza}
                          </div>
                          {ocrPreview.advertencias.map((a) => (
                            <div key={a} className="small warn-text">
                              ▲ {a}
                            </div>
                          ))}
                        </div>
                      </div>
                    )}
                    {uploadError && <div className="error">{uploadError}</div>}
                  </div>
                  <h4 className="block-title spaced">Metadata del documento</h4>
                  <MetadataForm
                    fields={category.campos}
                    value={uploadMetadata}
                    onChange={setUploadMetadata}
                    disabled={saving}
                    dictionaries={dictionaries}
                    emptyMessage="Esta categoría no tiene campos de metadata configurados."
                  />
                  <div className="actions-row">
                    <button
                      className="primary"
                      onClick={() => void submitUpload(category)}
                      disabled={saving}
                    >
                      {saving ? 'Cargando…' : 'Guardar documento'}
                    </button>
                    <button className="ghost" onClick={cancelUpload}>
                      Cancelar
                    </button>
                  </div>
                </div>
              )}

              <div className="doc-list">
                {categoryDocuments.map((document) => (
                  <div className="doc-row" key={document.id}>
                    <span className="doc-icon">
                      <Icon name="file-text" size={18} />
                    </span>
                    <div className="doc-main">
                      <button
                        type="button"
                        className="cell-link"
                        onClick={() => setViewingDoc(document)}
                      >
                        <span className="cell-main">{document.nombre}</span>
                      </button>
                      <div className="cell-sub">
                        {document.file_name} · {formatBytes(document.size_bytes)} ·{' '}
                        {formatDateTime(document.created_at)}
                      </div>
                      <div className="doc-badges">
                        <span
                          className={`pill ${REVIEW_LABEL[document.estado_revision]?.pill ?? 'neutral'} subtle`}
                        >
                          <span className="dot" />
                          {REVIEW_LABEL[document.estado_revision]?.label ??
                            document.estado_revision}
                        </span>
                        {(() => {
                          const exp = expiryInfo(document.fecha_vencimiento);
                          return exp ? (
                            <span
                              className={`pill ${exp.pill} subtle`}
                              title={`Origen: ${document.vencimiento_origen ?? '—'}`}
                            >
                              <Icon name="calendar" size={11} /> {exp.text}
                            </span>
                          ) : null;
                        })()}
                        {document.ocr_tipo && document.ocr_tipo !== 'desconocido' && (
                          <span className="pill neutral subtle">
                            <Icon name="sparkles" size={11} /> OCR{' '}
                            {OCR_TYPE_LABEL[document.ocr_tipo]}
                            {document.ocr_datos &&
                            'numero' in document.ocr_datos &&
                            document.ocr_datos.numero
                              ? ` · ${document.ocr_datos.numero}`
                              : ''}
                          </span>
                        )}
                        {document.storage_driver === 's3' && (
                          <span
                            className="pill neutral subtle"
                            title={`SHA-256 ${document.sha256 ?? ''}`}
                          >
                            <Icon name="lock" size={11} /> S3 cifrado
                          </span>
                        )}
                      </div>
                      {category.campos.length > 0 && (
                        <details className="doc-meta">
                          <summary>Ver metadata</summary>
                          <MetadataSummary fields={category.campos} data={document.datos} />
                        </details>
                      )}
                    </div>
                    <div className="row-actions">
                      <button
                        type="button"
                        className="ghost"
                        onClick={() => setViewingDoc(document)}
                        title="Ver documento sin descargar"
                      >
                        <Icon name="eye" size={16} /> Ver
                      </button>
                      <button
                        type="button"
                        className="ghost"
                        onClick={() => openEditDocument(document, category)}
                        title="Editar nombre, vencimiento y metadata"
                      >
                        <Icon name="sliders-horizontal" size={16} /> Editar
                      </button>
                      <button className="ghost" onClick={() => setReviewDoc(document)}>
                        <Icon name="user-check" size={16} /> Asignar revisión
                      </button>
                      <button className="ghost" onClick={() => setWorkflowDoc(document.id)}>
                        <Icon name="workflow" size={16} /> Workflow
                      </button>
                      <button className="ghost" onClick={() => void runOcr(document)}>
                        <Icon name="sparkles" size={16} /> OCR
                      </button>
                      <Link
                        className="ghost-link"
                        to={`/audit?caso=${document.caso_id}&documento=${document.id}`}
                        title="Trazabilidad del documento"
                      >
                        <Icon name="fingerprint" size={16} />
                      </Link>
                      <button className="ghost" onClick={() => void downloadDocument(document)}>
                        <Icon name="download" size={16} /> Descargar
                      </button>
                      <button
                        className="ghost danger-text"
                        onClick={() => void deleteDocument(document)}
                      >
                        Eliminar
                      </button>
                    </div>
                  </div>
                ))}
                {categoryDocuments.length === 0 && (
                  <p className="empty small">Sin documentos en esta categoría.</p>
                )}
              </div>
            </article>
          );
        })}
      </div>

      {error && <div className="error">{error}</div>}

      {viewingDoc && (
        <DocumentViewerModal
          item={fromDocumentRecord(viewingDoc, caseData.nombre)}
          autoEditOnExpired={false}
          onClose={() => setViewingDoc(null)}
          onUpdated={() => void load()}
        />
      )}

      {editingDoc && (
        <Modal
          kicker={`${caseData.codigo} · ${editingDoc.category.nombre}`}
          title="Editar documento"
          onClose={() => setEditingDoc(null)}
          wide
          footer={
            <>
              <button
                type="button"
                className="ghost"
                onClick={() => setEditingDoc(null)}
                disabled={editDocSaving}
              >
                Cancelar
              </button>
              <button
                type="button"
                className="primary"
                onClick={() => void saveEditDocument()}
                disabled={editDocSaving}
              >
                {editDocSaving ? 'Guardando…' : 'Guardar cambios'}
              </button>
            </>
          }
        >
          <div className="form-stack">
            <div className="field-grid">
              <div className="field">
                <label htmlFor="edit-doc-name">Nombre visible</label>
                <input
                  id="edit-doc-name"
                  value={editDocName}
                  onChange={(e) => setEditDocName(e.target.value)}
                  disabled={editDocSaving}
                />
              </div>
              <div className="field">
                <label htmlFor="edit-doc-expiry">Fecha de vencimiento</label>
                <input
                  id="edit-doc-expiry"
                  type="date"
                  value={editDocExpiry}
                  onChange={(e) => setEditDocExpiry(e.target.value)}
                  disabled={editDocSaving}
                />
              </div>
            </div>
            <h4 className="block-title spaced">Metadata del documento</h4>
            <MetadataForm
              fields={editingDoc.category.campos}
              value={editDocDatos}
              onChange={setEditDocDatos}
              disabled={editDocSaving}
              dictionaries={dictionaries}
              emptyMessage="Esta categoría no tiene campos de metadata configurados."
            />
            {editDocError && <div className="error">{editDocError}</div>}
          </div>
        </Modal>
      )}

      {reviewDoc && (
        <AssignReviewModal
          documentoId={reviewDoc.id}
          documentoNombre={reviewDoc.nombre}
          onClose={() => setReviewDoc(null)}
          onDone={(task) => {
            setReviewDoc(null);
            setNotice(
              `Revisión asignada a ${task.asignado_usuario_nombre ?? `la cola ${task.asignado_rol_nombre ?? ''}`}.`,
            );
            void load();
          }}
        />
      )}
      {workflowDoc !== undefined && (
        <StartWorkflowModal
          casoId={caseData.id}
          definicionId={caseData.definicion_id}
          documents={documents}
          presetDocumentId={workflowDoc}
          onClose={() => setWorkflowDoc(undefined)}
          onDone={(instance) => {
            setWorkflowDoc(undefined);
            setNotice(
              `Proceso «${instance.workflow_nombre}» iniciado. Paso actual: ${instance.paso_actual_nombre ?? '—'}.`,
            );
            void load();
          }}
        />
      )}
    </section>
  );
}
