import { ArrowDown, ArrowUp } from 'lucide-react';
import type { Driver } from '@/lib/api';
import { percent } from '@/lib/format';
import styles from './ui.module.css';

export function Drivers({ drivers }: { drivers: readonly Driver[] }) {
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
    </ul>
  );
}
