import type { HTMLAttributes } from 'react';
import { FinancialValue } from './FinancialValue';
import styles from './data-display.module.css';

export interface PriceChangeProps extends Omit<HTMLAttributes<HTMLSpanElement>, 'children'> {
  value: number | null | undefined;
  percent?: number | null;
  decimals?: number;
  percentDecimals?: number;
  emptyLabel?: string;
}

export function PriceChange({
  value,
  percent,
  decimals = 2,
  percentDecimals = 2,
  emptyLabel = '—',
  className,
  ...props
}: PriceChangeProps) {
  const direction = typeof value === 'number' && Number.isFinite(value)
    ? value > 0 ? 'up' : value < 0 ? 'down' : 'flat'
    : 'unknown';
  const directionLabel = direction === 'up' ? '上涨' : direction === 'down' ? '下跌' : direction === 'flat' ? '平盘' : '涨跌未知';
  return (
    <span {...props} className={[styles.priceChange, className].filter(Boolean).join(' ')} data-direction={direction} aria-label={direction === 'unknown' ? directionLabel : `${directionLabel} ${value}${percent == null ? '' : `，涨跌幅 ${percent}%`}`}>
      <FinancialValue value={value} decimals={decimals} signDisplay="always" emptyLabel={emptyLabel} />
      {percent !== undefined && percent !== null && (
        <small><FinancialValue value={percent} decimals={percentDecimals} unit="%" signDisplay="always" /></small>
      )}
    </span>
  );
}
