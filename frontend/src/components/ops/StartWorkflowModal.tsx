import { useEffect, useMemo, useState } from 'react';
import { ApiError, apiGet, apiPost } from '../../core/api';
import { toast } from '../../core/toast';
import type { Workflow, WorkflowInstance } from '../../core/ops';
import type { DocumentRecord } from '../../core/taxonomy';
import { Modal } from '../Modal';
import { FlowPreview } from './FlowPreview';

type Props = {
  casoId: string;
  definicionId: string;
  documents: DocumentRecord[];
  presetDocumentId?: string | null;
  onClose: () => void;
  onDone: (instance: WorkflowInstance) => void;
};

export function StartWorkflowModal({
  casoId,
  definicionId,
  documents,
  presetDocumentId,
  onClose,
  onDone,
}: Props) {
  const [workflows, setWorkflows] = useState<Workflow[]>([]);
  const [workflowId, setWorkflowId] = useState('');
  const [documentoId, setDocumentoId] = useState(presetDocumentId ?? '');
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    apiGet<Workflow[]>('/workflows')
      .then((all) => {
        const usable = all.filter(
          (w) => w.activo && (!w.definicion_caso_id || w.definicion_caso_id === definicionId),
        );
        setWorkflows(usable);
        if (usable[0]) setWorkflowId(usable[0].id);
      })
      .catch((err) => setError(err instanceof ApiError ? err.message : String(err)));
  }, [definicionId]);

  const selected = useMemo(
    () => workflows.find((w) => w.id === workflowId),
    [workflows, workflowId],
  );

  async function submit() {
    if (!workflowId) return;
    setSaving(true);
    setError(null);
    try {
      const instance = await apiPost<WorkflowInstance>('/workflows/instances', {
        workflow_id: workflowId,
        caso_id: casoId,
        documento_id: documentoId || null,
      });
      toast.success(`Workflow «${instance.workflow_nombre}» iniciado correctamente.`);
      onDone(instance);
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : String(err);
      setError(msg);
      toast.error(msg, 'Error al iniciar workflow');
    } finally {
      setSaving(false);
    }
  }

  return (
    <Modal
      kicker="Iniciar proceso"
      title="Workflow sobre el expediente"
      onClose={onClose}
      wide
      footer={
        <>
          <button className="ghost" onClick={onClose} disabled={saving}>
            Cancelar
          </button>
          <button
            className="primary"
            onClick={() => void submit()}
            disabled={saving || !workflowId}
          >
            {saving ? 'Iniciando…' : 'Iniciar proceso'}
          </button>
        </>
      }
    >
      <div className="form-stack">
        <div className="form-row">
          <div>
            <label htmlFor="wf-select">Workflow</label>
            <select
              id="wf-select"
              value={workflowId}
              onChange={(e) => setWorkflowId(e.target.value)}
            >
              {workflows.length === 0 && <option value="">No hay workflows activos</option>}
              {workflows.map((w) => (
                <option key={w.id} value={w.id}>
                  {w.nombre} · v{w.version}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="wf-doc">Documento (opcional)</label>
            <select
              id="wf-doc"
              value={documentoId}
              onChange={(e) => setDocumentoId(e.target.value)}
            >
              <option value="">Todo el expediente</option>
              {documents.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.nombre} · {d.categoria_nombre}
                </option>
              ))}
            </select>
          </div>
        </div>
        {selected && (
          <>
            {selected.descripcion && <p className="muted small">{selected.descripcion}</p>}
            <FlowPreview steps={selected.pasos} start={selected.paso_inicial} />
          </>
        )}
        {error && <div className="error">{error}</div>}
      </div>
    </Modal>
  );
}
