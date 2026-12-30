import { useState } from 'react';
import type { ColumnDef } from '@tanstack/react-table';
import { Badge, Button } from '../primitives';
import { DataStatus, type DataState } from './DataStatus';
import { RuntimeStatusPanel, type RuntimeHealth } from './RuntimeStatusPanel';
import { DataFreshness } from './DataFreshness';
import { DataTable } from './DataTable';
import { EmptyState } from './EmptyState';
import { ErrorState } from './ErrorState';
import { FinancialValue } from './FinancialValue';
import { LoadingState } from './LoadingState';
import { MetricCard } from './MetricCard';
import { MetricGroup } from './MetricGroup';
import { PriceChange } from './PriceChange';
import { Skeleton } from './Skeleton';
import { Timestamp } from './Timestamp';
import styles from './gallery.module.css';

type SampleRow = { code: string; name: string; close: number; change: number };
const rows: SampleRow[] = [
  { code: 'SYN-600000', name: '合成样本甲', close: 12.34, change: 0.24 },
  { code: 'SYN-000001', name: '合成样本乙', close: 9.87, change: -0.13 },
  { code: 'SYN-300750', name: '合成样本丙', close: 45.67, change: 0 },
];
const columns: ColumnDef<SampleRow, unknown>[] = [
  { accessorKey: 'code', header: '证券代码' },
  { accessorKey: 'name', header: '证券名称', enableSorting: false },
  { accessorKey: 'close', header: '示例价格', cell: info => <FinancialValue value={info.getValue<number>()} decimals={2} unit="元" /> },
  { accessorKey: 'change', header: '涨跌额', cell: info => <PriceChange value={info.getValue<number>()} /> },
];
const health: RuntimeHealth = {
  service: 'quantstudio-market',
  status: 'healthy',
  center: 'online',
  version: 'fixture-runtime-v1',
  data_mode: 'synthetic',
  local_tdx: 'unavailable',
  local_worker: 'unknown',
};

