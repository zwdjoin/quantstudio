import { MetricCard, MetricGroup } from '../data-display';
import styles from './domain.module.css';

export interface BacktestMetric {
  id: string;
  label: string;
  value: number | null;
  unit?: string;
  currency?: string;
  decimals?: number;
  description?: string;
}

export interface BacktestSummaryProps {
  metrics: BacktestMetric[];
  columns?: 2 | 3 | 4 | 5 | 6;
  title?: string;
  source?: string;
  className?: string;
}

export function BacktestSummary({
  metrics,
  columns = 4,
  title = '回测绩效摘要',
  source,
  className,
}: BacktestSummaryProps) {
  return (
    <section className={[styles.backtestSummary, className].filter(Boolean).join(' ')} data-testid="backtest-summary">
      <header className={styles.domainHeading}>
        <h3>{title}</h3>
        {source && <small>{source}</small>}
      </header>
      <MetricGroup columns={columns}>
        {metrics.map(metric => (
          <MetricCard
            key={metric.id}
            title={metric.label}
            value={metric.value}
            unit={metric.unit}
            currency={metric.currency}
            decimals={metric.decimals}
            description={metric.description}
          />
        ))}
      </MetricGroup>
    </section>
  );
}
