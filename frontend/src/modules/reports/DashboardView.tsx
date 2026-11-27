import { useEffect, useState } from 'react';
import { ApiError, apiGet } from '../../core/api';
import { fmtNum, type Dashboard } from '../../core/ops';
import { Icon, type IconName } from '../../components/Icon';
import { AreaChart } from '../../components/charts/AreaChart';
import { DonutChart } from '../../components/charts/DonutChart';
import { BarList } from '../../components/charts/BarList';

type Tile = { icon: IconName; tone: string; value: string; label: string; foot?: string };

function Tiles({ tiles }: { tiles: Tile[] }) {
  return (
    <div className="kpi-grid">
      {tiles.map((t, i) => (
        <article
          key={t.label}
          className={`kpi tone-${t.tone}`}
          style={{ ['--i' as string]: String(i) }}
        >
          <div className="kpi-top">
            <span className="icon-circle">
              <Icon name={t.icon} />
            </span>
          </div>
          <span className="figure">{t.value}</span>
          <span className="label">{t.label}</span>
          {t.foot && <span className="amount">{t.foot}</span>}
        </article>
      ))}
    </div>
  );
}

const pct = (n: number) => `${n.toLocaleString('es-VE', { maximumFractionDigits: 1 })}%`;
const monthLabel = (iso: string) =>
  new Date(`${iso}T00:00:00`).toLocaleDateString('es-VE', { month: 'short', year: '2-digit' });
const dayLabel = (iso: string) =>
  new Date(`${iso}T00:00:00`).toLocaleDateString('es-VE', { day: '2-digit', month: 'short' });