export function DataFeedbackGallery() {
  const [theme, setTheme] = useState<'dark' | 'light'>('dark');
  const [state, setState] = useState<DataState>('available');
  const [retryCount, setRetryCount] = useState(0);
  const [code, setCode] = useState('');
  const [login, setLogin] = useState('');
  const [sortKey, setSortKey] = useState('none');

  const retry = () => setRetryCount(value => value + 1);
  return (
    <main className={styles.page} data-testid="data-feedback-gallery">
      <header className={styles.header}>
        <div><p className={styles.eyebrow}>QUANTSTUDIO · DESIGN SYSTEM</p><h1>数据与反馈组件</h1><p>DS-03 · Data & Feedback / 状态、金融数值、指标与表格</p></div>
        <div className={styles.headerActions}><Badge tone="info" dot>合成样例</Badge><Button data-testid="feedback-toggle-theme" size="sm" variant="secondary" onClick={() => setTheme(value => { const next = value === 'dark' ? 'light' : 'dark'; document.documentElement.dataset.theme = next; return next; })}>切换{theme === 'dark' ? '浅色' : '深色'}主题</Button></div>
      </header>

      <section className={styles.section}>
        <div className={styles.sectionHeading}><div><h2>DataStatus · 七态</h2><p>状态、来源、更新时间、版本和质量均显式表达。</p></div><Badge>7 states</Badge></div>
        <div className={styles.stateGrid}>
          {(['available', 'empty', 'unavailable', 'loading', 'error', 'stale', 'unknown'] as DataState[]).map(item => (
            <button type="button" key={item} className={styles.stateButton} aria-pressed={state === item} onClick={() => setState(item)}>{item}</button>
          ))}
        </div>
        <DataStatus state={state} title={`数据状态：${state}`} description="本组件示例使用确定性合成样本，不代表生产行情。" source="SYNTHETIC_FIXTURE" updatedAt="2026-12-30T09:30:00Z" version="fixture-v1" quality="SYNTHETIC_ONLY" actionLabel={state === 'error' ? '重试' : undefined} onAction={state === 'error' ? retry : undefined} data-testid="gallery-data-status" />
        <p className={styles.helper} data-testid="feedback-retry-count">重试触发：{retryCount} 次</p>
      </section>

      <section className={styles.section}>
        <div className={styles.sectionHeading}><div><h2>MetricCard / FinancialValue / PriceChange</h2><p>单位、精度、缺失值和 A 股涨跌语义由调用方明确指定。</p></div></div>
        <MetricGroup columns={3}>
          <MetricCard title="示例总资产" value={1234567.89} currency="CNY" decimals={2} change={1234.5} changePercent={1.25} description="SYNTHETIC / DEMO · 不代表真实账户" />
          <MetricCard title="示例成交量" value={987654} unit="股" decimals={0} change={-1200} changePercent={-0.42} description="合成测试值" />
          <MetricCard title="缺失指标" value={null} unit="元" description="缺失值不会被格式化为 0" />
        </MetricGroup>
        <div className={styles.valueExamples}>
          <span>正涨：<PriceChange value={1.23} percent={2.4} /></span>
          <span>下跌：<PriceChange value={-0.56} percent={-1.2} /></span>
          <span>平盘：<PriceChange value={0} percent={0} /></span>
          <span>缺失：<FinancialValue value={null} emptyLabel="缺失" /></span>
          <span>时点：<Timestamp value="2026-12-30T09:30:00Z" timeZone="Asia/Shanghai" /></span>
          <DataFreshness state="stale" updatedAt="2026-12-30T08:00:00Z" timeZone="Asia/Shanghai" source="SYNTHETIC_FIXTURE" />
        </div>
      </section>

      <section className={styles.section}>
        <div className={styles.sectionHeading}><div><h2>DataTable · 排序与空态</h2><p>保留 TanStack Table 数据模型；表格容器独立滚动。</p></div><Badge>TanStack</Badge></div>
        <DataTable data={rows} columns={columns} ariaLabel="合成证券样本表" caption="合成证券样本表" getRowId={row => row.code} />
        <div className={styles.tableActions}>
          <Button size="sm" variant="secondary" onClick={() => setSortKey(value => value === 'none' ? 'empty' : 'none')}>切换空数据示例</Button>
          <span className={styles.helper} data-testid="table-mode">{sortKey === 'none' ? '3 条合成样本' : '0 条样本'}</span>
        </div>
        {sortKey === 'empty' && <DataTable data={[]} columns={columns} ariaLabel="空数据示例表" emptyTitle="暂无证券记录" emptyDescription="调整筛选条件或检查数据版本后重试。" />}
      </section>

      <section className={styles.section}>
        <div className={styles.sectionHeading}><div><h2>Empty / Error / Loading / Skeleton</h2><p>状态组件可独立使用，也可嵌入面板和表格。</p></div></div>
        <div className={styles.feedbackGrid}>
          <EmptyState title="暂无研究结果" description="运行筛选后，符合条件的记录会显示在这里。" actionLabel="打开研究中心" onAction={retry} />
          <ErrorState title="数据读取失败" description="合成测试故障：请求暂时不可用。" onRetry={retry} />
          <LoadingState title="正在计算" description="正在准备合成回测结果。" />
        </div>
        <div className={styles.skeletonExamples} data-testid="gallery-skeletons"><Skeleton variant="circle" width={36} height={36} /><Skeleton variant="text" count={3} width="70%" /><Skeleton variant="rect" width="100%" height={54} /></div>
        <p className={styles.helper}>重试触发：{retryCount} 次</p>
      </section>

      <section className={styles.section}>
        <div className={styles.sectionHeading}><div><h2>RuntimeStatusPanel · 服务状态</h2><p>展示组件只接收状态 Props；API 检查和授权由外层工作区负责。</p></div></div>
        <RuntimeStatusPanel mode="API 合成验证" health={health} error="" code={code} login={login} onCodeChange={setCode} onRetry={retry} onEnroll={() => { setLogin('合成验证：未发送授权请求'); setCode(''); }} />
        <p className={styles.helper}>重试触发：{retryCount} 次</p>
      </section>

      <footer className={styles.footer}>QuantStudio Design System · DS-03 · 合成组件验收环境</footer>
    </main>
  );
}
