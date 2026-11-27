import { useEffect, useRef, useState } from 'react';
import { ApiError, apiForm, apiGet, download } from '../../core/api';
import { toast } from '../../core/toast';
import {
  OCR_TYPE_LABEL,
  PREVIEWABLE_MIME,
  REVIEW_LABEL,
  isoDayFromToday,
  type DocumentVersion,
  type ExpiringItem,
  type VigenciaEstado,
} from '../../core/ops';
import {
  formatBytes,
  formatDate,
  formatDateTime,
  type DocumentRecord,
  type OcrResult,
} from '../../core/taxonomy';
import { Icon } from '../Icon';
import { Modal } from '../Modal';

export type ViewerDocument = {
  documento_id: string;
  documento_nombre: string;
  file_name: string;
  mime_type: string;
  size_bytes?: number | null;
  version: number;
  categoria_nombre: string;
  caso_id: string;
  caso_codigo: string;
  caso_nombre?: string | null;
  fecha_vencimiento: string | null;
  vencimiento_origen: string | null;
  dias_restantes: number | null;
  estado_revision: string;
  ocr_tipo: string | null;
  numero_documento: string | null;
  created_at?: string | null;
};

/** Adapta un `DocumentRecord` (de categorías o del listado general) al visor en pop-up. */
export function fromDocumentRecord(doc: DocumentRecord, caseName?: string): ViewerDocument {
  const expiry = doc.fecha_vencimiento ?? null;
  const dias = expiry
    ? Math.round(
        (new Date(`${expiry}T00:00:00`).getTime() -
          new Date(`${isoDayFromToday(0)}T00:00:00`).getTime()) /
          86_400_000,
      )
    : null;
  const ocrNum =
    doc.ocr_datos && 'numero' in doc.ocr_datos && typeof doc.ocr_datos.numero === 'string'
      ? doc.ocr_datos.numero
      : null;
  return {
    documento_id: doc.id,
    documento_nombre: doc.nombre,
    file_name: doc.file_name,
    mime_type: doc.mime_type,
    size_bytes: doc.size_bytes,
    version: doc.version ?? 1,
    categoria_nombre: doc.categoria_nombre,
    caso_id: doc.caso_id,
    caso_codigo: doc.caso_codigo,
    caso_nombre: caseName ?? null,
    fecha_vencimiento: expiry,
    vencimiento_origen: doc.vencimiento_origen ?? null,
    dias_restantes: dias,
    estado_revision: doc.estado_revision,
    ocr_tipo: doc.ocr_tipo ?? null,
    numero_documento: ocrNum,
    created_at: doc.created_at,
  };
}

type Props = {
  item: ViewerDocument | ExpiringItem;
  estado?: VigenciaEstado;
  pill?: string;
  /** Cuando es true (por defecto), abre el formulario de actualización si el documento está vencido. */
  autoEditOnExpired?: boolean;
  onClose: () => void;
  /** Se llama tras subir la nueva versión, para refrescar la tabla o categoría. */
  onUpdated: () => void;
};

type Preview =
  | { status: 'loading' }
  | { status: 'ready'; url: string; kind: 'image' | 'pdf' }
  | { status: 'unsupported' }
  | { status: 'error'; message: string };

const ACCEPT = '.pdf,.png,.jpg,.jpeg,.webp';

function previewKind(mime: string): 'image' | 'pdf' | null {
  if (mime === 'application/pdf') return 'pdf';
  if (mime.startsWith('image/') && PREVIEWABLE_MIME.includes(mime)) return 'image';
  return null;
}

function errorText(err: unknown): string {
  if (err instanceof ApiError) {
    if (err.status === 403)
      return 'No tiene permiso para esta acción. Pida al administrador el permiso correspondiente de Documentos.';
    return err.message;
  }
  return String(err);
}

function daysLabel(dias: number): string {
  if (dias < 0) return `Venció hace ${Math.abs(dias)} ${Math.abs(dias) === 1 ? 'día' : 'días'}`;
  if (dias === 0) return 'Vence hoy';
  return `Vence en ${dias} ${dias === 1 ? 'día' : 'días'}`;
}

/**
 * Pop-up visor de documentos: muestra el archivo vigente (imagen o PDF) sin
 * necesidad de descargarlo, junto con su metadata, historial de versiones y la
 * opción de subir una versión renovada.
 */
