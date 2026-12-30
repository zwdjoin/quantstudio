import { useCallback, useState } from 'react';
import { CandlestickSeries, type CandlestickData, type IChartApi, type Time } from 'lightweight-charts';
import { Badge, Button } from '../primitives';
import { BacktestSummary, FactorTable, QuoteHeader, type FactorRow } from '../domain';
import { ChartContainer, ChartLegend, ChartToolbar } from './index';
import styles from './gallery.module.css';

const bars: CandlestickData<Time>[] = Array.from({ length: 48 }, (_, index) => {
  const day = new Date(Date.UTC(2026, 10, 1 + index)).toISOString().slice(0, 10);
  const base = 12 + Math.sin(index / 4) * 1.4 + index * 0.035;
  const open = Number(base.toFixed(2));
  const close = Number((base + Math.sin(index * 1.7) * 0.42).toFixed(2));
  return {
    time: `2026-11-${day}` as Time,
    open,
    close,
    high: Number((Math.max(open, close) + 0.28).toFixed(2)),
    low: Number((Math.min(open, close) - 0.24).toFixed(2)),
  };
});

const factorRows: FactorRow[] = [
  { id: 'f-quality', factor: '盈利质量', value: 0.8234, unit: 'score', weight: 0.32, weightUnit: '权重', description: '合成质量因子' },
  { id: 'f-momentum', factor: '价格动量', value: 1.2841, unit: 'score', weight: 0.28, weightUnit: '权重', description: '合成动量因子' },
  { id: 'f-value', factor: '估值水平', value: -0.2145, unit: 'score', weight: 0.22, weightUnit: '权重', description: '合成估值因子' },
  { id: 'f-volatility', factor: '波动风险', value: null, unit: 'score', weight: 0.18, weightUnit: '权重', description: '缺失值样例' },
];

