import { linear } from '@/lib/scale';
import { percent } from '@/lib/format';
import styles from './small.module.css';

interface Props {
  curve: readonly { nominal: number; measured: number }[];
  /** 95 % range of the measured coverage at the promise of the product. */
  range?: { nominal: number; low: number; high: number };
}

const WIDTH = 720;
const HEIGHT = 340;
const PAD = { left: 76, right: 44, top: 34, bottom: 72 };
const MEASURED = [0, 0.25, 0.5, 0.75, 1] as const;
const PROMISED = [0.5, 0.7, 0.9] as const;

/** Promised coverage against measured coverage; the diagonal is a kept promise. */
export function CoverageChart({ curve, range }: Props) {
  const x = linear(0.5, 1, PAD.left, WIDTH - PAD.right);
  const y = linear(0, 1, HEIGHT - PAD.bottom, PAD.top);
  const summary = curve.map((p) => `${percent(p.nominal)}: ${percent(p.measured)}`).join(', ');
  return (
    <svg
      viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
      className={styles.coverage}
      role="img"
      aria-label={`Measured coverage by promised coverage. ${summary}`}
    >
      {MEASURED.map((tick) => (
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
        </g>
      ))}
      {PROMISED.map((tick) => (
        <text key={tick} x={x(tick)} y={HEIGHT - PAD.bottom + 30} textAnchor="middle">
          {percent(tick)}
        </text>
      ))}
      <line x1={x(0.5)} y1={y(0.5)} x2={x(1)} y2={y(1)} className={styles.ideal} />
      <text x={x(0.72)} y={y(0.72) - 10} textAnchor="end">
        Promise kept
      </text>
      {range && (
        <>
          <line
            x1={x(range.nominal)}
            x2={x(range.nominal)}
            y1={y(range.low)}
            y2={y(range.high)}
            className={styles.spread}
          />
          <text x={x(range.nominal) + 8} y={y(range.low) + 20} textAnchor="middle">
            95 % range, whole lives
          </text>
        </>
      )}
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
      <text x="0" y="18">
        Measured coverage
      </text>
      <text x={(PAD.left + WIDTH - PAD.right) / 2} y={HEIGHT - 6} textAnchor="middle">
        Promised coverage
      </text>
    </svg>
  );
}