export function DashboardView({ mode }: { mode: 'estrategico' | 'operativo' }) {
  const [dias, setDias] = useState(30);
  const [data, setData] = useState<Dashboard | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [revisionFocus, setRevisionFocus] = useState<string | null>(null);

  useEffect(() => {
    apiGet<Dashboard>(`/reports/dashboard?dias=${dias}`)
      .then(setData)
      .catch((err) => setError(err instanceof ApiError ? err.message : String(err)));
  }, [dias]);

  if (error) return <div className="error">{error}</div>;
  if (!data) return <p className="empty">Calculando indicadores…</p>;

  if (mode === 'estrategico') {
    const e = data.estrategico;
    return (
      <>
        <Tiles
          tiles={[
            {
              icon: 'folder',
              tone: 'total',
              value: fmtNum(e.expedientes_activos),
              label: 'Expedientes activos',
              foot: `${fmtNum(e.expedientes_total)} en total`,
            },
            {
              icon: 'target',
              tone: 'ok',
              value: pct(e.pct_expedientes_completos),
              label: 'Expedientes completos',
              foot: `${fmtNum(e.expedientes_completos)} con todas sus categorías`,
            },
            {
              icon: 'circle-check',
              tone: 'ok',
              value: pct(e.pct_documentos_aprobados),
              label: 'Documentos aprobados',
              foot: `${fmtNum(e.documentos_aprobados)} de ${fmtNum(e.documentos_total)}`,
            },
            {
              icon: 'triangle-alert',
              tone: 'alert',
              value: fmtNum(e.documentos_vencidos),
              label: 'Documentos vencidos',
              foot: `${fmtNum(e.documentos_por_vencer_30d)} vencen en 30 días`,
            },
          ]}
        />
        <div className="dash-grid">
          <article className="card chart-card span-2">
            <header className="card-head">
              <div>
                <h3 className="block-title">Crecimiento del repositorio</h3>
                <p className="card-sub">
                  Documentos cargados por mes · {e.almacenamiento_mb.toLocaleString('es-VE')} MB
                  almacenados
                </p>
              </div>
            </header>
            <AreaChart
              labels={e.crecimiento_mensual.map((m) => monthLabel(m.mes))}
              series={[
                {
                  key: 'docs',
                  label: 'Documentos',
                  color: '#0d9488',
                  values: e.crecimiento_mensual.map((m) => m.documentos),
                },
              ]}
              height={280}
            />
          </article>
          <article className="card chart-card">
            <header className="card-head">
              <div>
                <h3 className="block-title">Estado de revisión</h3>
                <p className="card-sub">Todos los documentos del tenant</p>
              </div>
            </header>
            <DonutChart
              slices={[
                {
                  key: 'aprobado',
                  label: 'Aprobados',
                  value: e.documentos_aprobados,
                  color: '#1baf7a',
                },
                {
                  key: 'en_revision',
                  label: 'En revisión',
                  value: e.documentos_en_revision,
                  color: '#2a78d6',
                },
                {
                  key: 'pendiente',
                  label: 'Sin revisar',
                  value: e.documentos_pendientes,
                  color: '#94a3b8',
                },
                {
                  key: 'rechazado',
                  label: 'Rechazados',
                  value: e.documentos_rechazados,
                  color: '#dc2626',
                },
              ]}
              active={revisionFocus}
              onSelect={setRevisionFocus}
              centerLabel="Documentos"
            />
          </article>
          <article className="card chart-card span-3">
            <header className="card-head">
              <div>
                <h3 className="block-title">Completitud por definición de caso</h3>
                <p className="card-sub">
                  Promedio de categorías con documento por expediente activo
                </p>
              </div>
            </header>
            {e.completitud_por_definicion.length === 0 ? (
              <p className="empty">Sin expedientes activos.</p>
            ) : (
              <BarList
                items={e.completitud_por_definicion.map((c) => ({
                  key: c.definicion,
                  label: c.definicion,
                  value: Math.round(c.completitud_media),
                  hint: `${fmtNum(c.expedientes)} expedientes · ${fmtNum(c.completos)} completos (${pct(c.pct_completos)})`,
                }))}
              />
            )}
          </article>
        </div>
      </>
    );
  }

  const o = data.operativo;
  const maxCarga = Math.max(1, ...o.carga_por_responsable.map((c) => c.abiertas));
  return (
    <>
      <div className="toolbar end">
        <div className="segmented" role="tablist" aria-label="Período">
          {[7, 30, 90].map((d) => (
            <button
              key={d}
              type="button"
              className={dias === d ? 'on' : ''}
              onClick={() => setDias(d)}
            >
              {d} d
            </button>
          ))}
        </div>
      </div>
      <Tiles
        tiles={[
          {
            icon: 'inbox',
            tone: 'total',
            value: fmtNum(o.tareas_abiertas),
            label: 'Tareas abiertas',
            foot: `${fmtNum(o.tareas_sin_asignar)} en colas sin tomar`,
          },
          {
            icon: 'triangle-alert',
            tone: 'alert',
            value: fmtNum(o.tareas_vencidas),
            label: 'Fuera de SLA',
            foot: 'Tareas abiertas con fecha límite vencida',
          },
          {
            icon: 'target',
            tone: 'ok',
            value: pct(o.pct_cumplimiento_sla),
            label: 'Cumplimiento de SLA',
            foot: `${fmtNum(o.tareas_completadas)} tareas cerradas en ${o.dias} d`,
          },
          {
            icon: 'clock',
            tone: 'neutral',
            value: `${o.horas_promedio_resolucion.toLocaleString('es-VE')} h`,
            label: 'Tiempo medio de resolución',
            foot: 'Desde la asignación hasta el cierre',
          },
        ]}
      />
      <div className="dash-grid">
        <article className="card chart-card span-2">
          <header className="card-head">
            <div>
              <h3 className="block-title">Actividad diaria</h3>
              <p className="card-sub">
                Documentos cargados y tareas cerradas · últimos {o.dias} días
              </p>
            </div>
          </header>
          <AreaChart
            labels={o.actividad_diaria.map((d) => dayLabel(d.fecha))}
            series={[
              {
                key: 'cargas',
                label: 'Cargas',
                color: '#0d9488',
                values: o.actividad_diaria.map((d) => d.cargas),
              },
              {
                key: 'tareas',
                label: 'Tareas cerradas',
                color: '#2a78d6',
                values: o.actividad_diaria.map((d) => d.tareas_completadas),
              },
            ]}
            height={280}
          />
        </article>
        <article className="card chart-card">
          <header className="card-head">
            <div>
              <h3 className="block-title">Procesos</h3>
              <p className="card-sub">Instancias de workflow</p>
            </div>
          </header>
          <div className="mini-stats">
            <div>
              <span className="mini-value">{fmtNum(o.procesos.en_curso)}</span>
              <span className="mini-label">En curso</span>
            </div>
            <div>
              <span className="mini-value">{fmtNum(o.procesos.completados)}</span>
              <span className="mini-label">Completados</span>
            </div>
            <div>
              <span className="mini-value">{fmtNum(o.procesos.cancelados)}</span>
              <span className="mini-label">Cancelados</span>
            </div>
          </div>
          <h4 className="section-title">Dónde se acumulan</h4>
          {o.procesos_por_paso.length === 0 ? (
            <p className="muted small">Sin procesos en curso.</p>
          ) : (
            <ul className="bottlenecks">
              {o.procesos_por_paso.map((p) => (
                <li key={`${p.workflow}-${p.paso}`}>
                  <span>
                    <strong>{p.paso}</strong>
                    <span className="muted small"> · {p.workflow}</span>
                  </span>
                  <span className="mono">{fmtNum(p.en_curso)}</span>
                </li>
              ))}
            </ul>
          )}
        </article>
        <article className="card chart-card span-3">
          <header className="card-head">
            <div>
              <h3 className="block-title">Carga por responsable</h3>
              <p className="card-sub">Tareas abiertas y fuera de SLA</p>
            </div>
          </header>
          {o.carga_por_responsable.length === 0 ? (
            <p className="empty">Sin tareas abiertas.</p>
          ) : (
            <ul className="load-list">
              {o.carga_por_responsable.map((c) => (
                <li key={c.responsable}>
                  <span className="load-name">{c.responsable}</span>
                  <span className="load-bar">
                    <span style={{ width: `${(100 * c.abiertas) / maxCarga}%` }} />
                    {c.vencidas > 0 && (
                      <span
                        className="late"
                        style={{ width: `${(100 * c.vencidas) / maxCarga}%` }}
                      />
                    )}
                  </span>
                  <span className="load-num mono">{fmtNum(c.abiertas)}</span>
                  <span className={`load-late ${c.vencidas ? 'bad' : ''}`}>
                    {c.vencidas ? `▲ ${fmtNum(c.vencidas)} fuera de SLA` : 'Al día'}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </article>
      </div>
    </>
  );
}
