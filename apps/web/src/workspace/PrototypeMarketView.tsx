import React, { useEffect, useRef, useState } from 'react';
import { createChart, CandlestickSeries, HistogramSeries, LineSeries, type IChartApi } from 'lightweight-charts';
import { mockPrototypeAdapter, type DemoCandle, type DemoFundamentals, type DemoSecurity } from '../services/prototype';
import { createDemoMarketService, type MarketBar, type MarketDataResult, type MarketService } from '../services/market';
import type { SecurityMasterRecord } from '../services/securityMaster';
import type { WatchlistService, WatchlistSnapshot } from '../services/watchlist';
import type { FundamentalsService, FundamentalsResult } from '../services/fundamentals';
import { DataStatus } from './DataStatus';
import {useWorkspaceContext} from './WorkspaceShell';
import { ChartToolbar, PageHeader, QuoteHeader } from '../design-system';

const demoMarketService = createDemoMarketService();
const numericQuoteValue = (value: string | number | null | undefined): number | null => {
  if (value === null || value === undefined || value === '') return null;
  const parsed = Number(String(value).replace(/,/g, '').replace(/%/g, '').trim());
  return Number.isFinite(parsed) ? parsed : null;
};
type MarketSecurity = DemoSecurity | SecurityMasterRecord;

function ema(values: number[], period: number) {
  if (!values.length) return [];
  const factor = 2 / (period + 1); let current = values[0];
  return values.map((value, index) => { current = index ? value * factor + current * (1 - factor) : value; return current; });
}
function sma(values: number[], period: number) {
  return values.map((_, index) => index + 1 < period ? null : values.slice(index + 1 - period, index + 1).reduce((sum, value) => sum + value, 0) / period);
}
function rsi(values: number[], period = 14) {
  return values.map((_, index) => {
    if (index < period) return null;
    let gain = 0; let loss = 0;
    for (let i = index - period + 1; i <= index; i++) { const delta = values[i] - values[i - 1]; if (delta > 0) gain += delta; else loss -= delta; }
    return loss === 0 ? 100 : 100 - 100 / (1 + gain / loss);
  });
}

