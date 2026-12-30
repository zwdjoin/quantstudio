import type { CSSProperties } from 'react';
import { FinancialValue } from '../data-display';
import styles from './charts.module.css';

export interface ChartLegendItem {
  id: string;
  label: string;
  color: string;
  value?: number | null;
  unit?: string;
  decimals?: number;
  visible?: boolean;
}

export interface ChartLegendProps {
  items: ChartLegendItem[];
  onToggle?: (id: string) => void;
  ariaLabel?: string;
  className?: string;
}

export function ChartLegend({ items, onToggle, ariaLabel = '图表图例', className }: ChartLegendProps) {
  return (
    <div className={[styles.chartLegend, className].filter(Boolean).join(' ')} role="group" aria-label={ariaLabel}>
      {items.map(item => {
        const content = (
          <>
            <span className={styles.legendSwatch} style={{ '--legend-color': item.color } as CSSProperties} aria-hidden="true" />
            <span>{item.label}</span>
            {item.value !== undefined && <FinancialValue value={item.value} unit={item.unit} decimals={item.decimals} />}
          </>
        );
        return onToggle ? (
          <button
            type="button"
            key={item.id}
            className={styles.legendItem}
            data-visible={item.visible !== false}
            aria-pressed={item.visible !== false}
            onClick={() => onToggle(item.id)}
          >
            {content}
          </button>
        ) : (
          <span key={item.id} className={styles.legendItem} data-visible={item.visible !== false}>
            {content}
          </span>
        );
      })}
    </div>
  );
}
