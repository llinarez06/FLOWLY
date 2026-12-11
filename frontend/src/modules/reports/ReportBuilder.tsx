import { useCallback, useEffect, useMemo, useState } from 'react';
import { ApiError, apiDelete, apiGet, apiPost, apiPut, downloadPost } from '../../core/api';
import { toast } from '../../core/toast';
import {
  fmtNum,
  type FieldType,
  type ReportConfig,
  type ReportField,
  type ReportFilter,
  type ReportResult,
  type ReportSource,
  type SavedReport,
} from '../../core/ops';
import type { CaseDefinition } from '../../core/taxonomy';
import { Icon } from '../../components/Icon';

const SOURCES: {
  key: ReportSource;
  label: string;
  group: 'documental' | 'tesoreria';
  icon: 'folder' | 'file-text' | 'list-checks' | 'banknote' | 'database' | 'arrow-left-right';
}[] = [
  { key: 'casos', label: 'Expedientes', group: 'documental', icon: 'folder' },
  { key: 'documentos', label: 'Documentos', group: 'documental', icon: 'file-text' },
  { key: 'tareas', label: 'Tareas', group: 'documental', icon: 'list-checks' },
  { key: 'tesoreria_ordenes', label: 'Órdenes (C/V)', group: 'tesoreria', icon: 'arrow-left-right' },
  { key: 'tesoreria_facturas', label: 'Facturas CxP/CxC', group: 'tesoreria', icon: 'file-text' },
  { key: 'tesoreria_pagos', label: 'Pagos y cobros', group: 'tesoreria', icon: 'banknote' },
  { key: 'tesoreria_inventario', label: 'Inventario', group: 'tesoreria', icon: 'database' },
  { key: 'tesoreria_bancos', label: 'Mov. bancarios', group: 'tesoreria', icon: 'banknote' },
  { key: 'tesoreria_entregas', label: 'Notas de entrega', group: 'tesoreria', icon: 'folder' },
];

const isTreasurySource = (src: ReportSource) => src.startsWith('tesoreria_');

const OPERATOR_LABEL: Record<string, string> = {
  eq: 'es igual a',
  neq: 'es distinto de',
  contains: 'contiene',
  starts_with: 'empieza por',
  in: 'es uno de (coma)',
  gt: 'mayor que',
  gte: 'mayor o igual a',
  lt: 'menor que',
  lte: 'menor o igual a',
  between: 'entre',
  last_days: 'en los últimos N días',
  next_days: 'en los próximos N días',
  empty: 'está vacío',
  not_empty: 'tiene valor',
  is_true: 'es sí',
  is_false: 'es no',
};

const NO_VALUE = new Set(['empty', 'not_empty', 'is_true', 'is_false']);

const AGGREGATIONS = [
  ['conteo', 'Cantidad'],
  ['suma', 'Suma'],
  ['promedio', 'Promedio'],
  ['minimo', 'Mínimo'],
  ['maximo', 'Máximo'],
] as const;

function emptyConfig(): ReportConfig {
  return { columnas: [], filtros: [], orden: null, agrupar_por: null, agregacion: null };
}

function errorText(err: unknown) {
  return err instanceof ApiError ? err.message : String(err);
}

function formatCell(value: unknown, tipo: FieldType): string {
  if (value === null || value === undefined || value === '') return '—';
  if (tipo === 'booleano') return value ? 'Sí' : 'No';
  if (tipo === 'numero' && typeof value === 'number') return value.toLocaleString('es-VE');
  if (tipo === 'fecha' && typeof value === 'string') {
    const d = new Date(value.length > 10 ? value : `${value}T00:00:00`);
    return Number.isNaN(d.getTime())
      ? value
      : d.toLocaleDateString('es-VE', { day: '2-digit', month: 'short', year: 'numeric' });
  }
  return String(value);
}

