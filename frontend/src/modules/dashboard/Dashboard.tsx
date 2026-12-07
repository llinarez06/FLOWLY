/**
 * Panel de control — dashboard analítico interactivo alimentado 100% desde la API
 * del tenant activo (sin datos de demostración ni valores hardcodeados).
 */
import { useCallback, useEffect, useMemo, useState, type CSSProperties } from 'react';
import { Link } from 'react-router-dom';
import { Icon, type IconName } from '../../components/Icon';
import { useAuth } from '../../core/auth';
import { ApiError, apiGet } from '../../core/api';
import { vigenciaEstado, type ExpiringItem, type ExpiringResponse } from '../../core/ops';
import { DocumentViewerModal } from '../../components/ops/DocumentViewerModal';
import { Sparkline } from '../../components/charts/Sparkline';
import { AreaChart, type Series } from '../../components/charts/AreaChart';
import { DonutChart } from '../../components/charts/DonutChart';
import { BarList } from '../../components/charts/BarList';

type Period = '7d' | '30d' | '90d';
type Estado = 'Vigente' | 'Por vencer' | 'Vencido' | 'En trámite';

const PERIODS: { key: Period; days: number; label: string; long: string }[] = [
  { key: '7d', days: 7, label: '7 d', long: 'últimos 7 días' },
  { key: '30d', days: 30, label: '30 d', long: 'últimos 30 días' },
  { key: '90d', days: 90, label: '90 d', long: 'últimos 90 días' },
];

const ESTADOS: { key: Estado; color: string; pill: string }[] = [
  { key: 'Vigente', color: '#1baf7a', pill: 'ok' },
  { key: 'Por vencer', color: '#e0a020', pill: 'alert' },
  { key: 'Vencido', color: '#dc2626', pill: 'reject' },
  { key: 'En trámite', color: '#2a78d6', pill: 'progress' },
];

type DashboardApi = {
  generado_en: string;
  estrategico: {
    expedientes_total: number;
    expedientes_activos: number;
    expedientes_completos: number;
    pct_expedientes_completos: number;
    documentos_total: number;
    documentos_aprobados: number;
    pct_documentos_aprobados: number;
    documentos_rechazados: number;
    documentos_en_revision: number;
    documentos_pendientes: number;
    documentos_vencidos: number;
    documentos_por_vencer_30d: number;
    estado_documental?: Record<Estado, number>;
    almacenamiento_mb: number;
    completitud_por_definicion: {
      definicion: string;
      expedientes: number;
      completos: number;
      pct_completos: number;
      completitud_media: number;
    }[];
  };
  operativo: {
    dias: number;
    tareas_abiertas: number;
    tareas_vencidas: number;
    tareas_sin_asignar: number;
    tareas_completadas: number;
    pct_cumplimiento_sla: number;
    horas_promedio_resolucion: number;
    actividad_diaria: {
      fecha: string;
      cargas: number;
      validados?: number;
      tareas_completadas: number;
    }[];
    cargas_periodo_actual?: number;
    cargas_periodo_anterior?: number;
    validados_periodo_actual?: number;
    validados_periodo_anterior?: number;
    actividad_reciente?: {
      id: string;
      accion: string;
      entidad_tipo: string;
      actor_nombre: string;
      descripcion: string;
      created_at: string;
    }[];
  };
};

type KpiData = {
  key: string;
  icon: IconName;
  label: string;
  value: number;
  suffix?: string;
  delta: number | null;
  goodWhenUp: boolean;
  spark: number[];
  color: string;
  tone: 'total' | 'ok' | 'alert' | 'neutral';
};

/** Fila de «Documentos por vencer»: documentos reales con fecha de vencimiento. */
type Row = {
  id: string;
  documento: string;
  tipo: string;
  entidad: string;
  caso: string;
  vencimiento: string;
  dias: number;
  estado: Estado;
  item: ExpiringItem;
};