export function PrototypeMarketView({ security, theme, onBack, onOpenResearch, onSelectSecurity, onSelectMasterSecurity, onWatchlistSnapshot, watchlistService, fundamentalsService, marketMode = 'demo', marketService = demoMarketService, marketVersion = '', marketAsOf = '' }: { security: MarketSecurity; theme: string; onBack: () => void; onOpenResearch?: () => void; onSelectSecurity: (security: DemoSecurity) => void; onSelectMasterSecurity: (security: SecurityMasterRecord, version: string, asOf: string, receivedAt: string) => void; onWatchlistSnapshot: (snapshot: WatchlistSnapshot) => void; watchlistService: WatchlistService; fundamentalsService: FundamentalsService; marketMode?: 'demo' | 'api'; marketService?: MarketService; marketVersion?: string; marketAsOf?: string }) {
  const workspace=useWorkspaceContext();
  const apiSecurity = 'instrumentId' in security ? security : null;
  const demoSecurity = 'id' in security ? security : null;
  const securityId = apiSecurity?.instrumentId || demoSecurity!.id;
  const priceHost = useRef<HTMLDivElement>(null); const volumeHost = useRef<HTMLDivElement>(null); const indicatorHost = useRef<HTMLDivElement>(null); const rsiHost = useRef<HTMLDivElement>(null); const charts = useRef<IChartApi[]>([]);
  const [maPeriod, setMaPeriod] = useState(5); const [period, setPeriod] = useState('日K'); const initialEnd = marketAsOf ? marketAsOf.slice(0, 10) : new Date().toISOString().slice(0, 10); const [rangeEnd, setRangeEnd] = useState(()=>workspace.value.date_range?.end||initialEnd); const [rangeStart, setRangeStart] = useState(() => workspace.value.date_range?.start||new Date(Date.UTC(Number(initialEnd.slice(0,4))-2, Number(initialEnd.slice(5,7))-1, Number(initialEnd.slice(8,10)))).toISOString().slice(0,10)); const [indicator, setIndicator] = useState('MACD'); const [priceView, PriceView] = useState<'raw' | 'adjusted'>('raw'); const [rows, setRows] = useState<MarketBar[]>([]); const [marketData, MarketData] = useState<MarketDataResult | null>(null); const [marketError, MarketError] = useState(''); const [retry, Retry] = useState(0); const [watchlist, setWatchlist] = useState<WatchlistSnapshot | null>(null); const [watchlistError, WatchlistErrorMessage] = useState(''); const [watchlistBusy, WatchlistBusy] = useState(false); const [watchlistRetry, WatchlistRetry] = useState(0); const [securities, setSecurities] = useState<DemoSecurity[]>([]); const [pool, setPool] = useState<string[]>([]); const [fundamentals, setFundamentals] = useState<DemoFundamentals | null>(null); const [fundamentalResult, FundamentalResult] = useState<FundamentalsResult | null>(null); const [fundamentalError, FundamentalError] = useState(''); const [fundamentalRetry, FundamentalRetry] = useState(0); const [busy, setBusy] = useState(true); const [watchlistReady, setWatchlistReady] = useState(false); const [activeBottom, setActiveBottom] = useState('研究记录');
  useEffect(()=>{if(rangeStart<=rangeEnd)workspace.update({date_range:{start:rangeStart,end:rangeEnd}});},[rangeStart,rangeEnd]);
  const pendingWatchlistAction = useRef<(() => Promise<WatchlistSnapshot>) | null>(null);
  useEffect(() => { let active = true; const controller = new AbortController(); setWatchlistReady(false); WatchlistErrorMessage(''); void Promise.all([watchlistService.load('我的自选', controller.signal), mockPrototypeAdapter.getSecurities(), mockPrototypeAdapter.getResearchPool()]).then(([snapshot, directory, currentPool]) => { if (active) { setWatchlist(snapshot); onWatchlistSnapshot(snapshot); setSecurities(directory); setPool(currentPool); setWatchlistReady(true); } }).catch(error => { if (active && !controller.signal.aborted) { WatchlistErrorMessage(error instanceof Error ? error.message : '自选读取失败'); setWatchlistReady(true); } }); return () => { active = false; controller.abort(); }; }, [watchlistService, watchlistRetry]);
  useEffect(() => {
    const controller = new AbortController(); const now = new Date(); const end = rangeEnd; const startDate = rangeStart;
    setBusy(true); MarketError(''); MarketData(null); setRows([]);
    if (startDate > end) { MarketError('起始日期不能晚于结束日期'); setBusy(false); return () => controller.abort(); }
    void marketService.getBars({ instrumentId: securityId, start: startDate, end, asOf: marketAsOf || now.toISOString(), version: marketMode === 'api' ? marketVersion : 'DEMO-2026.12', priceView, anchor: end, period: period === '周K' ? '1w' : period === '月K' ? '1M' : '1d' }, controller.signal).then(result => { if (!controller.signal.aborted) { MarketData(result); setRows(result.bars); setBusy(false); } }).catch(error => { if (!controller.signal.aborted) { MarketError(error instanceof Error ? error.message : '行情加载失败'); setBusy(false); } });
    return () => controller.abort();
  }, [securityId, period, priceView, marketService, marketMode, marketVersion, marketAsOf, rangeStart, rangeEnd, retry]);
  useEffect(() => { if (!demoSecurity) { setFundamentals(null); return; } let active = true; setFundamentals(null); void mockPrototypeAdapter.getFundamentals(demoSecurity.id).then(value => { if (active) setFundamentals(value); }); return () => { active = false; }; }, [demoSecurity?.id]);
  useEffect(() => { if (marketMode !== 'api') { FundamentalResult(null); FundamentalError(''); return; } const controller = new AbortController(); FundamentalResult(null); FundamentalError(''); void fundamentalsService.query({ instrumentId: securityId, version: marketVersion, asOf: marketAsOf || new Date().toISOString() }, controller.signal).then(result => { if (!controller.signal.aborted) FundamentalResult(result); }).catch(error => { if (!controller.signal.aborted) FundamentalError(error instanceof Error ? error.message : '基本面读取失败'); }); return () => controller.abort(); }, [fundamentalsService, marketMode, marketVersion, marketAsOf, securityId, fundamentalRetry]);
  useEffect(() => {
    if (!priceHost.current || !volumeHost.current || !indicatorHost.current || rows.length === 0) return;
    const color = theme === 'light' ? '#334c63' : '#9aadc0'; const background = theme === 'light' ? '#f4f7fa' : '#0b1420'; const grid = theme === 'light' ? '#d0dbe5' : '#192a3d';
    const options = (host: HTMLDivElement) => ({ autoSize: true, layout: { background: { color: background } as any, textColor: color, fontSize: 10 }, grid: { vertLines: { color: grid }, horzLines: { color: grid } }, rightPriceScale: { borderColor: grid }, timeScale: { borderColor: grid, timeVisible: false, rightOffset: 2 } });
    const price = createChart(priceHost.current, options(priceHost.current));
    const candleSeries = price.addSeries(CandlestickSeries, { upColor: '#ef5965', downColor: '#20b58a', wickUpColor: '#ef5965', wickDownColor: '#20b58a', borderVisible: false });
    candleSeries.setData(rows.map(row => row.status === 'SUSPENDED' || row.open === null || row.high === null || row.low === null || row.close === null ? { time: row.time } : { time: row.time, open: row.open, high: row.high, low: row.low, close: row.close }));
    const pricedRows = rows.filter((row): row is MarketBar & { close: number; open: number } => row.close !== null && row.open !== null);
    const closes = pricedRows.map(row => row.close); const values = indicator === 'EMA' ? ema(closes, 5) : closes.map((_, index) => index < 4 ? null : closes.slice(index - 4, index + 1).reduce((sum, value) => sum + value, 0) / 5);
    const averageColors = ['#e9b849', '#48b5f2', '#bf73dc', '#31c394'];
    [maPeriod, 10, 20, 60].forEach((period, index) => {
      const average = price.addSeries(LineSeries, { color: averageColors[index], lineWidth: 1, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false });
      const averageValues = sma(closes, period);
      average.setData(pricedRows.flatMap((row, rowIndex) => averageValues[rowIndex] === null ? [] : [{ time: row.time, value: averageValues[rowIndex]! }]));
      if (index === 0) priceHost.current!.dataset.maSeries = JSON.stringify(average.data());
    });
    if (indicator === 'MA' || indicator === 'EMA') { const average = price.addSeries(LineSeries, { color: indicator === 'MA' ? '#efbf4b' : '#b276ed', lineWidth: 2, priceLineVisible: false }); average.setData(pricedRows.flatMap((row, index) => values[index] === null ? [] : [{ time: row.time, value: values[index]! }])); }
    price.timeScale().fitContent();
    const volumeChart = createChart(volumeHost.current, options(volumeHost.current));
    const volumes = volumeChart.addSeries(HistogramSeries, { priceFormat: { type: 'volume' }, priceLineVisible: false });
    volumes.setData(rows.map(row => ({ time: row.time, value: row.volume, color: row.close !== null && row.open !== null && row.close >= row.open ? '#9a4050' : '#26765f' }))); volumeChart.timeScale().fitContent();
    let indicatorSeries: any = null;
    const indicatorChart = createChart(indicatorHost.current, options(indicatorHost.current));
    if (indicator === 'MACD') {
      const fast = ema(closes, 12); const slow = ema(closes, 26); const diff = fast.map((value, index) => value - slow[index]); const signal = ema(diff, 9);
      const histogram = indicatorChart.addSeries(HistogramSeries, { priceLineVisible: false });
      indicatorSeries = histogram;
      histogram.setData(pricedRows.map((row, index) => ({ time: row.time, value: diff[index] - signal[index], color: diff[index] >= signal[index] ? '#e7525e' : '#20ae82' })));
    } else {
      if (indicator !== '无') {
        const line = indicatorChart.addSeries(LineSeries, { color: indicator === 'RSI' ? '#e5b84a' : indicator === 'EMA' ? '#b276ed' : '#4eacfa', lineWidth: 2, priceLineVisible: false });
        indicatorSeries = line;
        if (indicator === 'RSI') { const rsiValues = rsi(closes); line.setData(pricedRows.flatMap((row, index) => { const value = rsiValues[index]; return value === null ? [] : [{ time: row.time, value }]; })); }
        else line.setData(pricedRows.flatMap((row, index) => values[index] === null ? [] : [{ time: row.time, value: values[index]! }]));
        if (indicator === 'RSI') { line.createPriceLine({ price: 70, color: '#9b6270', lineStyle: 2, axisLabelVisible: true, title: '70' }); line.createPriceLine({ price: 30, color: '#468c75', lineStyle: 2, axisLabelVisible: true, title: '30' }); }
      }
    }
    indicatorChart.timeScale().fitContent();
    const rsiChart = createChart(rsiHost.current!, options(rsiHost.current!));
    const rsiLine = rsiChart.addSeries(LineSeries, { color: '#d4b344', lineWidth: 1, priceLineVisible: false });
    const rsiValues = rsi(closes);
    rsiLine.setData(pricedRows.flatMap((row, index) => rsiValues[index] === null ? [] : [{ time: row.time, value: rsiValues[index]! }]));
    rsiHost.current!.dataset.rsiSeries = JSON.stringify(rsiLine.data());
    priceHost.current!.dataset.candleSeries = JSON.stringify(candleSeries.data());
    rsiLine.createPriceLine({ price: 70, color: '#865864', lineStyle: 2 });
    rsiLine.createPriceLine({ price: 30, color: '#397962', lineStyle: 2 });
    rsiChart.timeScale().fitContent();
    charts.current = [price, volumeChart, indicatorChart, rsiChart];
    let syncing = false;
    charts.current.forEach((chart, index) => chart.timeScale().subscribeVisibleLogicalRangeChange(range => {
      const host = [priceHost, volumeHost, indicatorHost, rsiHost][index].current;
      if (host) host.dataset.visibleRange = JSON.stringify(range);
      if (!range || syncing) return;
      syncing = true; charts.current.filter(other => other !== chart).forEach(other => other.timeScale().setVisibleLogicalRange(range)); syncing = false;
    }));
    let crosshairSyncing = false;
    const targets = [candleSeries, volumes, indicatorSeries, rsiLine];
    charts.current.forEach((chart, index) => chart.subscribeCrosshairMove(param => {
      if (crosshairSyncing) return;
      crosshairSyncing = true;
      const hosts = [priceHost, volumeHost, indicatorHost, rsiHost];
      charts.current.forEach((other, targetIndex) => {
        if (hosts[targetIndex].current) hosts[targetIndex].current!.dataset.crosshairTime = String(param.time || '');
        if (other === chart) return;
        const series = targets[targetIndex];
        const rowIndex = rows.findIndex(row => row.time === param.time);
        if (!param.time || rowIndex < 0 || !series) { other.clearCrosshairPosition(); return; }
        const point = series.data().find((item: any) => item.time === param.time);
        const value = point && ('value' in point ? point.value : 'close' in point ? point.close : null);
        if (value !== null && value !== undefined) other.setCrosshairPosition(value, param.time, series);
      });
      crosshairSyncing = false;
    }));
    return () => { charts.current.forEach(chart => chart.remove()); charts.current = []; };
  }, [rows, theme, indicator, maPeriod]);
  const favorite = Boolean(watchlist?.items.some(item => item.instrumentId === securityId));
  const pricedBars = rows.filter(row => row.close !== null);
  const lastBar = pricedBars.at(-1);
  const previousBar = pricedBars.at(-2);
  const quoteChange = demoSecurity ? numericQuoteValue(demoSecurity.change) : lastBar && previousBar ? lastBar.close! - previousBar.close! : null;
  const quotePercent = demoSecurity ? numericQuoteValue(demoSecurity.percent) : lastBar && previousBar && previousBar.close ? (lastBar.close! / previousBar.close! - 1) * 100 : null;
  async function runWatchlistAction(action: () => Promise<WatchlistSnapshot>) { if (watchlistBusy) return; pendingWatchlistAction.current = action; WatchlistBusy(true); WatchlistErrorMessage(''); try { const snapshot = await action(); pendingWatchlistAction.current = null; setWatchlist(snapshot); onWatchlistSnapshot(snapshot); } catch (error) { WatchlistErrorMessage(error instanceof Error ? error.message : '自选保存失败'); } finally { WatchlistBusy(false); } }
  async function toggleFavorite() { if (!watchlist) return; await runWatchlistAction(() => favorite ? watchlistService.remove(securityId, watchlist.group) : watchlistService.add(securityId, watchlist.group)); }
  async function retryWatchlist() { if (pendingWatchlistAction.current) await runWatchlistAction(pendingWatchlistAction.current); else WatchlistRetry(value => value + 1); }
  async function addToResearch() { if (!demoSecurity) return; setPool(await mockPrototypeAdapter.addToResearchPool([securityId])); }
  const poolSecurities = pool.map(id => securities.find(item => item.id === id)).filter((item): item is DemoSecurity => Boolean(item));
  return <section className="prototype-market" data-watchlist-ready={watchlistReady}>
    <div className="market-toolbar-row">
      <PageHeader
        title="行情分析"
        description={marketMode === 'api' ? 'API · 版本化合成验证行情 · 不代表生产行情' : 'SYNTHETIC / DEMO · 非真实行情'}
        actions={<><button onClick={onBack}>返回工作台</button><button disabled={!watchlistReady || watchlistBusy || Boolean(watchlistError)} onClick={() => void toggleFavorite()}>{!watchlistReady ? '读取自选…' : watchlistBusy ? '保存中…' : favorite ? '★ 已加入自选' : '☆ 加入自选'}</button></>}
      />
      <QuoteHeader
        symbol={security.code}
        name={security.name}
        market={demoSecurity?.market}
        exchange={apiSecurity?.exchange}
        price={demoSecurity ? numericQuoteValue(demoSecurity.price) : lastBar?.close ?? null}
        change={quoteChange}
        changePercent={quotePercent}
        source={marketData?.source || (marketMode === 'api' ? 'PFRT API · 合成验证' : 'SYNTHETIC / DEMO')}
        updatedAt={marketData?.receivedAt || marketAsOf || undefined}
      />
      <div className="market-controls">
        <label>起始日期<input aria-label="行情起始日期" type="date" value={rangeStart} max={rangeEnd} onChange={event => setRangeStart(event.target.value)}/></label>
        <label>结束日期<input aria-label="行情结束日期" type="date" value={rangeEnd} min={rangeStart} onChange={event => setRangeEnd(event.target.value)}/></label>
        <ChartToolbar
          className="market-chart-toolbar"
          ariaLabel="行情图表工具栏"
          periods={[
            {value:'分时',label:'分时',disabled:true,title:'后端未提供分钟线'},
            {value:'日K',label:'日K'},
            {value:'周K',label:'周K',title:marketMode === 'api' ? '从所选版本 1d 日线聚合；不是独立周期数据源' : undefined},
            {value:'月K',label:'月K',title:marketMode === 'api' ? '从所选版本 1d 日线聚合；不是独立周期数据源' : undefined},
          ]}
          period={period}
          onPeriodChange={setPeriod}
          indicators={[{value:'MACD',label:'MACD'},{value:'RSI',label:'RSI'},{value:'MA',label:'MA'},{value:'EMA',label:'EMA'},{value:'无',label:'无'}]}
          indicator={indicator}
          indicatorLabel={marketMode === 'api' ? 'API 图表指标' : 'Demo 图表指标'}
          onIndicatorChange={setIndicator}
          actions={<><label>MA 周期<input aria-label="MA 周期" type="number" min="2" max="60" value={maPeriod} onChange={event => setMaPeriod(Math.max(2, Math.min(60, Number(event.target.value) || 5)))}/></label>{marketMode === 'api' && <label>复权<select aria-label="行情复权口径" value={priceView} onChange={event => PriceView(event.target.value as 'raw' | 'adjusted')}><option value="raw">原始</option><option value="adjusted">研究复权</option></select></label>}<span>{busy ? '行情加载中…' : marketError ? '行情请求失败' : `${rows.length} 根${marketMode === 'api' ? ' API ' : ' DEMO '}${period} K 线`}</span>{marketData?.warnings.map((warning, index) => <small key={index} role="status" className="market-quality-warning">{warning}</small>)}</>}
        />
      </div>
    </div>
    <div className="prototype-market-layout">
      <aside className="prototype-market-list"><header><b>自选证券（{watchlist?.items.length || 0}）</b><small>{watchlist?.source || (marketMode === 'api' ? 'API' : 'SYNTHETIC / DEMO')}</small></header>{!watchlistReady ? <DataStatus state="loading" title="正在读取自选" source={marketMode === 'api' ? 'Preferences API' : 'DEMO Adapter'} version={watchlist?.masterVersion}/> : watchlistError ? <DataStatus state="error" title="自选读取或保存失败" description={watchlistError} source={marketMode === 'api' ? 'Preferences API' : 'DEMO Adapter'} actionLabel="重试" onAction={() => void retryWatchlist()}/> : (watchlist?.items || []).map(item => { const demo = securities.find(security => security.id === item.instrumentId); return <button key={item.instrumentId} className={item.instrumentId === securityId ? 'selected' : ''} onClick={() => marketMode === 'api' ? onSelectMasterSecurity(item, item.masterVersion, marketAsOf || new Date().toISOString(), watchlist?.receivedAt || new Date().toISOString()) : demo && onSelectSecurity(demo)}><b>{item.code}</b><span>{item.name}</span><strong>{demo?.percent || item.status}</strong></button>; })}</aside>
      <div className="prototype-market-chart">{marketError ? <DataStatus state="error" title="行情 API 加载失败" description={marketError} source={marketMode === 'api' ? 'PFRT /api/v1/bars' : 'DEMO Adapter'} version={marketVersion || 'DEMO-2026.12'} actionLabel="重试" onAction={() => Retry(value => value + 1)}/> : busy ? <DataStatus state="loading" title="正在加载历史行情" source={marketMode === 'api' ? 'PFRT /api/v1/bars' : 'DEMO Adapter'} version={marketVersion || 'DEMO-2026.12'}/> : rows.length === 0 ? <DataStatus state="empty" title="所选范围没有行情记录" description="没有生成占位 K 线。" source={marketData?.source || '未知'} version={marketData?.version || marketVersion}/> : <><div className="market-subchart price-subchart"><header><b>{security.code} · {period} K 线　<span className="market-ma-legend">MA{maPeriod}　MA10　MA20　MA60</span></b><span>{lastBar?.close ?? '—'}　{lastBar?.time || ''}</span></header><div className="subchart-host" ref={priceHost} aria-label={`${marketMode === 'api' ? 'API' : 'DEMO'} K线主图与 MA${maPeriod} MA10 MA20 MA60 均线`}/></div><div className="market-subchart volume-subchart"><header><b>成交量 · 股</b><span>{marketData?.source} · {marketData?.version}</span></header><div className="subchart-host" ref={volumeHost} aria-label="成交量图"/></div><div className="market-subchart indicator-subchart"><header><b>{indicator} 技术指标</b><span>{indicator === 'MACD' ? '12 / 26 / 9' : indicator === 'RSI' ? '周期 14 · 阈值 30 / 70' : `周期 ${indicator === 'MA' ? maPeriod : 5}`}</span></header><div className="subchart-host" ref={indicatorHost} aria-label={`${marketMode === 'api' ? 'API' : 'DEMO'} ${indicator} 独立指标图`}/></div><div className="market-subchart rsi-subchart"><header><b>RSI(14)</b><span>30 / 70</span></header><div className="subchart-host" ref={rsiHost} aria-label="RSI 同步子图"/></div></>}</div>
      <aside className="prototype-market-detail"><h3>{security.code}　{security.name}</h3>{apiSecurity ? <><small>API 主数据 · synthetic validation dataset</small><dl><dt>统一标识</dt><dd>{apiSecurity.instrumentId}</dd><dt>交易所</dt><dd>{apiSecurity.exchange}</dd><dt>上市状态</dt><dd>{apiSecurity.status}</dd><dt>发行人</dt><dd>{apiSecurity.issuerId}</dd><dt>复权口径</dt><dd>{priceView}</dd><dt>数据版本</dt><dd>{marketData?.version || marketVersion}</dd><dt>数据时点</dt><dd>{marketData?.asOf || marketAsOf}</dd><dt>质量状态</dt><dd>{marketData?.quality || '加载中'}</dd><dt>响应时间</dt><dd>{marketData?.receivedAt || '加载中'}</dd></dl><h4>基本面事实 · API</h4>{fundamentalError ? <DataStatus state="error" title="基本面读取失败" description={fundamentalError} source="PFRT /api/v1/query · facts" version={marketVersion} actionLabel="重试" onAction={() => FundamentalRetry(value => value + 1)}/> : !fundamentalResult ? <DataStatus state="loading" title="正在读取 PIT 财务事实" source="PFRT /api/v1/query · facts" version={marketVersion}/> : fundamentalResult.rows.length === 0 ? <DataStatus state="empty" title="该版本和 PIT 时点没有财务事实" description={`as-of ${fundamentalResult.asOf}`} source="API · 合成验证数据" version={fundamentalResult.version}/> : <><small>报告期、披露时间、可用时间分开显示；PIT 截止 {fundamentalResult.asOf}</small><div className="market-fundamental-facts">{fundamentalResult.rows.map((row, index) => <div key={`${row.field}-${row.periodEnd}-${row.revision}-${index}`}><b>{row.field}</b><span>{row.value ?? '缺失'} {row.currency}/{row.unit}</span><small>{row.periodEnd} · 披露 {row.publishedAt} · 可用 {row.availableAt}</small></div>)}</div><DataStatus state="available" title="SYNTHETIC · project-test-only" source={fundamentalResult.source} version={fundamentalResult.version} quality={fundamentalResult.quality}/></>}</> : <><small>SYNTHETIC / DEMO · 非真实行情</small><dl><dt>最新价</dt><dd>{demoSecurity?.price}</dd><dt>涨跌幅</dt><dd>{demoSecurity?.percent}</dd><dt>行业</dt><dd>{demoSecurity?.sector}</dd><dt>数据口径</dt><dd>{period} · DEMO</dd><dt>数据版本</dt><dd>DEMO-2026.12</dd></dl><h4>估值摘要 · DEMO</h4>{fundamentals ? <dl className="market-fundamentals"><dt>总市值</dt><dd>{fundamentals.marketCap}</dd><dt>PE</dt><dd>{fundamentals.pe}</dd><dt>PB</dt><dd>{fundamentals.pb}</dd><dt>营业收入</dt><dd>{fundamentals.revenue}</dd><dt>毛利率</dt><dd>{fundamentals.grossMargin}</dd><dt>净利润</dt><dd>{fundamentals.netProfit}</dd><dt>经营现金流</dt><dd>{fundamentals.cashFlow}</dd></dl> : <DataStatus state="loading" title="加载演示财务摘要" source="DEMO Adapter" version="DEMO-2026.12"/>}<DataStatus state="available" title="SYNTHETIC / DEMO" description="合成财务示例，不代表公司披露" source={fundamentals?.source || 'DEMO Adapter'} version={fundamentals?.version || 'DEMO-2026.12'} quality="演示数据"/></>}</aside>
    </div>
    <section className="market-bottom"><header>{['分时', '资金', '财务', '公告', '指标', '研究记录'].map(tab => <button key={tab} className={activeBottom === tab ? 'active' : ''} onClick={() => setActiveBottom(tab)}>{tab}</button>)}<small>{marketMode === 'api' ? 'API · 当前模块范围以日线历史为主' : 'SYNTHETIC / DEMO'}</small></header>{marketMode === 'api' ? <div><DataStatus state="available" title="证券上下文可用于版本化研究" description={`${apiSecurity?.instrumentId} · ${marketData?.version || marketVersion} · PIT ${marketData?.asOf || marketAsOf}`} source={marketData?.source || 'API'} version={marketData?.version || marketVersion} quality={marketData?.quality || '加载中'}/><button onClick={onOpenResearch} disabled={!onOpenResearch}>在研究中心使用此证券</button></div> : activeBottom === '研究记录' ? <div className="market-research-table"><table><thead><tr><th>证券代码</th><th>证券名称</th><th>记录类型</th><th>来源</th><th>状态</th></tr></thead><tbody>{poolSecurities.map(item => <tr key={item.id}><td>{item.code}</td><td>{item.name}</td><td>研究池标的</td><td>本地 DEMO 工作区</td><td>已保存</td></tr>)}</tbody></table>{!poolSecurities.length && <p>暂无研究记录 · 可将当前证券加入研究池</p>}</div> : <DataStatus state="unavailable" title={`${activeBottom}数据未接入`} description="当前 DEMO Service 不提供该类真实业务字段" source="DEMO Adapter" version="DEMO-2026.12"/>}{marketMode === 'demo' && <button className="market-add-pool" onClick={() => void addToResearch()}>加入研究池 · DEMO</button>}</section>
  </section>;
}