export function ReportBuilder() {
  const [fuente, setFuente] = useState<ReportSource>('casos');
  const [definicionId, setDefinicionId] = useState('');
  const [definitions, setDefinitions] = useState<CaseDefinition[]>([]);
  const [fields, setFields] = useState<ReportField[]>([]);
  const [operators, setOperators] = useState<Record<string, string[]>>({});
  const [config, setConfig] = useState<ReportConfig>(emptyConfig());
  const [result, setResult] = useState<ReportResult | null>(null);
  const [saved, setSaved] = useState<SavedReport[]>([]);
  const [current, setCurrent] = useState<SavedReport | null>(null);
  const [nombre, setNombre] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [running, setRunning] = useState(false);

  useEffect(() => {
    Promise.all([
      apiGet<CaseDefinition[]>('/case-definitions'),
      apiGet<SavedReport[]>('/reports/definitions'),
    ])
      .then(([defs, reps]) => {
        setDefinitions(defs);
        setSaved(reps);
      })
      .catch((e) => setError(errorText(e)));
  }, []);

  useEffect(() => {
    const q = definicionId && !isTreasurySource(fuente) ? `&definicion_caso_id=${definicionId}` : '';
    apiGet<{ campos: ReportField[]; operadores: Record<string, string[]> }>(
      `/reports/fields?fuente=${fuente}${q}`,
    )
      .then((r) => {
        setFields(r.campos);
        setOperators(r.operadores);
      })
      .catch((e) => setError(errorText(e)));
  }, [fuente, definicionId]);

  const byId = useMemo(() => Object.fromEntries(fields.map((f) => [f.id, f])), [fields]);
  const groups = useMemo(() => {
    const map = new Map<string, ReportField[]>();
    fields.forEach((f) => map.set(f.grupo, [...(map.get(f.grupo) ?? []), f]));
    return [...map.entries()];
  }, [fields]);
  const numericFields = fields.filter((f) => f.tipo === 'numero');

  const payload = useCallback(
    () => ({
      fuente,
      definicion_caso_id: isTreasurySource(fuente) ? null : definicionId || null,
      config: {
        ...config,
        filtros: config.filtros.filter((f) => f.campo),
        orden: config.orden?.campo ? config.orden : null,
        agrupar_por: config.agrupar_por || null,
        agregacion: config.agrupar_por ? (config.agregacion ?? { tipo: 'conteo' }) : null,
      },
    }),
    [fuente, definicionId, config],
  );

  async function run() {
    setRunning(true);
    setError(null);
    try {
      setResult(await apiPost<ReportResult>('/reports/run', payload()));
    } catch (err) {
      setError(errorText(err));
    } finally {
      setRunning(false);
    }
  }

  async function exportReport(formato: 'csv' | 'xlsx' | 'pdf') {
    setError(null);
    try {
      const name = (nombre || current?.nombre || `reporte_${fuente}`).trim();
      const blob = await downloadPost(
        `/reports/export?nombre=${encodeURIComponent(name)}&formato=${formato}`,
        payload(),
      );
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `${name}.${formato}`;
      a.click();
      URL.revokeObjectURL(url);
      toast.success(`Reporte exportado en formato ${formato.toUpperCase()}.`);
    } catch (err) {
      setError(errorText(err));
    }
  }

  async function save() {
    const name = (nombre || current?.nombre || '').trim();
    if (name.length < 2) {
      const msg = 'Indique un nombre para guardar el reporte.';
      setError(msg);
      toast.error(msg, 'No se pudo guardar');
      return;
    }
    try {
      const body = { ...payload(), nombre: name, descripcion: null };
      const rep = current
        ? await apiPut<SavedReport>(`/reports/definitions/${current.id}`, body)
        : await apiPost<SavedReport>('/reports/definitions', body);
      setCurrent(rep);
      setSaved(await apiGet<SavedReport[]>('/reports/definitions'));
      const msg = `Reporte «${rep.nombre}» guardado correctamente.`;
      setNotice(msg);
      toast.success(msg);
    } catch (err) {
      const msg = errorText(err);
      setError(msg);
      toast.error(msg, 'Error al guardar reporte');
    }
  }

  async function remove(rep: SavedReport) {
    if (!confirm(`¿Eliminar el reporte «${rep.nombre}»?`)) return;
    try {
      await apiDelete(`/reports/definitions/${rep.id}`);
      setSaved((s) => s.filter((r) => r.id !== rep.id));
      if (current?.id === rep.id) newReport();
      toast.success(`Reporte «${rep.nombre}» eliminado correctamente.`);
    } catch (err) {
      const msg = errorText(err);
      setError(msg);
      toast.error(msg, 'Error al eliminar reporte');
    }
  }

  function load(rep: SavedReport) {
    setCurrent(rep);
    setNombre(rep.nombre);
    setFuente(rep.fuente);
    setDefinicionId(rep.definicion_caso_id ?? '');
    setConfig({ ...emptyConfig(), ...rep.config });
    setResult(null);
  }

  function newReport() {
    setCurrent(null);
    setNombre('');
    setConfig(emptyConfig());
    setResult(null);
  }

  function toggleColumn(id: string) {
    setConfig((c) => ({
      ...c,
      columnas: c.columnas.includes(id) ? c.columnas.filter((x) => x !== id) : [...c.columnas, id],
    }));
  }

  function setFilter(i: number, update: Partial<ReportFilter>) {
    setConfig((c) => ({
      ...c,
      filtros: c.filtros.map((f, idx) => (idx === i ? { ...f, ...update } : f)),
    }));
  }

  function changeSource(next: ReportSource) {
    setFuente(next);
    setConfig(emptyConfig());
    setResult(null);
  }

  return (
    <div className="builder">
      <aside className="builder-side">
        <div className="card">
          <h3 className="block-title">Reportes guardados</h3>
          <ul className="role-list">
            {saved.map((r) => (
              <li key={r.id}>
                <button className={current?.id === r.id ? 'selected' : ''} onClick={() => load(r)}>
                  <Icon name="table" size={15} />
                  <span className="definition-name">{r.nombre}</span>
                  <span
                    className="badge-count clickable"
                    role="button"
                    aria-label={`Eliminar ${r.nombre}`}
                    onClick={(e) => {
                      e.stopPropagation();
                      void remove(r);
                    }}
                  >
                    <Icon name="trash-2" size={12} />
                  </span>
                </button>
              </li>
            ))}
            {saved.length === 0 && <li className="muted small">Aún no hay reportes guardados.</li>}
          </ul>
          <button className="ghost block" onClick={newReport}>
            <Icon name="plus" size={15} /> Nuevo reporte
          </button>
        </div>
      </aside>

      <div className="stack">
        <div className="card">
          <div className="builder-row first">
            <div style={{ gridColumn: '1 / -1' }}>
              <span className="field-label">Fuente de datos · Gestión documental</span>
              <div className="segmented scroll" role="tablist" aria-label="Fuentes documentales">
                {SOURCES.filter((s) => s.group === 'documental').map((s) => (
                  <button
                    key={s.key}
                    type="button"
                    className={fuente === s.key ? 'on' : ''}
                    onClick={() => changeSource(s.key)}
                  >
                    <Icon name={s.icon} size={14} /> {s.label}
                  </button>
                ))}
              </div>
              <span className="field-label" style={{ marginTop: 10 }}>
                Fuente de datos · Pagos y tesorería
              </span>
              <div className="segmented scroll" role="tablist" aria-label="Fuentes de Pagos y tesorería">
                {SOURCES.filter((s) => s.group === 'tesoreria').map((s) => (
                  <button
                    key={s.key}
                    type="button"
                    className={fuente === s.key ? 'on' : ''}
                    onClick={() => changeSource(s.key)}
                  >
                    <Icon name={s.icon} size={14} /> {s.label}
                  </button>
                ))}
              </div>
            </div>
            {!isTreasurySource(fuente) && (
              <div>
                <label htmlFor="rb-def">Definición de caso</label>
                <select
                  id="rb-def"
                  value={definicionId}
                  onChange={(e) => {
                    setDefinicionId(e.target.value);
                    setConfig(emptyConfig());
                  }}
                >
                  <option value="">Todas las definiciones</option>
                  {definitions.map((d) => (
                    <option key={d.id} value={d.id}>
                      {d.nombre}
                    </option>
                  ))}
                </select>
              </div>
            )}
            <div>
              <label htmlFor="rb-name">Nombre del reporte</label>
              <input
                id="rb-name"
                value={nombre}
                placeholder={
                  isTreasurySource(fuente)
                    ? 'Ej. Inventario valorado por almacén'
                    : 'Ej. Proveedores con crédito alto'
                }
                onChange={(e) => setNombre(e.target.value)}
              />
            </div>
          </div>

          <h4 className="section-title">Columnas</h4>
          <div className="field-groups">
            {groups.map(([grupo, list]) => (
              <div key={grupo} className="field-group">
                <span className="field-group-title">{grupo}</span>
                <div className="chips">
                  {list.map((f) => (
                    <button
                      key={f.id}
                      type="button"
                      className={`chip-toggle${config.columnas.includes(f.id) ? ' on' : ''}`}
                      onClick={() => toggleColumn(f.id)}
                    >
                      {config.columnas.includes(f.id) && <Icon name="check" size={12} />}
                      {f.etiqueta}
                    </button>
                  ))}
                </div>
              </div>
            ))}
          </div>

          <h4 className="section-title">
            Filtros
            <button
              className="ghost"
              onClick={() =>
                setConfig((c) => ({
                  ...c,
                  filtros: [...c.filtros, { campo: '', operador: 'eq', valor: '' }],
                }))
              }
            >
              <Icon name="plus" size={14} /> Filtro
            </button>
          </h4>
          {config.filtros.length === 0 && (
            <p className="muted small">Sin filtros: se incluyen todos los registros.</p>
          )}
          {config.filtros.map((f, i) => {
            const field = byId[f.campo];
            const ops = field ? (operators[field.tipo] ?? []) : [];
            const inputType =
              field?.tipo === 'numero' ? 'number' : field?.tipo === 'fecha' ? 'date' : 'text';
            const relative = f.operador === 'last_days' || f.operador === 'next_days';
            return (
              <div className="filter-row" key={i}>
                <select
                  aria-label="Campo"
                  value={f.campo}
                  onChange={(e) => {
                    const nf = byId[e.target.value];
                    setFilter(i, {
                      campo: e.target.value,
                      operador: (nf && operators[nf.tipo]?.[0]) || 'eq',
                      valor: '',
                    });
                  }}
                >
                  <option value="">Campo…</option>
                  {groups.map(([grupo, list]) => (
                    <optgroup key={grupo} label={grupo}>
                      {list.map((fl) => (
                        <option key={fl.id} value={fl.id}>
                          {fl.etiqueta}
                        </option>
                      ))}
                    </optgroup>
                  ))}
                </select>
                <select
                  aria-label="Operador"
                  value={f.operador}
                  onChange={(e) => setFilter(i, { operador: e.target.value, valor: '' })}
                >
                  {ops.map((op) => (
                    <option key={op} value={op}>
                      {OPERATOR_LABEL[op] ?? op}
                    </option>
                  ))}
                </select>
                {NO_VALUE.has(f.operador) ? (
                  <span className="muted small">—</span>
                ) : f.operador === 'between' ? (
                  <span className="between">
                    <input
                      aria-label="Desde"
                      type={inputType}
                      value={String((f.valor as unknown[] | undefined)?.[0] ?? '')}
                      onChange={(e) =>
                        setFilter(i, {
                          valor: [e.target.value, (f.valor as unknown[] | undefined)?.[1] ?? ''],
                        })
                      }
                    />
                    <span className="muted small">y</span>
                    <input
                      aria-label="Hasta"
                      type={inputType}
                      value={String((f.valor as unknown[] | undefined)?.[1] ?? '')}
                      onChange={(e) =>
                        setFilter(i, {
                          valor: [(f.valor as unknown[] | undefined)?.[0] ?? '', e.target.value],
                        })
                      }
                    />
                  </span>
                ) : (
                  <input
                    aria-label="Valor"
                    type={relative ? 'number' : inputType}
                    value={String(f.valor ?? '')}
                    placeholder={relative ? 'Días' : 'Valor'}
                    onChange={(e) => setFilter(i, { valor: e.target.value })}
                  />
                )}
                <button
                  className="ghost danger-text"
                  aria-label="Quitar filtro"
                  onClick={() =>
                    setConfig((c) => ({ ...c, filtros: c.filtros.filter((_, idx) => idx !== i) }))
                  }
                >
                  <Icon name="x" size={14} />
                </button>
              </div>
            );
          })}

          <div className="builder-row second">
            <div>
              <label htmlFor="rb-group">Agrupar por</label>
              <select
                id="rb-group"
                value={config.agrupar_por ?? ''}
                onChange={(e) => setConfig((c) => ({ ...c, agrupar_por: e.target.value || null }))}
              >
                <option value="">Sin agrupar (detalle)</option>
                {fields
                  .filter((f) => f.tipo !== 'numero')
                  .map((f) => (
                    <option key={f.id} value={f.id}>
                      {f.etiqueta}
                    </option>
                  ))}
              </select>
            </div>
            {config.agrupar_por ? (
              <div className="form-row">
                <div>
                  <label htmlFor="rb-agg">Calcular</label>
                  <select
                    id="rb-agg"
                    value={config.agregacion?.tipo ?? 'conteo'}
                    onChange={(e) =>
                      setConfig((c) => ({
                        ...c,
                        agregacion: {
                          tipo: e.target.value,
                          campo:
                            e.target.value === 'conteo'
                              ? null
                              : (c.agregacion?.campo ?? numericFields[0]?.id ?? null),
                        },
                      }))
                    }
                  >
                    {AGGREGATIONS.map(([k, l]) => (
                      <option
                        key={k}
                        value={k}
                        disabled={k !== 'conteo' && numericFields.length === 0}
                      >
                        {l}
                      </option>
                    ))}
                  </select>
                </div>
                {config.agregacion && config.agregacion.tipo !== 'conteo' && (
                  <div>
                    <label htmlFor="rb-agg-field">De</label>
                    <select
                      id="rb-agg-field"
                      value={config.agregacion.campo ?? ''}
                      onChange={(e) =>
                        setConfig((c) => ({
                          ...c,
                          agregacion: { tipo: c.agregacion?.tipo ?? 'suma', campo: e.target.value },
                        }))
                      }
                    >
                      {numericFields.map((f) => (
                        <option key={f.id} value={f.id}>
                          {f.etiqueta}
                        </option>
                      ))}
                    </select>
                  </div>
                )}
              </div>
            ) : (
              <div className="form-row">
                <div>
                  <label htmlFor="rb-order">Ordenar por</label>
                  <select
                    id="rb-order"
                    value={config.orden?.campo ?? ''}
                    onChange={(e) =>
                      setConfig((c) => ({
                        ...c,
                        orden: e.target.value
                          ? { campo: e.target.value, direccion: c.orden?.direccion ?? 'asc' }
                          : null,
                      }))
                    }
                  >
                    <option value="">Sin orden</option>
                    {fields.map((f) => (
                      <option key={f.id} value={f.id}>
                        {f.etiqueta}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label htmlFor="rb-dir">Dirección</label>
                  <select
                    id="rb-dir"
                    value={config.orden?.direccion ?? 'asc'}
                    disabled={!config.orden}
                    onChange={(e) =>
                      setConfig((c) => ({
                        ...c,
                        orden: c.orden
                          ? { ...c.orden, direccion: e.target.value as 'asc' | 'desc' }
                          : null,
                      }))
                    }
                  >
                    <option value="asc">Ascendente</option>
                    <option value="desc">Descendente</option>
                  </select>
                </div>
              </div>
            )}
          </div>

          <div className="actions-row">
            <button className="primary" disabled={running} onClick={() => void run()}>
              <span className="btn-inline">
                <Icon name="play" size={14} /> {running ? 'Ejecutando…' : 'Ejecutar'}
              </span>
            </button>
            <button onClick={() => void exportReport('csv')}>
              <span className="btn-inline">
                <Icon name="download" size={15} /> CSV
              </span>
            </button>
            <button onClick={() => void exportReport('xlsx')}>
              <span className="btn-inline">
                <Icon name="table" size={15} /> Excel
              </span>
            </button>
            <button onClick={() => void exportReport('pdf')}>
              <span className="btn-inline">
                <Icon name="file-text" size={15} /> PDF
              </span>
            </button>
            <span className="spacer" />
            <button className="ghost" onClick={() => void save()}>
              <Icon name="save" size={15} /> {current ? 'Guardar cambios' : 'Guardar reporte'}
            </button>
          </div>
          {error && <div className="error">{error}</div>}
          {notice && <div className="notice">{notice}</div>}
        </div>

        {result && (
          <div className="card table-card">
            <div className="table-head">
              <div>
                <h3>Resultado</h3>
                <p className="card-sub">
                  {fmtNum(result.total)} {result.modo === 'agrupado' ? 'grupos' : 'registros'}
                  {result.truncado && ` · se muestran los primeros ${fmtNum(result.filas.length)}`}
                </p>
              </div>
            </div>
            <div className="table-scroll">
              <table className="data">
                <thead>
                  <tr>
                    {result.columnas.map((c) => (
                      <th key={c.id} className={c.tipo === 'numero' ? 'num' : ''}>
                        {c.etiqueta}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {result.filas.map((row, i) => (
                    <tr key={i}>
                      {row.map((v, j) => {
                        const col = result.columnas[j]!;
                        return (
                          <td key={j} className={col.tipo === 'numero' ? 'num' : ''}>
                            {formatCell(v, col.tipo)}
                          </td>
                        );
                      })}
                    </tr>
                  ))}
                  {result.filas.length === 0 && (
                    <tr>
                      <td colSpan={result.columnas.length} className="empty">
                        Ningún registro cumple los filtros.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
