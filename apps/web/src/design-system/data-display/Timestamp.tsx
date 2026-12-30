import type { HTMLAttributes } from 'react';
import styles from './data-display.module.css';

export interface TimestampProps extends Omit<HTMLAttributes<HTMLTimeElement>, 'children'> {
  value: string | number | Date | null | undefined;
  locale?: string;
  timeZone?: string;
  emptyLabel?: string;
  dateOnly?: boolean;
}

export function Timestamp({
  value,
  locale = 'zh-CN',
  timeZone,
  emptyLabel = '—',
  dateOnly = false,
  className,
  ...props
}: TimestampProps) {
  if (value === null || value === undefined || value === '') {
    return <time {...props} className={[styles.timestamp, className].filter(Boolean).join(' ')}>{emptyLabel}</time>;
  }

  if (value instanceof Date && !Number.isFinite(value.getTime())) {
    return <time {...props} className={[styles.timestamp, className].filter(Boolean).join(' ')}>{emptyLabel}</time>;
  }
  const raw = value instanceof Date ? value.toISOString() : String(value);
  if (dateOnly || /^\d{4}-\d{2}-\d{2}$/.test(raw)) {
    return <time {...props} className={[styles.timestamp, className].filter(Boolean).join(' ')} dateTime={raw}>{raw.slice(0, 10)}</time>;
  }

  const date = value instanceof Date ? value : new Date(value);
  if (!Number.isFinite(date.getTime())) {
    return <time {...props} className={[styles.timestamp, className].filter(Boolean).join(' ')}>{emptyLabel}</time>;
  }

  const formatted = new Intl.DateTimeFormat(locale, {
    year: 'numeric', month: '2-digit', day: '2-digit',
    hour: '2-digit', minute: '2-digit', second: '2-digit',
    ...(timeZone ? { timeZone } : {}),
  }).format(date);
  return <time {...props} className={[styles.timestamp, className].filter(Boolean).join(' ')} dateTime={date.toISOString()}>{formatted}</time>;
}
