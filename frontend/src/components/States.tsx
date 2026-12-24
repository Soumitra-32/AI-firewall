import type { ReactNode } from 'react';
import { Button } from './Button';
import styles from './States.module.css';

export function LoadingState({ label, rows = 5 }: { label: string; rows?: number }) {
  return (
    <div role="status" className={styles.skeleton}>
      <span className="visually-hidden">{label}</span>
      {Array.from({ length: rows }, (_, index) => (
        <div key={index} className={styles.bar} />
      ))}
    </div>
  );
}

export function ErrorState({ error, onRetry }: { error: Error; onRetry: () => void }) {
  return (
    <div role="alert" className={styles.message}>
      <h2>This could not be loaded</h2>
      <p>{error.message}</p>
      <Button onClick={onRetry}>Try again</Button>
    </div>
  );
}

/** Shown above data that is still on screen although refreshing it failed. */
export function StaleNotice({ error }: { error: Error | null }) {
  return (
    error && (
      <p role="alert" className={styles.stale}>
        These results may be out of date. {error.message}
      </p>
    )
  );
}

export function EmptyState({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className={styles.message}>
      <h2>{title}</h2>
      {children}
    </div>
  );
}
