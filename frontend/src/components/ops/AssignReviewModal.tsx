import { useEffect, useState } from 'react';
import { ApiError, apiGet, apiPost } from '../../core/api';
import { toast } from '../../core/toast';
import type { Assignees, Priority, Task } from '../../core/ops';
import { PRIORITY_LABEL } from '../../core/ops';
import { Modal } from '../Modal';
import { AssigneePicker, type AssigneeValue } from './AssigneePicker';

type Props = {
  documentoId: string;
  documentoNombre: string;
  onClose: () => void;
  onDone: (task: Task) => void;
};

export function AssignReviewModal({ documentoId, documentoNombre, onClose, onDone }: Props) {
  const [assignees, setAssignees] = useState<Assignees | null>(null);
  const [who, setWho] = useState<AssigneeValue>({ tipo: 'usuario', id: '' });
  const [prioridad, setPrioridad] = useState<Priority>('media');
  const [vence, setVence] = useState('');
  const [instrucciones, setInstrucciones] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    apiGet<Assignees>('/tasks/assignees')
      .then(setAssignees)
      .catch((err) => setError(err instanceof ApiError ? err.message : String(err)));
  }, []);

  async function submit() {
    if (!who.id) {
      setError('Seleccione el responsable de la revisión.');
      return;
    }
    setSaving(true);
    setError(null);
    try {
      const task = await apiPost<Task>('/tasks/review', {
        documento_id: documentoId,
        asignado_usuario_id: who.tipo === 'usuario' ? who.id : null,
        asignado_rol_id: who.tipo === 'rol' ? who.id : null,
        prioridad,
        vence_en: vence ? new Date(`${vence}T23:59:00`).toISOString() : null,
        instrucciones: instrucciones.trim() || null,
      });
      toast.success(`Revisión de «${documentoNombre}» asignada correctamente.`);
      onDone(task);
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : String(err);
      setError(msg);
      toast.error(msg, 'Error al asignar revisión');
    } finally {
      setSaving(false);
    }
  }

  return (
    <Modal
      kicker="Asignar revisión"
      title={documentoNombre}
      onClose={onClose}
      footer={
        <>
          <button className="ghost" onClick={onClose} disabled={saving}>
            Cancelar
          </button>
          <button className="primary" onClick={() => void submit()} disabled={saving}>
            {saving ? 'Asignando…' : 'Asignar revisión'}
          </button>
        </>
      }
    >
      <div className="form-stack">
        <div>
          <label htmlFor="review-assignee">Responsable</label>
          <AssigneePicker assignees={assignees} value={who} onChange={setWho} idPrefix="review" />
        </div>
        <div className="form-row">
          <div>
            <label htmlFor="review-priority">Prioridad</label>
            <select
              id="review-priority"
              value={prioridad}
              onChange={(e) => setPrioridad(e.target.value as Priority)}
            >
              {(Object.keys(PRIORITY_LABEL) as Priority[]).map((p) => (
                <option key={p} value={p}>
                  {PRIORITY_LABEL[p]}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="review-due">Fecha límite</label>
            <input
              id="review-due"
              type="date"
              value={vence}
              onChange={(e) => setVence(e.target.value)}
            />
          </div>
        </div>
        <div>
          <label htmlFor="review-notes">Instrucciones (opcional)</label>
          <textarea
            id="review-notes"
            rows={3}
            value={instrucciones}
            placeholder="Ej. Verificar vigencia y que el RIF coincida con el expediente"
            onChange={(e) => setInstrucciones(e.target.value)}
          />
        </div>
        {error && <div className="error">{error}</div>}
      </div>
    </Modal>
  );
}
