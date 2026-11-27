/**
 * Panel de control — dashboard analítico interactivo.
 *
 * IMPORTANTE (Regla de oro): esta pantalla es una maqueta visual. Los KPIs,
 * gráficos y la tabla muestran datos ilustrativos y determinísticos
 * (`demoData.ts`); los módulos de datos reales se conectan en los siguientes
 * sprints. Ninguna cifra proviene de lógica operativa.
 */
import { useCallback, useEffect, useMemo, useState, type CSSProperties } from 'react';
import { Link } from 'react-router-dom';
import { Icon } from '../../components/Icon';
import { useAuth } from '../../core/auth';
import { ApiError, apiGet } from '../../core/api';
import { vigenciaEstado, type ExpiringItem, type ExpiringResponse } from '../../core/ops';
import { DocumentViewerModal } from '../../components/ops/DocumentViewerModal';
import { Sparkline } from '../../components/charts/Sparkline';
import { AreaChart, type Series } from '../../components/charts/AreaChart';
import { DonutChart } from '../../components/charts/DonutChart';
import { BarList } from '../../components/charts/BarList';
import {
  ACTIVITY,
  COMPLETENESS,
  ESTADOS,
  PERIODS,
  STATUS_TOTALS,
  buildKpis,
  buildSeries,
  type Estado,
  type Period,
} from './demoData';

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
  const [allRows, setAllRows] = useState<Row[]>([]);
  const [rowsState, setRowsState] = useState<'loading' | 'ready' | 'error'>('loading');
  const [rowsError, setRowsError] = useState('');
  const [open, setOpen] = useState<Row | null>(null);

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
    loadRows();
  }, [loadRows]);

  const ts = useMemo(() => buildSeries(period), [period]);
  const kpis = useMemo(() => buildKpis(period, ts), [period, ts]);
  const periodLong = PERIODS.find((p) => p.key === period)?.long ?? '';

  const series: Series[] = [
    { key: 'loaded', label: 'Cargados', color: '#0d9488', values: ts.loaded },
    {
      key: 'validated',
      label: 'Validados',
      color: '#2a78d6',
      values: ts.validated,
    },
  ];

  const slices = ESTADOS.map((e) => ({
    key: e.key,
    label: e.key,
    value: STATUS_TOTALS[period][e.key],
    color: e.color,
  }));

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
      else if (next.size < series.length - 1) next.add(key); // siempre queda al menos una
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
            Gestión documental
          </span>
          <h2>
            {greeting()}
            {firstName ? `, ${firstName}` : ''}
          </h2>
          <p>
            Resumen de expedientes, documentos y vencimientos de los {periodLong}. Pase el cursor
            sobre los gráficos para ver el detalle y haga clic en un estado para filtrar la tabla.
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

      <div className="kpi-grid">
        {kpis.map((k, i) => {
          const up = k.delta >= 0;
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
                <span className={`delta ${good ? 'good' : 'bad'}`}>
                  {up ? '▲' : '▼'} {fmt(Math.abs(Math.round(k.delta * 10) / 10))}%
                </span>
              </div>
              <span className="figure">
                {fmt(k.value)}
                {k.suffix && <small>{k.suffix}</small>}
              </span>
              <span className="label">{k.label}</span>
              <div className="kpi-foot">
                <span className="amount">vs. período anterior</span>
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
              <p className="card-sub">Documentos cargados y validados · {periodLong}</p>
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
          <AreaChart labels={ts.labels} series={series} hidden={hiddenSeries} height={320} />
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
          <BarList items={COMPLETENESS} />
        </article>

        <article className="card chart-card span-2">
          <header className="card-head">
            <div>
              <h3 className="block-title">Actividad reciente</h3>
              <p className="card-sub">Últimos movimientos del tenant</p>
            </div>
          </header>
          <ul className="activity">
            {ACTIVITY.map((a) => (
              <li key={a.title} className="activity-item">
                <span className={`activity-icon tone-${a.tone}`}>
                  <Icon name={a.icon} size={16} />
                </span>
                <div className="activity-body">
                  <span className="activity-title">{a.title}</span>
                  <span className="activity-meta">{a.meta}</span>
                </div>
                <span className="activity-when">{a.when}</span>
              </li>
            ))}
          </ul>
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
          onUpdated={loadRows}
        />
      )}

      <p className="muted demo-note">
        La tabla «Documentos por vencer» muestra los documentos reales del sistema. Las tarjetas y
        gráficos superiores siguen siendo datos de demostración; las cifras operativas están en
        Reportes y dashboards.
      </p>
    </section>
  );
}
