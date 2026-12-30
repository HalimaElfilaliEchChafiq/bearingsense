import { linear } from '@/lib/scale';
import type { TestResults } from '@/lib/report';
import styles from './small.module.css';

type Entry = [string, TestResults['models'][string]];

const TICKS = [0, 0.2, 0.4, 0.6, 0.8, 1] as const;

/** Score of each model with its interval; the product first, then by score. */
export function ScoreChart({ models }: { models: readonly Entry[] }) {
  const [product, ...others] = models;
  if (!product) return null;
  const rows = [product, ...others.sort((a, b) => b[1].score - a[1].score)];
  const x = linear(0, 1, 0, 100);
  return (
    <div className={styles.scores}>
      {rows.map(([name, model], index) => (
        <div key={name} className={styles.row} data-product={index === 0}>
          <span>{model.label}</span>
          <span
            className={styles.lane}
            role="img"
            aria-label={`Score ${model.score.toFixed(2)}, from ${model.score_low.toFixed(2)} to ${model.score_high.toFixed(2)}`}
          >
            <span
              className={styles.range}
              style={{
                left: `${x(model.score_low)}%`,
                width: `${x(model.score_high) - x(model.score_low)}%`,
              }}
            />
            <span className={styles.dot} style={{ left: `${x(model.score)}%` }} />
          </span>
          <span className="data">{model.score.toFixed(3)}</span>
        </div>
      ))}
      <div className={styles.row} aria-hidden>
        <span />
        <span className={styles.ticks}>
          {TICKS.map((tick) => (
            <span key={tick} style={{ left: `${x(tick)}%` }}>
              {tick}
            </span>
          ))}
        </span>
        <span />
      </div>
    </div>
  );
}
