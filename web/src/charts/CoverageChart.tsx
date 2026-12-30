import { linear } from '@/lib/scale';
import { percent } from '@/lib/format';
import styles from './small.module.css';

interface Props {
  curve: readonly { nominal: number; measured: number }[];
}

const WIDTH = 560;
const HEIGHT = 260;
const PAD = { left: 52, right: 16, top: 12, bottom: 44 };
const TICKS = [0.5, 0.6, 0.7, 0.8, 0.9, 1] as const;

/** Promised coverage against measured coverage; the diagonal is a kept promise. */
export function CoverageChart({ curve }: Props) {
  const floor = Math.min(0.4, ...curve.map((p) => p.measured));
  const x = linear(0.5, 1, PAD.left, WIDTH - PAD.right);
  const y = linear(Math.floor(floor * 10) / 10, 1, HEIGHT - PAD.bottom, PAD.top);
  const summary = curve.map((p) => `${percent(p.nominal)}: ${percent(p.measured)}`).join(', ');
  return (
    <svg
      viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
      className={styles.coverage}
      role="img"
      aria-label={`Measured coverage by promised coverage. ${summary}`}
    >
      {TICKS.map((tick) => (
        <g key={tick}>
          <line
            x1={PAD.left}
            x2={WIDTH - PAD.right}
            y1={y(tick)}
            y2={y(tick)}
            className={styles.grid}
          />
          <text x={PAD.left - 8} y={y(tick) + 4} textAnchor="end">
            {percent(tick)}
          </text>
          <text x={x(tick)} y={HEIGHT - PAD.bottom + 18} textAnchor="middle">
            {percent(tick)}
          </text>
        </g>
      ))}
      <line x1={x(0.5)} y1={y(0.5)} x2={x(1)} y2={y(1)} className={styles.ideal} />
      <text x={x(0.72)} y={y(0.72) - 10} textAnchor="end">
        Promise kept
      </text>
      <path
        d={`M${curve.map((p) => `${x(p.nominal)},${y(p.measured)}`).join('L')}`}
        className={styles.measured}
      />
      {curve.map((p) => (
        <circle key={p.nominal} cx={x(p.nominal)} cy={y(p.measured)} r="5" className={styles.point}>
          <title>
            Promised {percent(p.nominal)}, measured {percent(p.measured)}
          </title>
        </circle>
      ))}
      <text x={(PAD.left + WIDTH - PAD.right) / 2} y={HEIGHT - 6} textAnchor="middle">
        Promised coverage
      </text>
    </svg>
  );
}
