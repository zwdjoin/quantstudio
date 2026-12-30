import type { HTMLAttributes } from 'react';
import styles from './data-display.module.css';

export interface MetricGroupProps extends HTMLAttributes<HTMLDivElement> {
  columns?: 2 | 3 | 4 | 5 | 6;
}

export function MetricGroup({ columns = 4, className, ...props }: MetricGroupProps) {
  return <div {...props} className={[styles.metricGroup, className].filter(Boolean).join(' ')} data-columns={columns} />;
}
