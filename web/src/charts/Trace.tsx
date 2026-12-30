import { useMemo } from 'react';
import { linear } from '@/lib/scale';
import styles from './small.module.css';

interface Props {
  low: readonly number[];
  high: readonly number[];
}

const WIDTH = 340;
const HEIGHT = 96;
const STEPS = [1, 2, 5, 10, 20, 50] as const;

/** The current 0.1 s snapshot. The scale steps up in round numbers, so growth stays visible. */
export function Trace({ low, high }: Props) {
  const peak = Math.max(0.5, ...high, ...low.map((v) => -v));
  const limit = STEPS.find((s) => s >= peak) ?? 100;
  const path = useMemo(() => {
    const x = linear(0, Math.max(high.length - 1, 1), 0, WIDTH);
    const y = linear(-limit, limit, HEIGHT, 0);
    const top = high.map((v, i) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`);
    const bottom = low.map((v, i) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`).reverse();
    return top.length > 0 ? `M${[...top, ...bottom].join('L')}Z` : '';
  }, [low, high, limit]);
  if (high.length === 0) {
    return <p className="muted">The waveform appears once the recordings are downloaded.</p>;
  }
  return (
    <figure>
      <svg
        viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
        className={styles.trace}
        width="100%"
        role="img"
        aria-label={`Vibration during one tenth of a second, peak ${peak.toFixed(1)} g`}
      >
        <line x1="0" x2={WIDTH} y1={HEIGHT / 2} y2={HEIGHT / 2} stroke="var(--rule)" />
        <text x="0" y="10">
          +{limit} g
        </text>
        <text x="0" y={HEIGHT - 3}>
          -{limit} g
        </text>
        <path d={path} fill="var(--ink)" stroke="var(--ink)" strokeWidth="0.6" />
      </svg>
      <figcaption className="muted data" style={{ fontSize: 'var(--text-12)' }}>
        One snapshot, 0.1 s
      </figcaption>
    </figure>
  );
}
