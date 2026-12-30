import type { ReactNode } from 'react';
import { ApiError } from '@/lib/api';
import { Button } from './Button';
import styles from './ui.module.css';

export function Notice({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className={styles.notice}>
      <h2>{title}</h2>
      {children}
    </section>
  );
}

export function Failure({ error, onRetry }: { error: unknown; onRetry: () => void }) {
  const message = error instanceof ApiError ? error.message : 'Something unexpected happened.';
  return (
    <div role="alert">
      <Notice title="This view could not load">
        <p>{message}</p>
        <Button onClick={onRetry}>Try again</Button>
      </Notice>
    </div>
  );
}

export function Skeleton({ height, width = '100%' }: { height: number; width?: number | string }) {
  return <div className={styles.skeleton} style={{ height, width }} aria-hidden />;
}
