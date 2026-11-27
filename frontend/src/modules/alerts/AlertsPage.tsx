import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { ApiError, apiGet } from '../../core/api';
import {
  LEVEL_META,
  OCR_TYPE_LABEL,
  REVIEW_LABEL,
  fmtNum,
  type ExpiringItem,
  type ExpiringResponse,
} from '../../core/ops';
import { formatDate } from '../../core/taxonomy';
import { Icon, type IconName } from '../../components/Icon';
import { AssignReviewModal } from '../../components/ops/AssignReviewModal';

const HORIZONS = [15, 30, 60, 90];

const LEVEL_CARDS: {
  key: keyof ExpiringResponse['resumen'];
  label: string;
  icon: IconName;
  tone: string;
}[] = [
  { key: 'vencido', label: 'Vencidos', icon: 'circle-x', tone: 'reject' },
  { key: 'critico', label: 'Vencen en 7 días', icon: 'triangle-alert', tone: 'alert' },
  { key: 'proximo', label: 'Vencen en 8–15 días', icon: 'hourglass', tone: 'alert' },
  { key: 'aviso', label: 'Vencen en 16–30 días', icon: 'calendar', tone: 'progress' },
];

export function AlertsPage() {
  const [dias, setDias] = useState(30);
  const [data, setData] = useState<ExpiringResponse | null>(null);
  const [nivel, setNivel] = useState<ExpiringItem['nivel'] | null>(null);
  const [tipo, setTipo] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [assigning, setAssigning] = useState<ExpiringItem | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setData(await apiGet<ExpiringResponse>(`/alerts/expiring?dias=${dias}`));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err));
    }
  }, [dias]);

  useEffect(() => {
    void load();
  }, [load]);

  const items = useMemo(
    () =>
      (data?.items ?? []).filter(
        (i) => (!nivel || i.nivel === nivel) && (!tipo || (i.ocr_tipo ?? 'otro') === tipo),
      ),
    [data, nivel, tipo],
  );

  return (
    <section>
      <header className="page-head">
        <div>
          <h2>Alertas de vencimiento</h2>
          <p className="sub">
            Documentos vencidos o por vencer. La fecha se toma del OCR (cédula/RIF), de la metadata
            o se fija a mano.
          </p>
        </div>
        <div className="segmented" role="tablist" aria-label="Horizonte">
          {HORIZONS.map((h) => (
            <button
              key={h}
              type="button"
              className={dias === h ? 'on' : ''}
              onClick={() => setDias(h)}
            >
              {h} días
            </button>
          ))}
        </div>
      </header>

      {error && <div className="error">{error}</div>}
      {notice && <div className="notice">{notice}</div>}

      <div className="stat-row">
        {LEVEL_CARDS.map((c) => (
          <button
            key={c.key}
            type="button"
            className={`stat-tile tone-${c.tone}${nivel === c.key ? ' active' : ''}`}
            onClick={() => setNivel(nivel === c.key ? null : c.key)}
            aria-pressed={nivel === c.key}
          >
            <span className="icon-chip">
              <Icon name={c.icon} size={18} />
            </span>
            <span className="stat-value">{data ? fmtNum(data.resumen[c.key] ?? 0) : '—'}</span>
            <span className="stat-label">{c.label}</span>
          </button>
        ))}
      </div>

      <div className="card table-card">
        <div className="table-head">
          <div>
            <h3>Documentos que requieren atención</h3>
            <p className="card-sub">
              {fmtNum(items.length)} documentos
              {data && data.documentos_sin_fecha > 0 && (
                <> · {fmtNum(data.documentos_sin_fecha)} sin fecha de vencimiento registrada</>
              )}
            </p>
          </div>
          <div className="table-tools">
            <div className="status-chips" role="group" aria-label="Tipo">
              {[
                ['', 'Todos'],
                ['cedula', 'Cédula'],
                ['rif', 'RIF'],
                ['otro', 'Otros'],
              ].map(([k, l]) => (
                <button
                  key={k}
                  type="button"
                  className={`status-chip${tipo === k ? ' on' : ''}`}
                  onClick={() => setTipo(k ?? '')}
                >
                  {l}
                </button>
              ))}
            </div>
          </div>
        </div>
        <div className="table-scroll">
          <table className="data">
            <thead>
              <tr>
                <th>Documento</th>
                <th>Expediente</th>
                <th>Vence</th>
                <th className="num">Días</th>
                <th>Nivel</th>
                <th>Revisión</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {items.map((i) => (
                <tr key={i.documento_id}>
                  <td>
                    <div className="cell-main">{i.documento_nombre}</div>
                    <div className="cell-sub">
                      {i.categoria_nombre}
                      {i.ocr_tipo && ` · ${OCR_TYPE_LABEL[i.ocr_tipo] ?? i.ocr_tipo}`}
                      {i.numero_documento && (
                        <>
                          {' · '}
                          <span className="mono">{i.numero_documento}</span>
                        </>
                      )}
                    </div>
                  </td>
                  <td>
                    <Link className="btn-link" to={`/cases/${i.caso_id}`}>
                      <span className="mono">{i.caso_codigo}</span>
                    </Link>
                    <div className="cell-sub">{i.caso_nombre}</div>
                  </td>
                  <td>
                    {formatDate(i.fecha_vencimiento)}
                    <div className="cell-sub">
                      {i.vencimiento_origen === 'ocr'
                        ? 'Leída por OCR'
                        : i.vencimiento_origen === 'manual'
                          ? 'Fijada a mano'
                          : 'Desde metadata'}
                    </div>
                  </td>
                  <td className="num">
                    {i.dias_restantes < 0
                      ? `${Math.abs(i.dias_restantes)} d venc.`
                      : `${i.dias_restantes} d`}
                  </td>
                  <td>
                    <span className={`pill ${LEVEL_META[i.nivel].pill}`}>
                      <span className="dot" />
                      {LEVEL_META[i.nivel].label}
                    </span>
                  </td>
                  <td>
                    <span
                      className={`pill ${REVIEW_LABEL[i.estado_revision]?.pill ?? 'neutral'} subtle`}
                    >
                      {REVIEW_LABEL[i.estado_revision]?.label ?? i.estado_revision}
                    </span>
                  </td>
                  <td className="row-end">
                    {i.tiene_tarea_abierta ? (
                      <span className="muted small">
                        <Icon name="list-checks" size={14} /> Tarea abierta
                      </span>
                    ) : (
                      <button className="ghost" onClick={() => setAssigning(i)}>
                        <Icon name="user-check" size={15} /> Asignar revisión
                      </button>
                    )}
                  </td>
                </tr>
              ))}
              {items.length === 0 && (
                <tr>
                  <td colSpan={7} className="empty">
                    Sin documentos por vencer en los próximos {dias} días.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {assigning && (
        <AssignReviewModal
          documentoId={assigning.documento_id}
          documentoNombre={`${assigning.documento_nombre} · ${assigning.caso_codigo}`}
          onClose={() => setAssigning(null)}
          onDone={(task) => {
            setAssigning(null);
            setNotice(
              `Revisión asignada a ${task.asignado_usuario_nombre ?? `la cola ${task.asignado_rol_nombre}`}.`,
            );
            void load();
          }}
        />
      )}
    </section>
  );
}
