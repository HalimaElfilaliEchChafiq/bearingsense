import { linear } from '@/lib/scale';

interface Props {
  values: readonly number[];
  label: string;
  /** Shared upper limit, so that rows can be compared. */
  max: number;
}

const WIDTH = 132;
const HEIGHT = 30;

export function Sparkline({ values, label, max }: Props) {
  const x = linear(0, Math.max(values.length - 1, 1), 2, WIDTH - 5);
  const y = linear(0, max, HEIGHT - 3, 3);
  const points = values.map((v, i) => `${x(i).toFixed(1)},${y(Math.min(v, max)).toFixed(1)}`);
  const last = values.at(-1) ?? 0;
  return (
    <svg width={WIDTH} height={HEIGHT} role="img" aria-label={label}>
      <line
        x1="2"
        x2={WIDTH - 5}
        y1={y(1)}
        y2={y(1)}
        stroke="var(--rule-strong)"
        strokeDasharray="2 3"
      />
      <polyline
        points={points.join(' ')}
        fill="none"
        stroke="var(--ink)"
        strokeWidth="1.5"
        strokeLinejoin="round"
      />
      <circle cx={x(values.length - 1)} cy={y(Math.min(last, max))} r="2.5" fill="var(--ink)" />
    </svg>
  );
}
