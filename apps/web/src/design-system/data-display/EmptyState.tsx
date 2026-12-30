import type { ReactNode } from 'react';
import { Button } from '../primitives';
import styles from './data-display.module.css';

export interface EmptyStateProps {
  title: string;
  description?: string;
  icon?: ReactNode;
  actionLabel?: string;
  onAction?: () => void;
  compact?: boolean;
  className?: string;
}

export function EmptyState({ title, description, icon = '○', actionLabel, onAction, compact = false, className }: EmptyStateProps) {
  return (
    <section className={[styles.feedbackState, compact && styles.feedbackCompact, className].filter(Boolean).join(' ')} role="status">
      <span className={styles.feedbackIcon} aria-hidden="true">{icon}</span>
      <strong>{title}</strong>
      {description && <p>{description}</p>}
      {actionLabel && onAction && <Button size="sm" variant="secondary" onClick={onAction}>{actionLabel}</Button>}
    </section>
  );
}
