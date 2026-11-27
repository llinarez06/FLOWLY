import { useState } from 'react';

export type Slice = {
  key: string;
  label: string;
  value: number;
  color: string;
};

type Props = {
  slices: Slice[];
  active: string | null;
  onSelect: (key: string | null) => void;
  centerLabel: string;
  size?: number;
};

/** Dona interactiva: hover resalta, clic filtra. La leyenda lleva etiqueta + cifra (identidad nunca solo por color). */
export function DonutChart({ slices, active, onSelect, centerLabel, size = 176 }: Props) {
  const [hover, setHover] = useState<string | null>(null);
  const total = slices.reduce((a, s) => a + s.value, 0) || 1;
  const r = size / 2 - 12;
  const c = 2 * Math.PI * r;
  const gap = 3; // separación de superficie entre segmentos
  let offset = 0;

  const focus = hover ?? active;
  const focused = slices.find((s) => s.key === focus);

  return (
    <div className="donut">
      <div className="donut-figure" style={{ width: size, height: size }}>
        <svg
          width={size}
          height={size}
          viewBox={`0 0 ${size} ${size}`}
          role="img"
          aria-label="Distribución por estado"
        >
          <circle cx={size / 2} cy={size / 2} r={r} className="donut-track" />
          {slices.map((s) => {
            const len = (s.value / total) * c;
            const dash = Math.max(len - gap, 0.001);
            const el = (
              <circle
                key={s.key}
                cx={size / 2}
                cy={size / 2}
                r={r}
                fill="none"
                stroke={s.color}
                strokeWidth={focus === s.key ? 20 : 16}
                strokeDasharray={`${dash} ${c - dash}`}
                strokeDashoffset={-offset}
                transform={`rotate(-90 ${size / 2} ${size / 2})`}
                className={`donut-seg${focus && focus !== s.key ? ' dim' : ''}`}
                onMouseEnter={() => setHover(s.key)}
                onMouseLeave={() => setHover(null)}
                onClick={() => onSelect(active === s.key ? null : s.key)}
              />
            );
            offset += len;
            return el;
          })}
        </svg>
        <div className="donut-center">
          <span className="donut-value">
            {(focused ? focused.value : total).toLocaleString('es-VE')}
          </span>
          <span className="donut-caption">{focused ? focused.label : centerLabel}</span>
        </div>
      </div>

      <ul className="legend-list">
        {slices.map((s) => {
          const pct = Math.round((s.value / total) * 100);
          return (
            <li key={s.key}>
              <button
                type="button"
                className={`legend-item${active === s.key ? ' active' : ''}${focus && focus !== s.key ? ' dim' : ''}`}
                onMouseEnter={() => setHover(s.key)}
                onMouseLeave={() => setHover(null)}
                onClick={() => onSelect(active === s.key ? null : s.key)}
                aria-pressed={active === s.key}
              >
                <span className="legend-dot" style={{ background: s.color }} />
                <span className="legend-label">{s.label}</span>
                <span className="legend-value">{s.value.toLocaleString('es-VE')}</span>
                <span className="legend-pct">{pct}%</span>
              </button>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
