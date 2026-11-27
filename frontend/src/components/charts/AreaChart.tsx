import { useId, useMemo, useState, type MouseEvent } from 'react';
import { useElementWidth } from './useElementWidth';

export type Series = {
  key: string;
  label: string;
  color: string;
  values: number[];
};

type Props = {
  labels: string[];
  series: Series[];
  height?: number;
  hidden?: Set<string>;
  format?: (n: number) => string;
};

const PAD = { top: 16, right: 16, bottom: 30, left: 44 };

function niceMax(v: number) {
  if (v <= 0) return 10;
  const exp = 10 ** Math.floor(Math.log10(v));
  const f = v / exp;
  const nice = f <= 1 ? 1 : f <= 2 ? 2 : f <= 2.5 ? 2.5 : f <= 5 ? 5 : 10;
  return nice * exp;
}

/** Área con cruceta y tooltip. Un solo eje Y; las series ocultas no repintan las visibles. */
export function AreaChart({
  labels,
  series,
  height = 260,
  hidden,
  format = (n) => n.toLocaleString('es-VE'),
}: Props) {
  const [ref, width] = useElementWidth<HTMLDivElement>();
  const [hover, setHover] = useState<number | null>(null);
  const gid = useId().replace(/:/g, '');

  const visible = series.filter((s) => !hidden?.has(s.key));
  const innerW = Math.max(width - PAD.left - PAD.right, 10);
  const innerH = height - PAD.top - PAD.bottom;
  const n = labels.length;

  const max = useMemo(() => niceMax(Math.max(1, ...visible.flatMap((s) => s.values))), [visible]);
  const ticks = [0, 0.25, 0.5, 0.75, 1].map((t) => t * max);
  const x = (i: number) => PAD.left + (n <= 1 ? innerW / 2 : (i / (n - 1)) * innerW);
  const y = (v: number) => PAD.top + innerH - (v / max) * innerH;

  // Etiquetas del eje X: como máximo ~7 para que no choquen.
  const step = Math.max(1, Math.ceil(n / Math.max(2, Math.floor(innerW / 90))));

  function onMove(e: MouseEvent<SVGRectElement>) {
    const rect = e.currentTarget.getBoundingClientRect();
    const rel = (e.clientX - rect.left) / rect.width;
    setHover(Math.min(n - 1, Math.max(0, Math.round(rel * (n - 1)))));
  }

  const tipLeft = hover !== null ? x(hover) : 0;
  const flip = tipLeft > width - 190;

  return (
    <div className="chart-area" ref={ref} style={{ height }}>
      <svg width={width} height={height} role="img" aria-label="Serie temporal de documentos">
        <defs>
          {visible.map((s) => (
            <linearGradient key={s.key} id={`ag-${gid}-${s.key}`} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={s.color} stopOpacity="0.22" />
              <stop offset="100%" stopColor={s.color} stopOpacity="0" />
            </linearGradient>
          ))}
        </defs>

        {ticks.map((t) => (
          <g key={t}>
            <line className="grid" x1={PAD.left} x2={width - PAD.right} y1={y(t)} y2={y(t)} />
            <text className="axis" x={PAD.left - 8} y={y(t)} dy="0.32em" textAnchor="end">
              {format(t)}
            </text>
          </g>
        ))}

        {labels.map((l, i) =>
          (i % step === 0 && n - 1 - i >= step * 0.6) || i === n - 1 ? (
            <text
              key={`${l}-${i}`}
              className="axis"
              x={x(i)}
              y={height - 8}
              textAnchor={i === 0 ? 'start' : i === n - 1 ? 'end' : 'middle'}
            >
              {l}
            </text>
          ) : null,
        )}

        {visible.map((s) => {
          const line = s.values
            .map((v, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)},${y(v).toFixed(1)}`)
            .join(' ');
          const area = `${line} L${x(n - 1)},${y(0)} L${x(0)},${y(0)} Z`;
          return (
            <g key={s.key} className="series">
              <path d={area} fill={`url(#ag-${gid}-${s.key})`} className="series-area" />
              <path
                d={line}
                fill="none"
                stroke={s.color}
                strokeWidth="2"
                strokeLinejoin="round"
                strokeLinecap="round"
                className="series-line"
              />
            </g>
          );
        })}

        {hover !== null && (
          <g pointerEvents="none">
            <line
              className="crosshair"
              x1={x(hover)}
              x2={x(hover)}
              y1={PAD.top}
              y2={PAD.top + innerH}
            />
            {visible.map((s) => (
              <circle
                key={s.key}
                cx={x(hover)}
                cy={y(s.values[hover] ?? 0)}
                r="5"
                fill={s.color}
                stroke="#fff"
                strokeWidth="2"
              />
            ))}
          </g>
        )}

        <rect
          x={PAD.left}
          y={PAD.top}
          width={innerW}
          height={innerH}
          fill="transparent"
          onMouseMove={onMove}
          onMouseLeave={() => setHover(null)}
        />
      </svg>

      {hover !== null && (
        <div
          className="chart-tooltip"
          style={{
            left: flip ? undefined : tipLeft + 14,
            right: flip ? width - tipLeft + 14 : undefined,
            top: PAD.top,
          }}
          role="status"
        >
          <div className="tt-title">{labels[hover]}</div>
          {visible.map((s) => (
            <div className="tt-row" key={s.key}>
              <span className="tt-swatch" style={{ background: s.color }} />
              <span className="tt-label">{s.label}</span>
              <span className="tt-value">{format(s.values[hover] ?? 0)}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