function toRow(item: ExpiringItem): Row {
  return {
    id: item.documento_id,
    documento: item.documento_nombre,
    tipo: item.categoria_nombre,
    entidad: item.caso_nombre || item.caso_codigo,
    caso: item.caso_codigo,
    vencimiento: item.fecha_vencimiento,
    dias: item.dias_restantes,
    estado: vigenciaEstado(item),
    item,
  };
}

type CSSVars = CSSProperties & Record<`--${string}`, string>;
type SortKey = 'documento' | 'entidad' | 'vencimiento' | 'dias' | 'estado';

const fmt = (n: number) => n.toLocaleString('es-VE');
const fmtDate = (iso: string) =>
  new Date(`${iso}T00:00:00`).toLocaleDateString('es-VE', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
  });
const fmtShortDay = (iso: string) =>
  new Date(`${iso}T00:00:00`).toLocaleDateString('es-VE', {
    day: '2-digit',
    month: 'short',
  });

function fmtRelative(iso: string): string {
  const ts = new Date(iso).getTime();
  if (Number.isNaN(ts)) return '';
  const diffSec = Math.max(0, Math.floor((Date.now() - ts) / 1000));
  if (diffSec < 60) return 'ahora';
  const min = Math.floor(diffSec / 60);
  if (min < 60) return `hace ${min} min`;
  const hrs = Math.floor(min / 60);
  if (hrs < 24) return `hace ${hrs} h`;
  const days = Math.floor(hrs / 24);
  if (days === 1) return 'ayer';
  return `hace ${days} d`;
}

function pctDelta(current: number, previous: number): number | null {
  if (previous <= 0) return current > 0 ? 100 : null;
  return Math.round(((current - previous) / previous) * 1000) / 10;
}

function activityVisual(accion: string, entidadTipo: string): {
  icon: IconName;
  tone: 'total' | 'ok' | 'alert' | 'neutral' | 'progress';
} {
  if (accion.includes('aprob') || accion.includes('complet')) {
    return { icon: 'circle-check', tone: 'ok' };
  }
  if (accion.includes('rechaz') || accion.includes('bloque') || accion.includes('venc')) {
    return { icon: 'triangle-alert', tone: 'alert' };
  }
  if (entidadTipo === 'documento' || accion.includes('doc')) {
    return { icon: 'upload', tone: 'total' };
  }
  if (entidadTipo === 'caso' || accion.includes('caso')) {
    return { icon: 'folder', tone: 'progress' };
  }
  return { icon: 'shield-check', tone: 'neutral' };
}

const PILL: Record<Estado, string> = Object.fromEntries(
  ESTADOS.map((e) => [e.key, e.pill]),
) as Record<Estado, string>;

function greeting() {
  const h = new Date().getHours();
  return h < 12 ? 'Buenos días' : h < 19 ? 'Buenas tardes' : 'Buenas noches';
}

