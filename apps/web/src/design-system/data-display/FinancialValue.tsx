import type { HTMLAttributes } from 'react';
import styles from './data-display.module.css';

export interface FinancialValueProps extends Omit<HTMLAttributes<HTMLSpanElement>, 'children'> {
  value: number | null | undefined;
  decimals?: number;
  currency?: string;
  unit?: string;
  locale?: string;
  emptyLabel?: string;
  signDisplay?: Intl.NumberFormatOptions['signDisplay'];
}

export function FinancialValue({
  value,
  decimals,
  currency,
  unit,
  locale = 'zh-CN',
  emptyLabel = '—',
  signDisplay = 'auto',
  className,
  ...props
}: FinancialValueProps) {
  const valid = typeof value === 'number' && Number.isFinite(value);
  if (!valid) return <span {...props} className={[styles.financialValue, styles.missingValue, className].filter(Boolean).join(' ')}>{emptyLabel}</span>;

  const precision = Number.isInteger(decimals) ? Math.max(0, Math.min(12, decimals as number)) : undefined;
  const options: Intl.NumberFormatOptions = {
    style: currency ? 'currency' : 'decimal',
    ...(currency ? { currency } : {}),
    minimumFractionDigits: precision ?? 0,
    maximumFractionDigits: precision ?? 6,
    signDisplay,
  };
  const formatted = new Intl.NumberFormat(locale, options).format(value as number);
  return <span {...props} className={[styles.financialValue, className].filter(Boolean).join(' ')} data-value={value}>
    <span>{formatted}</span>{unit && <span className={styles.valueUnit}>{unit}</span>}
  </span>;
}