export function DocumentViewerModal({
  item,
  estado,
  pill,
  autoEditOnExpired = true,
  onClose,
  onUpdated,
}: Props) {
  const [doc, setDoc] = useState<ViewerDocument>(item);
  const [preview, setPreview] = useState<Preview>({ status: 'loading' });
  const [versions, setVersions] = useState<DocumentVersion[]>([]);
  const [editing, setEditing] = useState(
    autoEditOnExpired && item.dias_restantes !== null && item.dias_restantes < 0,
  );
  const [file, setFile] = useState<File | null>(null);
  const [filePreview, setFilePreview] = useState<{ url: string; kind: 'image' | 'pdf' } | null>(
    null,
  );
  const [expiry, setExpiry] = useState('');
  const [ocr, setOcr] = useState<OcrResult | null>(null);
  const [ocrBusy, setOcrBusy] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const minDate = isoDayFromToday(1);

  // Archivo vigente: se vuelve a pedir cuando cambia la versión.
  useEffect(() => {
    const kind = previewKind(doc.mime_type);
    if (!kind) {
      setPreview({ status: 'unsupported' });
      return;
    }
    let url: string | null = null;
    let cancelled = false;
    setPreview({ status: 'loading' });
    download(`/documents/${doc.documento_id}/preview`)
      .then((blob) => {
        if (cancelled) return;
        const typedBlob = blob.type ? blob : new Blob([blob], { type: doc.mime_type });
        url = URL.createObjectURL(typedBlob);
        setPreview({ status: 'ready', url, kind });
      })
      .catch((err) => {
        if (!cancelled) setPreview({ status: 'error', message: errorText(err) });
      });
    return () => {
      cancelled = true;
      if (url) URL.revokeObjectURL(url);
    };
  }, [doc.documento_id, doc.version, doc.mime_type]);

  useEffect(() => {
    apiGet<DocumentVersion[]>(`/documents/${doc.documento_id}/versions`)
      .then(setVersions)
      .catch(() => setVersions([]));
  }, [doc.documento_id, doc.version]);

  // Vista previa local del archivo nuevo antes de subirlo.
  useEffect(() => {
    if (!file) {
      setFilePreview(null);
      return;
    }
    const kind = previewKind(file.type);
    if (!kind) {
      setFilePreview(null);
      return;
    }
    const url = URL.createObjectURL(file);
    setFilePreview({ url, kind });
    return () => URL.revokeObjectURL(url);
  }, [file]);

  function pickFile(next: File | null) {
    setFile(next);
    setOcr(null);
    setError(null);
  }

  async function readOcr() {
    if (!file) return;
    setOcrBusy(true);
    setError(null);
    try {
      const form = new FormData();
      form.append('file', file);
      const result = await apiForm<OcrResult>('/ocr/preview', form);
      setOcr(result);
      if (result.fecha_vencimiento && result.fecha_vencimiento >= minDate) {
        setExpiry(result.fecha_vencimiento);
      }
    } catch (err) {
      setError(errorText(err));
    } finally {
      setOcrBusy(false);
    }
  }

  async function submit() {
    if (!file) {
      setError('Seleccione el archivo actualizado del documento.');
      return;
    }
    if (!expiry || expiry < minDate) {
      setError('Indique una fecha de vencimiento posterior a hoy.');
      return;
    }
    setSaving(true);
    setError(null);
    try {
      const form = new FormData();
      form.append('file', file);
      form.append('fecha_vencimiento', expiry);
      const updated = await apiForm<{
        version: number;
        file_name: string;
        mime_type: string;
        fecha_vencimiento: string;
        estado_revision: string;
        vencimiento_origen: string | null;
      }>(`/documents/${doc.documento_id}/replace`, form);
      const dias = Math.round(
        (new Date(`${updated.fecha_vencimiento}T00:00:00`).getTime() -
          new Date(`${isoDayFromToday(0)}T00:00:00`).getTime()) /
          86_400_000,
      );
      setDoc({
        ...doc,
        version: updated.version,
        file_name: updated.file_name,
        mime_type: updated.mime_type,
        fecha_vencimiento: updated.fecha_vencimiento,
        vencimiento_origen: updated.vencimiento_origen,
        estado_revision: updated.estado_revision,
        dias_restantes: dias,
        ocr_tipo: null,
        numero_documento: null,
      });
      const msg = `Documento actualizado a la versión ${updated.version}, vigente hasta el ${formatDate(updated.fecha_vencimiento)}. La versión anterior quedó en el historial.`;
      setNotice(msg);
      toast.success(msg);
      setEditing(false);
      setFile(null);
      setExpiry('');
      setOcr(null);
      if (fileRef.current) fileRef.current.value = '';
      onUpdated();
    } catch (err) {
      const msg = errorText(err);
      setError(msg);
      toast.error(msg, 'Error al actualizar documento');
    } finally {
      setSaving(false);
    }
  }

  async function downloadVersion(path: string, name: string) {
    try {
      const blob = await download(path);
      const url = URL.createObjectURL(blob);
      const link = window.document.createElement('a');
      link.href = url;
      link.download = name;
      link.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(errorText(err));
    }
  }

  const updatedNow = doc.version !== item.version;
  const reviewMeta = REVIEW_LABEL[doc.estado_revision] ?? {
    label: doc.estado_revision,
    pill: 'neutral',
  };
  let shownLabel: string;
  let shownPill: string;
  if (doc.dias_restantes !== null) {
    if (updatedNow) {
      shownLabel = doc.dias_restantes <= 30 ? 'Por vencer' : 'Vigente';
      shownPill = doc.dias_restantes <= 30 ? 'alert' : 'ok';
    } else if (estado && pill) {
      shownLabel = estado;
      shownPill = pill;
    } else if (doc.dias_restantes < 0) {
      shownLabel = 'Vencido';
      shownPill = 'reject';
    } else if (doc.estado_revision === 'en_revision') {
      shownLabel = 'En trámite';
      shownPill = 'progress';
    } else if (doc.dias_restantes <= 30) {
      shownLabel = 'Por vencer';
      shownPill = 'alert';
    } else {
      shownLabel = 'Vigente';
      shownPill = 'ok';
    }
  } else {
    shownLabel = reviewMeta.label;
    shownPill = reviewMeta.pill;
  }
  const showNew = editing && filePreview;

  return (
    <Modal
      kicker={`${doc.caso_codigo} · ${doc.categoria_nombre}`}
      title={doc.documento_nombre}
      onClose={onClose}
      wide
      footer={
        editing ? (
          <>
            <button type="button" className="ghost" onClick={() => setEditing(false)}>
              Cancelar
            </button>
            <button type="button" className="primary" onClick={submit} disabled={saving}>
              {saving ? 'Guardando…' : 'Guardar nueva versión'}
            </button>
          </>
        ) : (
          <>
            <button
              type="button"
              className="ghost btn-inline"
              onClick={() =>
                downloadVersion(`/documents/${doc.documento_id}/download`, doc.file_name)
              }
            >
              <Icon name="download" size={15} /> Descargar
            </button>
            <button
              type="button"
              className="primary btn-inline"
              onClick={() => {
                setEditing(true);
                setNotice(null);
              }}
            >
              <Icon name="upload" size={15} /> Actualizar documento
            </button>
          </>
        )
      }
    >
      <div className="docview">
        <div className="docview-stage">
          {showNew ? (
            <>
              <span className="docview-tag new">Archivo nuevo · sin guardar</span>
              {filePreview.kind === 'image' ? (
                <img src={filePreview.url} alt={`Nuevo archivo de ${doc.documento_nombre}`} />
              ) : (
                <iframe
                  src={`${filePreview.url}#navpanes=0&view=FitH`}
                  title="Vista previa del archivo nuevo"
                />
              )}
            </>
          ) : preview.status === 'ready' ? (
            <>
              <span className="docview-tag">Versión {doc.version} · vigente en el sistema</span>
              {preview.kind === 'image' ? (
                <img src={preview.url} alt={`Documento ${doc.documento_nombre}`} />
              ) : (
                <iframe
                  src={`${preview.url}#navpanes=0&view=FitH`}
                  title={`Documento ${doc.documento_nombre}`}
                />
              )}
            </>
          ) : (
            <div className="docview-empty">
              <Icon name={preview.status === 'loading' ? 'loader' : 'file-text'} size={28} />
              <p>
                {preview.status === 'loading'
                  ? 'Cargando documento…'
                  : preview.status === 'unsupported'
                    ? 'Este formato no se puede mostrar aquí. Use «Descargar» para abrirlo.'
                    : preview.message}
              </p>
              <span className="muted small">{doc.file_name}</span>
            </div>
          )}
        </div>

        <aside className="docview-side">
          {notice && <p className="notice">{notice}</p>}

          <div className="docview-status">
            <span className={`pill ${shownPill}`}>
              <span className="dot" />
              {shownLabel}
            </span>
            {doc.dias_restantes !== null ? (
              <span className={`docview-days ${doc.dias_restantes < 0 ? 'late' : ''}`}>
                {daysLabel(doc.dias_restantes)}
              </span>
            ) : (
              <span className="muted small">Sin vencimiento</span>
            )}
          </div>

          <dl className="docview-facts">
            <div>
              <dt>Vencimiento</dt>
              <dd>
                {doc.fecha_vencimiento ? (
                  <>
                    {formatDate(doc.fecha_vencimiento)}
                    {doc.vencimiento_origen && (
                      <span className="muted small"> · {doc.vencimiento_origen}</span>
                    )}
                  </>
                ) : (
                  <span className="muted">Sin fecha registrada</span>
                )}
              </dd>
            </div>
            <div>
              <dt>Expediente</dt>
              <dd>
                {doc.caso_nombre ? (
                  <>
                    {doc.caso_nombre}
                    <span className="muted small"> · {doc.caso_codigo}</span>
                  </>
                ) : (
                  <span className="mono">{doc.caso_codigo}</span>
                )}
              </dd>
            </div>
            {doc.numero_documento && (
              <div>
                <dt>{OCR_TYPE_LABEL[doc.ocr_tipo ?? ''] ?? 'Número'}</dt>
                <dd className="mono">{doc.numero_documento}</dd>
              </div>
            )}
            {doc.size_bytes != null && (
              <div>
                <dt>Tamaño</dt>
                <dd>{formatBytes(doc.size_bytes)}</dd>
              </div>
            )}
            <div>
              <dt>Archivo</dt>
              <dd className="docview-file">
                {doc.file_name}
                <span className="muted small"> · versión {doc.version}</span>
              </dd>
            </div>
          </dl>

          {editing ? (
            <div className="docview-form">
              <h4>Actualizar documento</h4>
              <p className="muted small">
                Suba el documento renovado y su nueva fecha de vencimiento. El archivo actual se
                conserva como versión {doc.version} en el historial.
              </p>
              <div className="field">
                <label htmlFor="docview-file">Archivo actualizado</label>
                <input
                  id="docview-file"
                  ref={fileRef}
                  type="file"
                  accept={ACCEPT}
                  onChange={(e) => pickFile(e.target.files?.[0] ?? null)}
                />
              </div>
              {file && (
                <div className="docview-ocr">
                  <button
                    type="button"
                    className="ghost btn-inline"
                    onClick={readOcr}
                    disabled={ocrBusy}
                  >
                    <Icon name={ocrBusy ? 'loader' : 'sparkles'} size={15} />
                    {ocrBusy ? 'Leyendo…' : 'Leer fecha con OCR'}
                  </button>
                  {file && <span className="muted small">{formatBytes(file.size)}</span>}
                </div>
              )}
              {ocr && (
                <p
                  className={`small ${
                    ocr.fecha_vencimiento && ocr.fecha_vencimiento >= minDate
                      ? 'ok-text'
                      : 'warn-text'
                  }`}
                >
                  {ocr.fecha_vencimiento
                    ? ocr.fecha_vencimiento >= minDate
                      ? `OCR (${OCR_TYPE_LABEL[ocr.tipo] ?? 'documento'}): vence el ${formatDate(ocr.fecha_vencimiento)}. Revise la fecha antes de guardar.`
                      : `El OCR leyó ${formatDate(ocr.fecha_vencimiento)}, que ya no está vigente. Verifique que subió el documento renovado.`
                    : 'El OCR no encontró la fecha de vencimiento; escríbala manualmente.'}
                </p>
              )}
              <div className="field">
                <label htmlFor="docview-expiry">Nueva fecha de vencimiento</label>
                <input
                  id="docview-expiry"
                  type="date"
                  min={minDate}
                  value={expiry}
                  onChange={(e) => setExpiry(e.target.value)}
                />
              </div>
              {error && <p className="error">{error}</p>}
            </div>
          ) : (
            <>
              {error && <p className="error">{error}</p>}
              {versions.length > 0 && (
                <div className="docview-history">
                  <h4>
                    <Icon name="history" size={15} /> Versiones anteriores
                  </h4>
                  <ul>
                    {versions.map((v) => (
                      <li key={v.id}>
                        <div>
                          <span className="cell-main">
                            Versión {v.version} · {v.file_name}
                          </span>
                          <span className="cell-sub">
                            {v.fecha_vencimiento
                              ? `Vencía ${formatDate(v.fecha_vencimiento)}`
                              : 'Sin vencimiento'}{' '}
                            · reemplazada {formatDateTime(v.reemplazado_at)}
                          </span>
                        </div>
                        <button
                          type="button"
                          className="icon-btn"
                          aria-label={`Descargar versión ${v.version}`}
                          title="Descargar"
                          onClick={() =>
                            downloadVersion(
                              `/documents/${doc.documento_id}/versions/${v.version}/download`,
                              v.file_name,
                            )
                          }
                        >
                          <Icon name="download" size={15} />
                        </button>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </>
          )}
        </aside>
      </div>
    </Modal>
  );
}
