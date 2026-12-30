import type { ReactNode } from 'react';
import { Button, Select, type SelectOption } from '../primitives';
import styles from './charts.module.css';

export interface ChartToolbarOption {
  value: string;
  label: string;
  disabled?: boolean;
  title?: string;
}

export interface ChartToolbarProps {
  periods?: ChartToolbarOption[];
  period?: string;
  onPeriodChange?: (value: string) => void;
  indicators?: ChartToolbarOption[];
  indicator?: string;
  indicatorLabel?: string;
  onIndicatorChange?: (value: string) => void;
  actions?: ReactNode;
  ariaLabel?: string;
  className?: string;
}

export function ChartToolbar({
  periods = [],
  period,
  onPeriodChange,
  indicators = [],
  indicator,
  indicatorLabel = '技术指标',
  onIndicatorChange,
  actions,
  ariaLabel = '图表工具栏',
  className,
}: ChartToolbarProps) {
  const indicatorOptions: SelectOption[] = indicators.map(item => ({
    value: item.value,
    label: item.label,
    disabled: item.disabled,
  }));

  return (
    <div className={[styles.chartToolbar, className].filter(Boolean).join(' ')} role="toolbar" aria-label={ariaLabel}>
      {periods.length > 0 && (
        <div className={styles.toolbarGroup} role="group" aria-label="图表周期">
          {periods.map(item => (
            <Button
              key={item.value}
              size="sm"
              variant={period === item.value ? 'secondary' : 'ghost'}
              aria-pressed={period === item.value}
              disabled={item.disabled}
              title={item.title}
              onClick={() => onPeriodChange?.(item.value)}
            >
              {item.label}
            </Button>
          ))}
        </div>
      )}
      {indicators.length > 0 && (
        <Select
          size="sm"
          aria-label={indicatorLabel}
          value={indicator ?? ''}
          options={indicatorOptions}
          onChange={event => onIndicatorChange?.(event.currentTarget.value)}
          fieldClassName={styles.toolbarSelect}
        />
      )}
      {actions && <div className={styles.toolbarActions}>{actions}</div>}
    </div>
  );
}
