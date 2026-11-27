export type BarItem = {
  key: string;
  label: string;
  value: number; // 0–100
  hint?: string;
};

/** Barras horizontales de completitud: una sola tonalidad (magnitud), cifra siempre en texto. */
export function BarList({ items }: { items: BarItem[] }) {
  return (
    <ul className="bar-list">
      {items.map((it) => (
        <li key={it.key} className="bar-row" title={it.hint ?? `${it.label}: ${it.value}%`}>
          <div className="bar-meta">
            <span className="bar-label">{it.label}</span>
            <span className="bar-value">{it.value}%</span>
          </div>
          <div className="bar-track">
            <div
              className="bar-fill"
              style={{ width: `${Math.max(0, Math.min(100, it.value))}%` }}
            />
          </div>
          {it.hint && <span className="bar-hint">{it.hint}</span>}
        </li>
      ))}
    </ul>
  );
}
