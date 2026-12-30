import type { HTMLAttributes } from 'react';
import { Badge } from '../primitives';
import { Timestamp } from './Timestamp';
import styles from './data-display.module.css';

export type FreshnessState = 'fresh' | 'stale' | 'unknown';

export interface DataFreshnessProps extends HTMLAttributes<HTMLDivElement> {
  state: FreshnessState;
  updatedAt?: string | number | Date | null;
  source?: string;
  label?: string;
  timeZone?: string;
}

const freshnessCopy: Record<FreshnessState, string> = {
  fresh: '数据新鲜',
  stale: '数据过期',
  unknown: '更新时间未知',
};

export function DataFreshness({ state, updatedAt, source, label, timeZone, className, ...props }: DataFreshnessProps) {
  const tone = state === 'fresh' ? 'success' : state === 'stale' ? 'warning' : 'neutral';
  return (
    <div {...props} className={[styles.freshness, className].filter(Boolean).join(' ')} data-freshness={state}>
      <Badge tone={tone} dot>{label || freshnessCopy[state]}</Badge>
      {updatedAt != null && <span className={styles.freshnessTime}><Timestamp value={updatedAt} timeZone={timeZone} /></span>}
      {source && <span className={styles.freshnessSource}>{source}</span>}
    </div>
  );
}
