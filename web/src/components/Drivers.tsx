import { ArrowDown, ArrowUp } from 'lucide-react';
import type { Driver } from '@/lib/api';
import { percent } from '@/lib/format';
import styles from './ui.module.css';

export function Drivers({ drivers }: { drivers: readonly Driver[] }) {
  const rest = 1 - drivers.reduce((sum, driver) => sum + driver.share, 0);
  return (
    <ul className={styles.drivers}>
      {drivers.map((driver) => (
        <li key={driver.sign} className={styles.driver}>
          <span>
            {driver.direction === 'shorter' ? (
              <ArrowDown size={13} aria-hidden />
            ) : (
              <ArrowUp size={13} aria-hidden />
            )}{' '}
            {driver.sign} <span className="muted">points to a {driver.direction} life</span>
          </span>
          <span className="data">{percent(driver.share)}</span>
          <span className={styles.track} aria-hidden>
            <span
              className={styles.fill}
              style={{ width: percent(driver.share).replace(' ', '') }}
            />
          </span>
        </li>
      ))}
      {rest >= 0.005 && (
        <li className={styles.driver}>
          <span className="muted">All other signs</span>
          <span className="muted data">{percent(rest)}</span>
        </li>
      )}
    </ul>
  );
}
