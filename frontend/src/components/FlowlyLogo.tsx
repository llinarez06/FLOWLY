import { useId } from 'react';

type FlowlyMarkProps = {
  size?: number;
  className?: string;
};

/** Isotipo comercial vectorial de Flowly (monograma "F" + flujo documental). */
export function FlowlyMark({ size = 36, className = '' }: FlowlyMarkProps) {
  const uid = useId().replace(/:/g, '');
  const bgId = `flowly-bg-${uid}`;
  const sheenId = `flowly-sheen-${uid}`;

  return (
    <svg
      className={className ? `flowly-mark ${className}` : 'flowly-mark'}
      width={size}
      height={size}
      viewBox="0 0 40 40"
      fill="none"
      aria-hidden="true"
    >
      <defs>
        <linearGradient id={bgId} x1="3" y1="2" x2="38" y2="39" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#0d9488" />
          <stop offset="48%" stopColor="#0e8f9a" />
          <stop offset="100%" stopColor="#2a78d6" />
        </linearGradient>
        <radialGradient id={sheenId} cx="10" cy="6" r="24" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#ffffff" stopOpacity="0.28" />
          <stop offset="100%" stopColor="#ffffff" stopOpacity="0" />
        </radialGradient>
      </defs>
      <rect width="40" height="40" rx="11" fill={`url(#${bgId})`} />
      <rect width="40" height="40" rx="11" fill={`url(#${sheenId})`} />
      <rect
        x="0.75"
        y="0.75"
        width="38.5"
        height="38.5"
        rx="10.25"
        stroke="#ffffff"
        strokeOpacity="0.24"
        strokeWidth="1.5"
      />
      <path
        d="M12.6 30.5A2.6 2.6 0 0 1 10 27.9V16.5C10 12.63 13.13 9.5 17 9.5H27.9A2.6 2.6 0 0 1 27.9 14.7H17.4C16.18 14.7 15.2 15.68 15.2 16.9V27.9A2.6 2.6 0 0 1 12.6 30.5Z"
        fill="#ffffff"
      />
      <rect x="17.6" y="18.2" width="6.8" height="5" rx="2.5" fill="#d8faf5" />
      <circle cx="28.3" cy="20.7" r="2.3" fill="#99f6e4" />
    </svg>
  );
}

type FlowlyWordmarkProps = {
  subtitle?: string;
};

/** Logotipo tipográfico de Flowly con acento de marca y subtítulo opcional. */
export function FlowlyWordmark({ subtitle }: FlowlyWordmarkProps) {
  return (
    <span className="wordmark flowly-wordmark">
      <span className="flowly-name">
        Flow<span className="flowly-accent">ly</span>
      </span>
      {subtitle && <small>{subtitle}</small>}
    </span>
  );
}
