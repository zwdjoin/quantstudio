import type { HTMLAttributes } from 'react';
import { DataFreshness, FinancialValue, PriceChange, type FreshnessState } from '../data-display';
import styles from './domain.module.css';

export interface QuoteHeaderProps extends HTMLAttributes<HTMLElement> {
  symbol: string;
  name: string;
  market?: string;
  exchange?: string;
  price: number | null;
  change?: number | null;
  changePercent?: number | null;
  currency?: string;
  unit?: string;
  decimals?: number;
  source?: string;
  updatedAt?: string;
  freshness?: FreshnessState;
}

export function QuoteHeader({
  symbol,
  name,
  market,
  exchange,
  price,
  change,
  changePercent,
  currency,
  unit,
  decimals,
  source,
  updatedAt,
  freshness,
  className,
  ...props
}: QuoteHeaderProps) {
  return (
    <section {...props} className={[styles.quoteHeader, className].filter(Boolean).join(' ')} data-testid="quote-header">
      <div className={styles.quoteIdentity}>
        <h2>{name}</h2>
        <span>{symbol}{exchange ? ` · ${exchange}` : ''}{market ? ` · ${market}` : ''}</span>
      </div>
      <div className={styles.quotePrice}>
        <FinancialValue value={price} currency={currency} unit={unit} decimals={decimals} />
        {(change !== undefined || changePercent !== undefined) && <PriceChange value={change} percent={changePercent} />}
      </div>
      {(freshness || source || updatedAt) && (
        <div className={styles.quoteMeta}>
          {freshness && <DataFreshness state={freshness} updatedAt={updatedAt} source={source} />}
          {!freshness && <small>{source || '数据来源未知'}{updatedAt ? ` · ${updatedAt}` : ''}</small>}
        </div>
      )}
    </section>
  );
}