export function Dashboard() {
  const me = useAuth((s) => s.me);
  const [period, setPeriod] = useState<Period>('30d');
  const [hiddenSeries, setHiddenSeries] = useState<Set<string>>(new Set());
  const [estado, setEstado] = useState<Estado | null>(null);
  const [q, setQ] = useState('');
  const [sort, setSort] = useState<{ key: SortKey; dir: 1 | -1 }>({
    key: 'dias',
    dir: 1,
  });
  const [dash, setDash] = useState<DashboardApi | null>(null);
  const [dashState, setDashState] = useState<'loading' | 'ready' | 'error'>('loading');
  const [dashError, setDashError] = useState('');
  const [allRows, setAllRows] = useState<Row[]>([]);
  const [rowsState, setRowsState] = useState<'loading' | 'ready' | 'error'>('loading');
  const [rowsError, setRowsError] = useState('');
  const [open, setOpen] = useState<Row | null>(null);

  const periodCfg = PERIODS.find((p) => p.key === period) ?? PERIODS[1];

  const loadDashboard = useCallback(() => {
    setDashState('loading');
    apiGet<DashboardApi>(`/reports/dashboard?dias=${periodCfg.days}`)
      .then((data) => {
        setDash(data);
        setDashError('');
        setDashState('ready');
      })
      .catch((err) => {
        setDashError(
          err instanceof ApiError && err.status === 403
            ? 'Su rol no tiene permiso para consultar indicadores de reportes.'
            : err instanceof ApiError
              ? err.message
              : String(err),
        );
        setDashState('error');
      });
  }, [periodCfg.days]);

  const loadRows = useCallback(() => {
    apiGet<ExpiringResponse>('/alerts/expiring?dias=3650')
      .then((data) => {
        setAllRows(data.items.map(toRow));
        setRowsState('ready');
      })
      .catch((err) => {
        setRowsError(
          err instanceof ApiError && err.status === 403
            ? 'Su rol no tiene permiso para consultar alertas de vencimiento.'
            : err instanceof ApiError
              ? err.message
              : String(err),
        );
        setRowsState('error');
      });
  }, []);

  useEffect(() => {
    loadDashboard();
  }, [loadDashboard]);

  useEffect(() => {
    loadRows();
  }, [loadRows]);

  const daily = useMemo(() => dash?.operativo.actividad_diaria ?? [], [dash]);
  const labels = useMemo(() => daily.map((d) => fmtShortDay(d.fecha)), [daily]);
  const loadedValues = useMemo(() => daily.map((d) => d.cargas), [daily]);
  const validatedValues = useMemo(() => daily.map((d) => d.validados ?? 0), [daily]);
  const doneValues = useMemo(() => daily.map((d) => d.tareas_completadas), [daily]);

  const kpis: KpiData[] = useMemo(() => {
    const est = dash?.estrategico;
    const op = dash?.operativo;
    const loadedPeriod = op?.cargas_periodo_actual ?? loadedValues.reduce((a, b) => a + b, 0);
    const prevLoaded = op?.cargas_periodo_anterior ?? 0;
    const valPeriod = op?.validados_periodo_actual ?? validatedValues.reduce((a, b) => a + b, 0);
    const prevVal = op?.validados_periodo_anterior ?? 0;

    return [
      {
        key: 'loaded',
        icon: 'file-text',
        label: `Documentos cargados (${periodCfg.label})`,
        value: loadedPeriod,
        delta: pctDelta(loadedPeriod, prevLoaded),
        goodWhenUp: true,
        spark: loadedValues.length > 1 ? loadedValues : [0, loadedPeriod],
        color: '#0d9488',
        tone: 'total',
      },
      {
        key: 'validated',
        icon: 'circle-check',
        label: 'Tasa de validación',
        value: est?.pct_documentos_aprobados ?? 0,
        suffix: '%',
        delta: pctDelta(valPeriod, prevVal),
        goodWhenUp: true,
        spark:
          validatedValues.length > 1
            ? validatedValues.map((v, i) => (v / Math.max(loadedValues[i] ?? 1, 1)) * 100)
            : [0, est?.pct_documentos_aprobados ?? 0],
        color: '#15803d',
        tone: 'ok',
      },
      {
        key: 'expiring',
        icon: 'triangle-alert',
        label: 'Documentos por vencer (30 d)',
        value: est?.documentos_por_vencer_30d ?? 0,
        delta: null,
        goodWhenUp: false,
        spark: [est?.documentos_vencidos ?? 0, est?.documentos_por_vencer_30d ?? 0],
        color: '#c2610c',
        tone: 'alert',
      },
      {
        key: 'tasks',
        icon: 'list-checks',
        label: 'Tareas pendientes',
        value: op?.tareas_abiertas ?? 0,
        delta: null,
        goodWhenUp: false,
        spark: doneValues.length > 1 ? doneValues : [0, op?.tareas_abiertas ?? 0],
        color: '#475569',
        tone: 'neutral',
      },
    ];
  }, [dash, doneValues, loadedValues, periodCfg.label, validatedValues]);

  const series: Series[] = [
    { key: 'loaded', label: 'Cargados', color: '#0d9488', values: loadedValues },
    { key: 'validated', label: 'Validados', color: '#2a78d6', values: validatedValues },
  ];

  const statusTotals = dash?.estrategico.estado_documental ?? {
    Vigente: 0,
    'Por vencer': 0,
    Vencido: 0,
    'En trámite': 0,
  };

  const slices = ESTADOS.map((e) => ({
    key: e.key,
    label: e.key,
    value: statusTotals[e.key] ?? 0,
    color: e.color,
  }));

  const completenessItems = useMemo(() => {
    return (dash?.estrategico.completitud_por_definicion ?? []).map((item) => {
      const faltantes = Math.max(0, item.expedientes - item.completos);
      return {
        key: item.definicion,
        label: item.definicion,
        value: Math.round(item.completitud_media),
        hint: `${fmt(item.expedientes)} expedientes · ${fmt(faltantes)} con faltantes`,
      };
    });
  }, [dash]);

  const recentActivity = dash?.operativo.actividad_reciente ?? [];

  const rows = useMemo(() => {
    const term = q.trim().toLowerCase();
    const filtered = allRows.filter(
      (r) =>
        (!estado || r.estado === estado) &&
        (!term ||
          [r.documento, r.tipo, r.entidad, r.caso, r.estado].some((v) =>
            v.toLowerCase().includes(term),
          )),
    );
    const { key, dir } = sort;
    return [...filtered].sort((a: Row, b: Row) => {
      const av = a[key];
      const bv = b[key];
      if (typeof av === 'number' && typeof bv === 'number') return (av - bv) * dir;
      return String(av).localeCompare(String(bv), 'es') * dir;
    });
  }, [allRows, q, estado, sort]);

  function toggleSeries(key: string) {
    setHiddenSeries((prev) => {
      const next = new Set(prev);
      if (next.has(key)) next.delete(key);
      else if (next.size < series.length - 1) next.add(key);
      return next;
    });
  }

  function toggleSort(key: SortKey) {
    setSort((s) => (s.key === key ? { key, dir: (s.dir * -1) as 1 | -1 } : { key, dir: 1 }));
  }

  function sortTh(k: SortKey, label: string, num = false) {
    const activeSort = sort.key === k;
    return (
      <th
        key={k}
        className={`${num ? 'num ' : ''}sortable${activeSort ? ' sorted' : ''}`}
        aria-sort={activeSort ? (sort.dir === 1 ? 'ascending' : 'descending') : 'none'}
      >
        <button type="button" className="th-sort" onClick={() => toggleSort(k)}>
          {label}
          <Icon
            name={
              activeSort ? (sort.dir === 1 ? 'chevron-up' : 'chevron-down') : 'chevrons-up-down'
            }
            size={13}
          />
        </button>
      </th>
    );
  }

  const firstName = (me?.full_name || '').split(' ')[0];

  return (
    <section className="dashboard">
      <section className="app-hero">
        <div className="app-hero-copy">
          <span className="hero-eyebrow">
            <span className="hero-mark">
              <Icon name="sparkles" size={14} />
            </span>
            {me?.tenant_name || 'Gestión documental'}
          </span>
          <h2>
            {greeting()}
            {firstName ? `, ${firstName}` : ''}
          </h2>
          <p>
            Indicadores en tiempo real de expedientes, documentos y vencimientos ({periodCfg.long}).
            Haga clic en un estado para filtrar la tabla.
          </p>
        </div>
        <div className="hero-side">
          <div className="segmented" role="tablist" aria-label="Período">
            {PERIODS.map((p) => (
              <button
                key={p.key}
                type="button"
                role="tab"
                aria-selected={period === p.key}
                className={period === p.key ? 'on' : ''}
                onClick={() => setPeriod(p.key)}
              >
                {p.label}
              </button>
            ))}
          </div>
          <div className="hero-actions">
            <Link className="btn-link-action" to="/documents">
              <Icon name="file-text" size={16} /> Documentos
            </Link>
            <Link className="btn-link-action primary" to="/cases">
              <Icon name="plus" size={16} /> Nuevo caso
            </Link>
          </div>
        </div>
      </section>

      {dashState === 'error' && dashError && <p className="error">{dashError}</p>}

      <div className="kpi-grid">
        {kpis.map((k, i) => {
          const hasDelta = k.delta !== null;
          const up = (k.delta ?? 0) >= 0;
          const good = up === k.goodWhenUp;
          return (
            <article
              className={`kpi tone-${k.tone}`}
              key={k.key}
              style={{ '--kpi-accent': k.color, '--i': String(i) } as CSSVars}
            >
              <div className="kpi-top">
                <span className="icon-circle">
                  <Icon name={k.icon} />
                </span>
                {hasDelta && (
                  <span className={`delta ${good ? 'good' : 'bad'}`}>
                    {up ? '▲' : '▼'} {fmt(Math.abs(Math.round((k.delta ?? 0) * 10) / 10))}%
                  </span>
                )}
              </div>
              <span className="figure">
                {dashState === 'loading' && !dash ? '—' : fmt(k.value)}
                {k.suffix && <small>{k.suffix}</small>}
              </span>
              <span className="label">{k.label}</span>
              <div className="kpi-foot">
                <span className="amount">
                  {hasDelta ? 'vs. período anterior' : 'datos en vivo'}
                </span>
                <Sparkline values={k.spark} color={k.color} label={`Tendencia de ${k.label}`} />
              </div>
            </article>
          );
        })}
      </div>

      <div className="dash-grid">
        <article className="card chart-card span-2">
          <header className="card-head">
            <div>
              <h3 className="block-title">Flujo documental</h3>
              <p className="card-sub">Documentos cargados y validados · {periodCfg.long}</p>
            </div>
            <div className="legend-toggles" role="group" aria-label="Series">
              {series.map((s) => (
                <button
                  key={s.key}
                  type="button"
                  className={`legend-toggle${hiddenSeries.has(s.key) ? ' off' : ''}`}
                  aria-pressed={!hiddenSeries.has(s.key)}
                  onClick={() => toggleSeries(s.key)}
                >
                  <span className="legend-dot" style={{ background: s.color }} />
                  {s.label}
                  <span className="legend-total">{fmt(s.values.reduce((a, b) => a + b, 0))}</span>
                </button>
              ))}
            </div>
          </header>
          {labels.length > 0 ? (
            <AreaChart labels={labels} series={series} hidden={hiddenSeries} height={320} />
          ) : (
            <p className="empty">
              {dashState === 'loading'
                ? 'Cargando flujo documental…'
                : 'Sin movimientos documentales en el período seleccionado.'}
            </p>
          )}
        </article>

        <article className="card chart-card">
          <header className="card-head">
            <div>
              <h3 className="block-title">Estado documental</h3>
              <p className="card-sub">Clic en un estado para filtrar</p>
            </div>
            {estado && (
              <button type="button" className="chip-btn" onClick={() => setEstado(null)}>
                <Icon name="x" size={12} /> Quitar filtro
              </button>
            )}
          </header>
          <DonutChart
            slices={slices}
            active={estado}
            onSelect={(k) => setEstado(k as Estado | null)}
            centerLabel="En repositorio"
          />
        </article>

        <article className="card chart-card">
          <header className="card-head">
            <div>
              <h3 className="block-title">Completitud por definición</h3>
              <p className="card-sub">Documentos obligatorios presentes</p>
            </div>
            <Link className="btn-link" to="/taxonomy">
              Ver definiciones <Icon name="arrow-right" size={14} />
            </Link>
          </header>
          {completenessItems.length > 0 ? (
            <BarList items={completenessItems} />
          ) : (
            <p className="empty">
              {dashState === 'loading'
                ? 'Calculando completitud…'
                : 'Aún no hay expedientes activos para calcular completitud.'}
            </p>
          )}
        </article>

        <article className="card chart-card span-2">
          <header className="card-head">
            <div>
              <h3 className="block-title">Actividad reciente</h3>
              <p className="card-sub">Últimos movimientos registrados en esta organización</p>
            </div>
            <Link className="btn-link" to="/audit">
              Ver auditoría <Icon name="arrow-right" size={14} />
            </Link>
          </header>
          {recentActivity.length > 0 ? (
            <ul className="activity">
              {recentActivity.map((a) => {
                const vis = activityVisual(a.accion, a.entidad_tipo);
                return (
                  <li key={a.id} className="activity-item">
                    <span className={`activity-icon tone-${vis.tone}`}>
                      <Icon name={vis.icon} size={16} />
                    </span>
                    <div className="activity-body">
                      <span className="activity-title">{a.descripcion}</span>
                      <span className="activity-meta">
                        {a.actor_nombre} · {a.entidad_tipo}
                      </span>
                    </div>
                    <span className="activity-when">{fmtRelative(a.created_at)}</span>
                  </li>
                );
              })}
            </ul>
          ) : (
            <p className="empty">
              {dashState === 'loading'
                ? 'Cargando actividad reciente…'
                : 'Sin actividad registrada todavía.'}
            </p>
          )}
        </article>
      </div>

      <div className="card table-card">
        <div className="table-head">
          <div>
            <h3>Documentos por vencer</h3>
            <p className="card-sub">
              {fmt(rows.length)} de {fmt(allRows.length)} registros
              {estado ? ` · estado: ${estado}` : ''} · haga clic en un documento para verlo o
              actualizarlo
            </p>
          </div>
          <div className="table-tools">
            <div className="status-chips" role="group" aria-label="Filtrar por estado">
              <button
                type="button"
                className={`status-chip${estado === null ? ' on' : ''}`}
                onClick={() => setEstado(null)}
              >
                Todos
              </button>
              {ESTADOS.map((e) => (
                <button
                  key={e.key}
                  type="button"
                  className={`status-chip${estado === e.key ? ' on' : ''}`}
                  onClick={() => setEstado(estado === e.key ? null : e.key)}
                >
                  <span className="legend-dot" style={{ background: e.color }} />
                  {e.key}
                </button>
              ))}
            </div>
            <label className="search-input" htmlFor="buscar">
              <Icon name="search" size={15} />
              <input
                id="buscar"
                placeholder="Buscar documento o entidad…"
                value={q}
                onChange={(e) => setQ(e.target.value)}
              />
            </label>
          </div>
        </div>

        <div className="table-scroll">
          <table className="data">
            <thead>
              <tr>
                {sortTh('documento', 'Documento')}
                {sortTh('entidad', 'Entidad')}
                {sortTh('vencimiento', 'Vencimiento')}
                {sortTh('dias', 'Días', true)}
                {sortTh('estado', 'Estado')}
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.id} className="row-click" onClick={() => setOpen(r)}>
                  <td>
                    <button
                      type="button"
                      className="cell-link"
                      onClick={(e) => {
                        e.stopPropagation();
                        setOpen(r);
                      }}
                    >
                      <span className="cell-main">{r.documento}</span>
                      <span className="cell-sub">{r.tipo}</span>
                    </button>
                  </td>
                  <td>
                    <div className="cell-main">{r.entidad}</div>
                    <div className="cell-sub">{r.caso}</div>
                  </td>
                  <td>{fmtDate(r.vencimiento)}</td>
                  <td className="num">
                    {r.dias >= 0 ? `${r.dias} d` : `${Math.abs(r.dias)} d venc.`}
                  </td>
                  <td>
                    <span className={`pill ${PILL[r.estado]}`}>
                      <span className="dot" />
                      {r.estado}
                    </span>
                  </td>
                </tr>
              ))}
              {rows.length === 0 && (
                <tr>
                  <td colSpan={5} className="empty">
                    {rowsState === 'loading'
                      ? 'Cargando documentos…'
                      : rowsState === 'error'
                        ? rowsError
                        : allRows.length === 0
                          ? 'Aún no hay documentos con fecha de vencimiento. Aparecen aquí al cargarlos en un expediente con su vencimiento (manual, metadata u OCR).'
                          : `Sin resultados${q ? ` para «${q}»` : ''}.`}
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {open && (
        <DocumentViewerModal
          item={open.item}
          estado={open.estado}
          pill={PILL[open.estado]}
          onClose={() => setOpen(null)}
          onUpdated={() => {
            loadRows();
            loadDashboard();
          }}
        />
      )}
    </section>
  );
}
