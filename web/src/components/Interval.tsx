import { ChevronRight } from 'lucide-react';
import { duration } from '@/lib/format';
import { timeTicks } from '@/lib/scale';
import styles from './ui.module.css';

interface Props {
  life: number;
  low: number;
  high: number;
  /** End of the shared axis, in seconds. */
  max: number;
  /** No wear seen yet: the estimate rests on other lives, not on this bearing. */
  rough?: boolean;
}

export function Interval({ life, low, high, max, rough = false }: Props) {
  const place = (seconds: number) => `${Math.min(seconds / max, 1) * 100}%`;
  return (
    <div className={styles.interval} data-rough={rough}>
      <span className={styles.values}>
        <strong className="data">{duration(life)}</strong>
        <span className="muted data">
          {rough && 'rough, '}
          {duration(low)} to {duration(high)}
        </span>
      </span>
      <span className={styles.track} aria-hidden>
        <span
          className={styles.band}
          style={{ left: place(low), right: `calc(100% - ${place(high)})` }}
        />
        <span className={styles.point} style={{ left: place(life) }} />
        {high > max && <ChevronRight size={14} strokeWidth={2.5} className={styles.beyond} />}
      </span>
    </div>
  );
}

/** Tick labels for a column of intervals that share one axis. */
export function IntervalAxis({ max }: { max: number }) {
  return (
    <span className={styles.axis} aria-hidden>
      {timeTicks(max, 5).map((tick) => (
        <span key={tick} style={{ left: `${(100 * tick) / max}%` }}>
          {tick === 0 ? '0' : duration(tick)}
        </span>
      ))}
    </span>
  );
}