export function ChartFoundationGallery() {
  const [theme, setTheme] = useState<'dark' | 'light'>(() => document.documentElement.dataset.theme === 'light' ? 'light' : 'dark');
  const [state, setState] = useState<'available' | 'loading' | 'empty' | 'error' | 'stale'>('available');
  const [period, setPeriod] = useState('1d');
  const [indicator, setIndicator] = useState('MA');
  const [mounted, setMounted] = useState(true);
  const [mountCount, setMountCount] = useState(0);
  const [disposeCount, setDisposeCount] = useState(0);
  const [visible, setVisible] = useState(true);

  const onReady = useCallback((chart: IChartApi) => {
    setMountCount(value => value + 1);
    const tokens = getComputedStyle(document.documentElement);
    const upColor = tokens.getPropertyValue('--qs-chart-volume-up').trim() || '#ed626b';
    const downColor = tokens.getPropertyValue('--qs-chart-volume-down').trim() || '#32b992';
    const series = chart.addSeries(CandlestickSeries, {
      upColor,
      downColor,
      wickUpColor: upColor,
      wickDownColor: downColor,
      borderVisible: false,
    });
    series.setData(bars);
    chart.timeScale().fitContent();
  }, []);

  const onDispose = useCallback(() => setDisposeCount(value => value + 1), []);
  const toggleTheme = () => {
    const next = theme === 'dark' ? 'light' : 'dark';
    document.documentElement.dataset.theme = next;
    setTheme(next);
  };

  return (
    <main className={styles.page} data-testid="chart-domain-gallery">
      <header className={styles.header}>
        <div><p className={styles.eyebrow}>QUANTSTUDIO · DESIGN SYSTEM</p><h1>图表与量化业务组件</h1><p>DS-04 · Chart Foundation & Domain Components</p></div>
        <div className={styles.headerActions}>
          <Badge tone="info" dot>合成样例 · 非生产行情</Badge>
          <Button size="sm" variant="secondary" onClick={toggleTheme} data-testid="chart-toggle-theme">切换{theme === 'dark' ? '浅色' : '深色'}主题</Button>
        </div>
      </header>

      <section className={styles.section}>
        <div className={styles.sectionHeading}><div><h2>ChartContainer · 生命周期与主题</h2><p>图表实例由容器创建/销毁，ResizeObserver 管理尺寸，主题由语义 Token 映射。</p></div><Badge>Lightweight Charts 5</Badge></div>
        <ChartToolbar
          periods={[{ value: '1d', label: '日线' }, { value: '1w', label: '周线' }, { value: '1m', label: '月线' }]}
          period={period}
          onPeriodChange={setPeriod}
          indicators={[{ value: 'MA', label: 'MA' }, { value: 'EMA', label: 'EMA' }, { value: 'RSI', label: 'RSI' }]}
          indicator={indicator}
          onIndicatorChange={setIndicator}
          actions={<Button size="sm" variant="ghost" onClick={() => setMounted(value => !value)}>{mounted ? '卸载图表' : '重新挂载图表'}</Button>}
        />
        <ChartLegend
          items={[
            { id: 'price', label: '合成价格', color: 'var(--qs-chart-series-1)', visible },
            { id: 'ma', label: 'MA(5)', color: 'var(--qs-chart-series-2)', visible },
          ]}
          onToggle={() => setVisible(value => !value)}
        />
        <div className={styles.chartFrame} data-testid="chart-gallery-frame">
          {mounted ? (
            <ChartContainer
              ariaLabel="合成日线 K 线图"
              height={340}
              state={state}
              statusTitle={state === 'stale' ? '合成数据过期' : undefined}
              statusDescription="全部数据为固定合成样例，不连接 API 或 Provider。"
              source="SYNTHETIC_FIXTURE"
              version="chart-fixture-v1"
              quality="SYNTHETIC_ONLY"
              onReady={onReady}
              onDispose={onDispose}
              onRetry={() => setState('available')}
              testId="chart-canvas"
            />
          ) : <div className={styles.unmounted} data-testid="chart-unmounted">图表已卸载</div>}
        </div>
        <div className={styles.stateControls}>
          {(['available', 'loading', 'empty', 'error', 'stale'] as const).map(value => (
            <Button key={value} size="sm" variant={state === value ? 'secondary' : 'ghost'} aria-pressed={state === value} onClick={() => setState(value)}>{value}</Button>
          ))}
        </div>
        <p className={styles.helper} data-testid="chart-lifecycle-counts">挂载：{mountCount} 次 · 销毁：{disposeCount} 次 · 周期：{period} · 指标：{indicator}</p>
      </section>

      <section className={styles.section}>
        <div className={styles.sectionHeading}><div><h2>QuoteHeader · 行情摘要</h2><p>价格、涨跌、市场、来源和数据新鲜度均由调用方显式提供。</p></div></div>
        <QuoteHeader
          symbol="SYN-600000"
          name="合成样本证券"
          market="A 股"
          exchange="SSE"
          price={12.86}
          decimals={2}
          change={0.24}
          changePercent={1.9}
          currency="CNY"
          source="SYNTHETIC_FIXTURE"
          updatedAt="2026-11-30T07:00:00.000Z"
          freshness="fresh"
        />
      </section>

      <section className={styles.section}>
        <div className={styles.sectionHeading}><div><h2>FactorTable · 因子研究</h2><p>排序复用 TanStack Table，缺失值与单位不作隐式填充。</p></div></div>
        <FactorTable rows={factorRows} />
      </section>

      <section className={styles.section}>
        <BacktestSummary
          source="SYNTHETIC / DEMO · 非真实回测"
          metrics={[
            { id: 'return', label: '累计收益', value: 0.1842, unit: 'ratio', decimals: 4, description: '合成示例' },
            { id: 'drawdown', label: '最大回撤', value: -0.0821, unit: 'ratio', decimals: 4, description: '合成示例' },
            { id: 'sharpe', label: '夏普比率', value: 1.42, decimals: 2, description: '合成示例' },
            { id: 'trades', label: '交易次数', value: 128, unit: '笔', decimals: 0, description: '合成示例' },
          ]}
        />
      </section>

      <footer className={styles.footer}>QuantStudio Design System · DS-04 · 合成组件验收环境</footer>
    </main>
  );
}
