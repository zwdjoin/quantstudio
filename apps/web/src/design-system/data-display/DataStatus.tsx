import type { HTMLAttributes, ReactNode } from 'react';
import { Button } from '../primitives';
import styles from './data-display.module.css';

export type DataState = 'available' | 'empty' | 'unavailable' | 'loading' | 'error' | 'stale' | 'unknown';

const stateText: Record<DataState, string> = {
  available: '可用',
  empty: '暂无数据',
  unavailable: '尚未接入',
  loading: '加载中',
  error: '加载失败',
  stale: '数据过期',
  unknown: '数据未知',
};

const stateGlyph: Record<DataState, string> = {
  available: '✓',
  empty: '○',
  unavailable: '⊘',
  loading: '◌',
  error: '!',
  stale: '◷',
  unknown: '?',
};

export interface DataStatusProps extends Omit<HTMLAttributes<HTMLElement>, 'title'> {
  state: DataState;
  title?: string;
  description?: string;
  source?: string;
  updatedAt?: string;
  version?: string;
  quality?: string;
  actionLabel?: string;
  onAction?: () => void;
  icon?: ReactNode;
}

export function DataStatus({
  state,
  title,
  description,
  source,
  updatedAt,
  version,
  quality,
  actionLabel,
  onAction,
  icon,
  className,
  ...props
}: DataStatusProps) {
  const metadata = [
    source ? ['来源', source] : null,
    updatedAt ? ['更新时间', updatedAt] : null,
    version ? ['版本', version] : null,
    quality ? ['质量', quality] : null,
  ].filter((item): item is [string, string] => item !== null);

  return (
    <section
      {...props}
      className={[styles.status, 'data-status', `state-${state}`, className].filter(Boolean).join(' ')}
      data-state={state}
      role="status"
      aria-live={state === 'error' ? 'assertive' : 'polite'}
      aria-label={`${title || '数据状态'}：${stateText[state]}`}
    >
      <span className={[styles.statusIcon, 'data-status-icon'].join(' ')} data-state={state} aria-hidden="true">
        {icon ?? stateGlyph[state]}
      </span>
      <div className={[styles.statusCopy, 'data-status-copy'].join(' ')}>
        <strong>{title || stateText[state]}</strong>
        {description && <p className={styles.statusDescription}>{description}</p>}
        {metadata.length > 0 && (
          <small className={[styles.statusMetadata, 'data-status-metadata'].join(' ')}>
            来源：{source || '未知'}　更新时间：{updatedAt || '未知'}　版本：{version || '未知'}　质量：{quality || '未知'}
          </small>
        )}
      </div>
      {actionLabel && onAction && (
        <Button className={styles.statusAction} size="sm" variant="secondary" onClick={onAction}>
          {actionLabel}
        </Button>
      )}
    </section>
  );
}

export { stateText as dataStateLabels };
