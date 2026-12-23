import React, { useEffect, useRef, useState } from 'react';
import { createChart, CandlestickSeries, HistogramSeries, LineSeries, type IChartApi } from 'lightweight-charts';
import { mockPrototypeAdapter, type DemoCandle, type DemoFundamentals, type DemoSecurity } from '../services/prototype';
import { createDemoMarketService, type MarketBar, type MarketDataResult, type MarketService } from '../services/market';
import type { SecurityMasterRecord } from '../services/securityMaster';
import { DataStatus } from './DataStatus';

const demoMarketService = createDemoMarketService();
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

export function PrototypeMarketView({ security, theme, onBack, onSelectSecurity, marketMode = 'demo', marketService = demoMarketService, marketVersion = '', marketAsOf = '' }: { security: MarketSecurity; theme: string; onBack: () => void; onSelectSecurity: (security: DemoSecurity) => void; marketMode?: 'demo' | 'api'; marketService?: MarketService; marketVersion?: string; marketAsOf?: string }) {
  const apiSecurity = 'instrumentId' in security ? security : null;
  const demoSecurity = 'id' in security ? security : null;
  const securityId = apiSecurity?.instrumentId || demoSecurity!.id;
  const priceHost = useRef<HTMLDivElement>(null); const volumeHost = useRef<HTMLDivElement>(null); const indicatorHost = useRef<HTMLDivElement>(null); const rsiHost = useRef<HTMLDivElement>(null); const charts = useRef<IChartApi[]>([]);
  const [maPeriod, setMaPeriod] = useState(5); const [period, setPeriod] = useState('日K'); const [indicator, setIndicator] = useState('MACD'); const [priceView, PriceView] = useState<'raw' | 'adjusted'>('raw'); const [rows, setRows] = useState<MarketBar[]>([]); const [marketData, MarketData] = useState<MarketDataResult | null>(null); const [marketError, MarketError] = useState(''); const [retry, Retry] = useState(0); const [watchlist, setWatchlist] = useState<string[]>([]); const [securities, setSecurities] = useState<DemoSecurity[]>([]); const [pool, setPool] = useState<string[]>([]); const [fundamentals, setFundamentals] = useState<DemoFundamentals | null>(null); const [busy, setBusy] = useState(true); const [watchlistReady, setWatchlistReady] = useState(false); const [activeBottom, setActiveBottom] = useState('研究记录');
  useEffect(() => { let active = true; void Promise.all([mockPrototypeAdapter.getWatchlist(), mockPrototypeAdapter.getSecurities(), mockPrototypeAdapter.getResearchPool()]).then(([favorites, directory, currentPool]) => { if (active) { setWatchlist(favorites); setSecurities(directory); setPool(currentPool); setWatchlistReady(true); } }); return () => { active = false; }; }, []);
  useEffect(() => {
    const controller = new AbortController(); const now = new Date(); const end = marketAsOf ? marketAsOf.slice(0, 10) : now.toISOString().slice(0, 10); const startDate = new Date(Date.UTC(now.getUTCFullYear() - 2, now.getUTCMonth(), now.getUTCDate())).toISOString().slice(0, 10);
    setBusy(true); MarketError(''); MarketData(null); setRows([]);
    void marketService.getBars({ instrumentId: securityId, start: startDate, end, asOf: marketAsOf || now.toISOString(), version: marketMode === 'api' ? marketVersion : 'DEMO-2026.12', priceView, anchor: end, period: period === '周K' ? '1w' : period === '月K' ? '1M' : '1d' }, controller.signal).then(result => { if (!controller.signal.aborted) { MarketData(result); setRows(result.bars); setBusy(false); } }).catch(error => { if (!controller.signal.aborted) { MarketError(error instanceof Error ? error.message : '行情加载失败'); setBusy(false); } });
    return () => controller.abort();
  }, [securityId, period, priceView, marketService, marketMode, marketVersion, marketAsOf, retry]);
  useEffect(() => { if (!demoSecurity) { setFundamentals(null); return; } let active = true; setFundamentals(null); void mockPrototypeAdapter.getFundamentals(demoSecurity.id).then(value => { if (active) setFundamentals(value); }); return () => { active = false; }; }, [demoSecurity?.id]);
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
  const favorite = watchlist.includes(securityId); const lastBar = [...rows].reverse().find(row => row.close !== null);
  async function toggleFavorite() { if (!demoSecurity) return; setWatchlist(await mockPrototypeAdapter.setWatchlist(favorite ? watchlist.filter(id => id !== securityId) : [...watchlist, securityId])); }
  async function addToResearch() { if (!demoSecurity) return; setPool(await mockPrototypeAdapter.addToResearchPool([securityId])); }
  const poolSecurities = pool.map(id => securities.find(item => item.id === id)).filter((item): item is DemoSecurity => Boolean(item));
  return <section className="prototype-market" data-watchlist-ready={watchlistReady}>
    <div className="market-toolbar-row"><header className="prototype-market-head"><button onClick={onBack}>← 工作台</button><div><h2>{security.code}　{security.name}</h2><small>{marketMode === 'api' ? 'PFRT API · SYNTHETIC / DEMO · 非生产行情' : `${security.market} · SYNTHETIC / DEMO · 非真实行情`}</small></div>{demoSecurity ? <strong className={demoSecurity.percent.startsWith('-') ? 'down' : 'up'}>{demoSecurity.price}　{demoSecurity.change}　{demoSecurity.percent}</strong> : <strong>{lastBar?.close ?? '—'} · {lastBar?.time || '尚无历史数据'}</strong>}<button disabled={marketMode === 'api' || !watchlistReady} onClick={() => void toggleFavorite()}>{marketMode === 'api' ? 'API 自选尚未接入' : watchlistReady ? favorite ? '★ 已加入自选' : '☆ 加入自选' : '读取自选…'}</button></header>
    <div className="market-controls"><div>{['分时', '日K', '周K', '月K'].map(value => <button className={period === value ? 'active' : ''} key={value} disabled={value === '分时' || (marketMode === 'api' && value !== '日K')} title={value === '分时' ? '后端未提供分钟线' : marketMode === 'api' && value !== '日K' ? '后端当前只提供 1d 日线，周/月聚合未实现' : undefined} onClick={() => setPeriod(value)}>{value}</button>)}</div><label>MA 周期<input aria-label="MA 周期" type="number" min="2" max="60" value={maPeriod} onChange={event => setMaPeriod(Math.max(2, Math.min(60, Number(event.target.value) || 5)))}/></label><label>技术指标 <select aria-label="Demo 图表指标" value={indicator} onChange={event => setIndicator(event.target.value)}><option>MACD</option><option>RSI</option><option>MA</option><option>EMA</option><option>无</option></select></label>{marketMode === 'api' && <label>复权<select aria-label="行情复权口径" value={priceView} onChange={event => PriceView(event.target.value as 'raw' | 'adjusted')}><option value="raw">原始</option><option value="adjusted">研究复权</option></select></label>}<span>{busy ? '行情加载中…' : marketError ? '行情请求失败' : `${rows.length} 根${marketMode === 'api' ? ' API ' : ' DEMO '}${period} K 线`}</span>{marketData?.warnings.map((warning, index) => <small key={index} role="status" className="market-quality-warning">{warning}</small>)}</div></div>
    <div className="prototype-market-layout">
      <aside className="prototype-market-list">{marketMode === 'api' ? <DataStatus state="unavailable" title="API 自选列表尚未接入" description="为避免与合成自选混淆，此 API 页面不展示 DEMO 自选。" source="API adapter" version={marketVersion}/> : <><header><b>自选证券（{watchlist.length}）</b><small>SYNTHETIC / DEMO</small></header>{securities.filter(item => watchlist.includes(item.id)).map(item => <button key={item.id} className={item.id === securityId ? 'selected' : ''} onClick={() => onSelectSecurity(item)}><b>{item.code}</b><span>{item.name}</span><strong className={item.percent.startsWith('-') ? 'down' : 'up'}>{item.percent}</strong></button>)}</>}</aside>
      <div className="prototype-market-chart">{marketError ? <DataStatus state="error" title="行情 API 加载失败" description={marketError} source={marketMode === 'api' ? 'PFRT /api/v1/bars' : 'DEMO Adapter'} version={marketVersion || 'DEMO-2026.12'} actionLabel="重试" onAction={() => Retry(value => value + 1)}/> : busy ? <DataStatus state="loading" title="正在加载历史行情" source={marketMode === 'api' ? 'PFRT /api/v1/bars' : 'DEMO Adapter'} version={marketVersion || 'DEMO-2026.12'}/> : rows.length === 0 ? <DataStatus state="empty" title="所选范围没有行情记录" description="没有生成占位 K 线。" source={marketData?.source || '未知'} version={marketData?.version || marketVersion}/> : <><div className="market-subchart price-subchart"><header><b>{security.code} · {period} K 线　<span className="market-ma-legend">MA{maPeriod}　MA10　MA20　MA60</span></b><span>{lastBar?.close ?? '—'}　{lastBar?.time || ''}</span></header><div className="subchart-host" ref={priceHost} aria-label={`${marketMode === 'api' ? 'API' : 'DEMO'} K线主图与 MA${maPeriod} MA10 MA20 MA60 均线`}/></div><div className="market-subchart volume-subchart"><header><b>成交量 · 股</b><span>{marketData?.source} · {marketData?.version}</span></header><div className="subchart-host" ref={volumeHost} aria-label="成交量图"/></div><div className="market-subchart indicator-subchart"><header><b>{indicator} 技术指标</b><span>{indicator === 'MACD' ? '12 / 26 / 9' : indicator === 'RSI' ? '周期 14 · 阈值 30 / 70' : `周期 ${indicator === 'MA' ? maPeriod : 5}`}</span></header><div className="subchart-host" ref={indicatorHost} aria-label={`${marketMode === 'api' ? 'API' : 'DEMO'} ${indicator} 独立指标图`}/></div><div className="market-subchart rsi-subchart"><header><b>RSI(14)</b><span>30 / 70</span></header><div className="subchart-host" ref={rsiHost} aria-label="RSI 同步子图"/></div></>}</div>
      <aside className="prototype-market-detail"><h3>{security.code}　{security.name}</h3>{apiSecurity ? <><small>API 主数据 · synthetic validation dataset</small><dl><dt>统一标识</dt><dd>{apiSecurity.instrumentId}</dd><dt>交易所</dt><dd>{apiSecurity.exchange}</dd><dt>上市状态</dt><dd>{apiSecurity.status}</dd><dt>发行人</dt><dd>{apiSecurity.issuerId}</dd><dt>复权口径</dt><dd>{priceView}</dd><dt>数据版本</dt><dd>{marketData?.version || marketVersion}</dd><dt>数据时点</dt><dd>{marketData?.asOf || marketAsOf}</dd><dt>质量状态</dt><dd>{marketData?.quality || '加载中'}</dd><dt>响应时间</dt><dd>{marketData?.receivedAt || '加载中'}</dd></dl></> : <><small>SYNTHETIC / DEMO · 非真实行情</small><dl><dt>最新价</dt><dd>{demoSecurity?.price}</dd><dt>涨跌幅</dt><dd>{demoSecurity?.percent}</dd><dt>行业</dt><dd>{demoSecurity?.sector}</dd><dt>数据口径</dt><dd>{period} · DEMO</dd><dt>数据版本</dt><dd>DEMO-2026.12</dd></dl></>}{apiSecurity ? <DataStatus state="unavailable" title="基本面数据尚未接入 API" description="当前只接入历史日线；未使用 DEMO 基本面填充。" source="PFRT API" version={marketVersion}/> : <><h4>估值指标 · DEMO</h4>{fundamentals ? <dl className="market-fundamentals"><dt>总市值</dt><dd>{fundamentals.marketCap}</dd><dt>PE</dt><dd>{fundamentals.pe}</dd><dt>PB</dt><dd>{fundamentals.pb}</dd><dt>营业收入</dt><dd>{fundamentals.revenue}</dd><dt>毛利率</dt><dd>{fundamentals.grossMargin}</dd><dt>净利润</dt><dd>{fundamentals.netProfit}</dd><dt>经营现金流</dt><dd>{fundamentals.cashFlow}</dd></dl> : <DataStatus state="loading" title="加载演示财务摘要" source="DEMO Adapter" version="DEMO-2026.12"/>}<DataStatus state="available" title="SYNTHETIC / DEMO" description="合成财务示例，不代表公司披露" source={fundamentals?.source || 'DEMO Adapter'} version={fundamentals?.version || 'DEMO-2026.12'} quality="演示数据"/></>}</aside>
    </div>
    <section className="market-bottom"><header>{['分时', '资金', '财务', '公告', '指标', '研究记录'].map(tab => <button key={tab} className={activeBottom === tab ? 'active' : ''} onClick={() => setActiveBottom(tab)}>{tab}</button>)}<small>{marketMode === 'api' ? 'API · 当前模块范围以日线历史为主' : 'SYNTHETIC / DEMO'}</small></header>{marketMode === 'api' ? <DataStatus state="unavailable" title="API 研究记录和自选操作尚未接入" description="当前阶段只接入版本化历史日线，未展示或写入 DEMO 研究池。" source="API adapter" version={marketData?.version || marketVersion}/> : activeBottom === '研究记录' ? <div className="market-research-table"><table><thead><tr><th>证券代码</th><th>证券名称</th><th>记录类型</th><th>来源</th><th>状态</th></tr></thead><tbody>{poolSecurities.map(item => <tr key={item.id}><td>{item.code}</td><td>{item.name}</td><td>研究池标的</td><td>本地 DEMO 工作区</td><td>已保存</td></tr>)}</tbody></table>{!poolSecurities.length && <p>暂无研究记录 · 可将当前证券加入研究池</p>}</div> : <DataStatus state="unavailable" title={`${activeBottom}数据未接入`} description="当前 DEMO Service 不提供该类真实业务字段" source="DEMO Adapter" version="DEMO-2026.12"/>}{marketMode === 'demo' && <button className="market-add-pool" onClick={() => void addToResearch()}>加入研究池 · DEMO</button>}</section>
  </section>;
}
