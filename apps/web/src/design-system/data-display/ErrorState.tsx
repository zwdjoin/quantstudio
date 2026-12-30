import type { ReactNode } from 'react';
import { Button } from '../primitives';
import styles from './data-display.module.css';

export interface ErrorStateProps {
  title?: string;
  description?: string;
  icon?: ReactNode;
  retryLabel?: string;
  onRetry?: () => void;
  compact?: boolean;
  className?: string;
}

export function ErrorState({ title = '加载失败', description, icon = '!', retryLabel = '重试', onRetry, compact = false, className }: ErrorStateProps) {
  return (
    <section className={[styles.feedbackState, styles.feedbackError, compact && styles.feedbackCompact, className].filter(Boolean).join(' ')} role="alert" aria-live="assertive">
      <span className={styles.feedbackIcon} aria-hidden="true">{icon}</span>
      <strong>{title}</strong>
      {description && <p>{description}</p>}
      {onRetry && <Button size="sm" variant="secondary" onClick={onRetry}>{retryLabel}</Button>}
    </section>
  );
}
