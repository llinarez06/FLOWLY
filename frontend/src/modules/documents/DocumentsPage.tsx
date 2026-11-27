import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { apiDelete, apiGet, ApiError, download as downloadBlob } from '../../core/api';
import { toast } from '../../core/toast';
import {
  formatBytes,
  formatDateTime,
  type DocumentRecord,
} from '../../core/taxonomy';
import { Icon } from '../../components/Icon';
import {
  DocumentViewerModal,
  fromDocumentRecord,
} from '../../components/ops/DocumentViewerModal';

export function DocumentsPage() {
  const [documents, setDocuments] = useState<DocumentRecord[]>([]);
  const [query, setQuery] = useState('');
  const [viewingDoc, setViewingDoc] = useState<DocumentRecord | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setError(null);
    try {
      setDocuments(await apiGet<DocumentRecord[]>('/documents'));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err));
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const filtered = useMemo(() => {
    const term = query.trim().toLowerCase();
    if (!term) return documents;
    return documents.filter((document) =>
      [document.nombre, document.file_name, document.caso_codigo, document.categoria_nombre].some(
        (value) => value.toLowerCase().includes(term),
      ),
    );
  }, [documents, query]);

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

  return (
    <section>
      <header className="page-head">
        <div>
          <h2>Documentos</h2>
          <p className="sub">Todos los archivos cargados en los casos del tenant.</p>
        </div>
      </header>

      <div className="filters">
        <div className="field" style={{ flex: 1, maxWidth: 420 }}>
          <label htmlFor="doc-search">Búsqueda</label>
          <input
            id="doc-search"
            value={query}
            placeholder="Documento, archivo, caso o categoría…"
            onChange={(e) => setQuery(e.target.value)}
          />
        </div>
      </div>

      <div className="card table-card">
        <table className="data">
          <thead>
            <tr>
              <th>Documento</th>
              <th>Archivo</th>
              <th>Caso</th>
              <th>Categoría</th>
              <th className="num">Tamaño</th>
              <th>Cargado</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {filtered.map((document) => (
              <tr
                key={document.id}
                className="row-click"
                onClick={() => setViewingDoc(document)}
              >
                <td>
                  <button
                    type="button"
                    className="cell-link"
                    onClick={(e) => {
                      e.stopPropagation();
                      setViewingDoc(document);
                    }}
                  >
                    <span className="cell-main">{document.nombre}</span>
                  </button>
                </td>
                <td className="cell-sub">{document.file_name}</td>
                <td
                  className="num"
                  style={{ textAlign: 'left' }}
                  onClick={(e) => e.stopPropagation()}
                >
                  <Link to={`/cases/${document.caso_id}`} className="btn-link">
                    {document.caso_codigo}
                  </Link>
                </td>
                <td>{document.categoria_nombre}</td>
                <td className="num">{formatBytes(document.size_bytes)}</td>
                <td>{formatDateTime(document.created_at)}</td>
                <td style={{ textAlign: 'right' }} onClick={(e) => e.stopPropagation()}>
                  <div className="row-actions">
                    <button
                      type="button"
                      className="ghost"
                      title="Ver documento"
                      aria-label={`Ver ${document.nombre}`}
                      onClick={() => setViewingDoc(document)}
                    >
                      <Icon name="eye" size={16} />
                    </button>
                    <button
                      type="button"
                      className="ghost"
                      title="Descargar"
                      aria-label={`Descargar ${document.nombre}`}
                      onClick={() => void downloadDocument(document)}
                    >
                      <Icon name="download" size={16} />
                    </button>
                    <button
                      type="button"
                      className="ghost danger-text"
                      title="Eliminar"
                      aria-label={`Eliminar ${document.nombre}`}
                      onClick={() => void deleteDocument(document)}
                    >
                      <Icon name="x" size={16} />
                    </button>
                  </div>
                </td>
              </tr>
            ))}
            {filtered.length === 0 && (
              <tr>
                <td colSpan={7} className="empty">
                  Sin documentos para mostrar.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
      {viewingDoc && (
        <DocumentViewerModal
          item={fromDocumentRecord(viewingDoc)}
          autoEditOnExpired={false}
          onClose={() => setViewingDoc(null)}
          onUpdated={() => void load()}
        />
      )}
      {error && <div className="error">{error}</div>}
    </section>
  );
}
