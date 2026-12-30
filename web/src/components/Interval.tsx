import { duration } from '@/lib/format';
import styles from './ui.module.css';

interface Props {
  life: number;
  low: number;
  high: number;
  /** End of the shared axis, in seconds. */
  max: number;
}

export function Interval({ life, low, high, max }: Props) {
  const place = (seconds: number) => `${Math.min(seconds / max, 1) * 100}%`;
  return (
    <div className={styles.interval}>
      <span className={styles.values}>
        <strong className="data">{duration(life)}</strong>
        <span className="muted data">
          {duration(low)} to {duration(high)}
        </span>
      </span>
      <span className={styles.track} aria-hidden>
        <span
          className={styles.band}
          style={{ left: place(low), right: `calc(100% - ${place(high)})` }}
        />
        <span className={styles.point} style={{ left: place(life) }} />
      </span>
    </div>
  );
}
