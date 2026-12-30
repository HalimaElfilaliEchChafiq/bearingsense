import { linear } from '@/lib/scale';
import type { TestResults } from '@/lib/report';
import styles from './small.module.css';

type Entry = [string, TestResults['models'][string]];

const STEP = 0.1;

/** Score of each model with its interval; best score first, the product highlighted. */
export function ScoreChart({ models, product }: { models: readonly Entry[]; product: string }) {
  const rows = [...models].sort((a, b) => b[1].score - a[1].score);
  const steps = Math.ceil(Math.max(...rows.map(([, model]) => model.score_high)) / STEP);
  const x = linear(0, steps * STEP, 0, 100);
  const ticks = Array.from({ length: steps + 1 }, (_, index) => index * STEP);
  return (
    <div className={styles.scores}>
      {rows.map(([name, model]) => (
        <div key={name} className={styles.row} data-product={name === product}>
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
          {ticks.map((tick) => (
            <span key={tick} style={{ left: `${x(tick)}%` }}>
              {tick === 0 ? '0' : tick.toFixed(1)}
            </span>
          ))}
        </span>
        <span />
      </div>
    </div>
  );
}
