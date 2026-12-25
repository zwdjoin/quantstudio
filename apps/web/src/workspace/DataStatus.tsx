import React from 'react';

export type DataState = 'available' | 'empty' | 'unavailable' | 'loading' | 'error' | 'stale' | 'unknown';
const stateText: Record<DataState, string> = {
  available: '可用', empty: '暂无数据', unavailable: '尚未接入', loading: '加载中',
  error: '加载失败', stale: '数据过期', unknown: '数据未知',
};

export function DataStatus({ state, title, description, source, updatedAt, version, quality, actionLabel, onAction }: {
  state: DataState;
  title?: string;
  description?: string;
  source?: string;
  updatedAt?: string;
  version?: string;
  quality?: string;
  actionLabel?: string;
  onAction?: () => void;
}) {
  return <section className={`data-status state-${state}`} role="status" aria-label={`${title || '数据状态'}：${stateText[state]}`}>
    <span className="data-status-icon" aria-hidden="true">{{available:'●',empty:'○',unavailable:'⊘',loading:'◌',error:'!',stale:'◷',unknown:'?' }[state]}</span>
    <div className="data-status-copy"><strong>{title || stateText[state]}</strong>{description && <p>{description}</p>}
      <small>来源：{source || '未知'}　更新时间：{updatedAt || '未知'}　版本：{version || '未知'}　质量：{quality || '未知'}</small>
    </div>
    {actionLabel && onAction && <button type="button" onClick={onAction}>{actionLabel}</button>}
  </section>;
}
