import type { HTMLAttributes } from 'react';
import { FinancialValue } from './FinancialValue';
import { PriceChange } from './PriceChange';
import styles from './data-display.module.css';

export interface MetricCardProps extends Omit<HTMLAttributes<HTMLElement>, 'title'> {
  title: string;
  value: number | null | undefined;
  unit?: string;
  currency?: string;
  decimals?: number;
  change?: number | null;
  changePercent?: number | null;
  description?: string;
}

export function MetricCard({
  title,
  value,
  unit,
  currency,
  decimals,
  change,
  changePercent,
  description,
  className,
  ...props
}: MetricCardProps) {
  return (
    <article {...props} className={[styles.metricCard, className].filter(Boolean).join(' ')}>
      <span className={styles.metricLabel}>{title}</span>
      <strong className={styles.metricValue}><FinancialValue value={value} unit={unit} currency={currency} decimals={decimals} /></strong>
      {(change !== undefined || changePercent !== undefined) && (
        <PriceChange value={change} percent={changePercent} />
      )}
      {description && <small className={styles.metricDescription}>{description}</small>}
    </article>
  );
}
