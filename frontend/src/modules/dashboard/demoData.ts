/**
 * Datos ilustrativos del panel de control (maqueta visual).
 * Determinísticos: la misma semilla produce siempre las mismas cifras, para
 * que las capturas y pruebas sean estables. Ninguna cifra es operativa.
 */
export type Period = '7d' | '30d' | '90d';

export const PERIODS: { key: Period; label: string; long: string }[] = [
  { key: '7d', label: '7 d', long: 'últimos 7 días' },
  { key: '30d', label: '30 d', long: 'últimos 30 días' },
  { key: '90d', label: '90 d', long: 'últimos 90 días' },
];

function rng(seed: number) {
  let s = seed >>> 0;
  return () => {
    s = (s * 1664525 + 1013904223) >>> 0;
    return s / 2 ** 32;
  };
}

const SEED: Record<Period, number> = { '7d': 7, '30d': 30, '90d': 90 };

export type TimeSeries = {
  labels: string[];
  loaded: number[];
  validated: number[];
};

export function buildSeries(period: Period, today = new Date(2026, 10, 16)): TimeSeries {
  const r = rng(SEED[period]);
  const points = period === '90d' ? 13 : period === '30d' ? 30 : 7;
  const labels: string[] = [];
  const loaded: number[] = [];
  const validated: number[] = [];
  let base = period === '90d' ? 1450 : 190;
  for (let i = points - 1; i >= 0; i--) {
    const d = new Date(today);
    if (period === '90d') d.setDate(d.getDate() - i * 7);
    else d.setDate(d.getDate() - i);
    labels.push(
      period === '90d'
        ? `Sem ${d.toLocaleDateString('es-VE', { day: '2-digit', month: 'short' })}`
        : d.toLocaleDateString('es-VE', { day: '2-digit', month: 'short' }),
    );
    const weekend = period !== '90d' && (d.getDay() === 0 || d.getDay() === 6);
    base = base * (0.97 + r() * 0.08);
    const l = Math.round(base * (weekend ? 0.45 : 1) * (0.85 + r() * 0.3));
    loaded.push(l);
    validated.push(Math.round(l * (0.72 + r() * 0.2)));
  }
  return { labels, loaded, validated };
}

const sum = (a: number[]) => a.reduce((x, y) => x + y, 0);

export type KpiData = {
  key: string;
  icon: 'file-text' | 'circle-check' | 'triangle-alert' | 'list-checks';
  label: string;
  value: number;
  suffix?: string;
  delta: number; // % vs período anterior
  goodWhenUp: boolean;
  spark: number[];
  color: string;
  tone: 'total' | 'ok' | 'alert' | 'neutral';
};

export function buildKpis(period: Period, ts: TimeSeries): KpiData[] {
  const r = rng(SEED[period] * 13);
  const loaded = sum(ts.loaded);
  const validated = sum(ts.validated);
  const rate = Math.round((validated / Math.max(loaded, 1)) * 1000) / 10;
  const expiring = STATUS_TOTALS[period]['Por vencer'];
  const tasks = period === '7d' ? 17 : period === '30d' ? 46 : 121;
  const jitter = (n: number) => Math.round((r() * 2 - 1) * n * 10) / 10;
  return [
    {
      key: 'loaded',
      icon: 'file-text',
      label: 'Documentos cargados',
      value: loaded,
      delta: 8.4 + jitter(3),
      goodWhenUp: true,
      spark: ts.loaded,
      color: '#0d9488',
      tone: 'total',
    },
    {
      key: 'validated',
      icon: 'circle-check',
      label: 'Tasa de validación',
      value: rate,
      suffix: '%',
      delta: 2.1 + jitter(1),
      goodWhenUp: true,
      spark: ts.validated.map((v, i) => (v / Math.max(ts.loaded[i] ?? 1, 1)) * 100),
      color: '#15803d',
      tone: 'ok',
    },
    {
      key: 'expiring',
      icon: 'triangle-alert',
      label: 'Documentos por vencer',
      value: expiring,
      delta: -6.5 + jitter(3),
      goodWhenUp: false,
      spark: ts.loaded.map((v, i) => Math.round(v * 0.05 + (i % 3))),
      color: '#c2610c',
      tone: 'alert',
    },
    {
      key: 'tasks',
      icon: 'list-checks',
      label: 'Tareas pendientes',
      value: tasks,
      delta: 4.2 + jitter(2),
      goodWhenUp: false,
      spark: ts.validated.map((v, i) => Math.round(v * 0.04 + ((i * 7) % 5))),
      color: '#475569',
      tone: 'neutral',
    },
  ];
}

export type Estado = 'Vigente' | 'Por vencer' | 'Vencido' | 'En trámite';

export const ESTADOS: { key: Estado; color: string; pill: string }[] = [
  { key: 'Vigente', color: '#1baf7a', pill: 'ok' },
  { key: 'Por vencer', color: '#e0a020', pill: 'alert' },
  { key: 'Vencido', color: '#dc2626', pill: 'reject' },
  { key: 'En trámite', color: '#2a78d6', pill: 'progress' },
];

export const STATUS_TOTALS: Record<Period, Record<Estado, number>> = {
  '7d': { Vigente: 1840, 'Por vencer': 212, Vencido: 96, 'En trámite': 418 },
  '30d': {
    Vigente: 6120,
    'Por vencer': 1180,
    Vencido: 455,
    'En trámite': 1690,
  },
  '90d': {
    Vigente: 14820,
    'Por vencer': 2960,
    Vencido: 1240,
    'En trámite': 3870,
  },
};

export const COMPLETENESS = [
  {
    key: 'proveedor',
    label: 'Proveedor',
    value: 96,
    hint: '412 expedientes · 18 con faltantes',
  },
  {
    key: 'cliente',
    label: 'Cliente',
    value: 91,
    hint: '538 expedientes · 47 con faltantes',
  },
  {
    key: 'empleado',
    label: 'Empleado',
    value: 87,
    hint: '164 expedientes · 21 con faltantes',
  },
  {
    key: 'producto',
    label: 'Producto',
    value: 78,
    hint: '61 expedientes · 13 con faltantes',
  },
  {
    key: 'credito',
    label: 'Gestor de crédito',
    value: 64,
    hint: '30 expedientes · 11 con faltantes',
  },
];

export type Activity = {
  icon: 'upload' | 'circle-check' | 'triangle-alert' | 'folder' | 'shield-check';
  tone: 'total' | 'ok' | 'alert' | 'neutral' | 'progress';
  title: string;
  meta: string;
  when: string;
};

export const ACTIVITY: Activity[] = [
  {
    icon: 'upload',
    tone: 'total',
    title: 'RIF actualizado',
    meta: 'Alimentos ABC · Proveedor',
    when: 'hace 4 min',
  },
  {
    icon: 'circle-check',
    tone: 'ok',
    title: 'Expediente validado',
    meta: 'María Pérez · Empleado',
    when: 'hace 22 min',
  },
  {
    icon: 'triangle-alert',
    tone: 'alert',
    title: 'Póliza próxima a vencer',
    meta: 'Transporte La Unión',
    when: 'hace 1 h',
  },
  {
    icon: 'folder',
    tone: 'progress',
    title: 'Nuevo caso creado',
    meta: 'Distribuidora Norte · Cliente',
    when: 'hace 2 h',
  },
  {
    icon: 'shield-check',
    tone: 'neutral',
    title: 'Rol «Auditor» modificado',
    meta: 'Configuración · RBAC',
    when: 'ayer',
  },
];
