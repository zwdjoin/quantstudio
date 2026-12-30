import type { ReactNode } from 'react';
import styles from './data-display.module.css';

export interface LoadingStateProps {
  title?: string;
  description?: string;
  icon?: ReactNode;
  compact?: boolean;
  className?: string;
}

export function LoadingState({ title = '加载中', description, icon, compact = false, className }: LoadingStateProps) {
  return (
    <section className={[styles.feedbackState, styles.feedbackLoading, compact && styles.feedbackCompact, className].filter(Boolean).join(' ')} role="status" aria-live="polite" aria-busy="true">
      <span className={styles.feedbackIcon} aria-hidden="true">{icon ?? <span className={styles.spinner} />}</span>
      <strong>{title}</strong>
      {description && <p>{description}</p>}
    </section>
  );
}
