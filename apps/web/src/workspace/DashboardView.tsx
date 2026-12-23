import React, { useEffect, useMemo, useState } from 'react';
import { mockPrototypeAdapter, type DemoMarketScope, type DemoSecurity } from '../services/prototype';
import { DataStatus } from './DataStatus';
import type { SecurityMasterRecord, SecurityMasterService } from '../services/securityMaster';

type Props = {
  theme: string; status: string; version: string; source: string;
  instrumentCount: number; favoritesCount: number; message: string;
  searchText: string; onSearch: (value: string) => void; onSearchSubmit: () => void;
  onNotify: () => void; notificationCount: number | null;
  onNavigate: (section: string) => void; onSelectSecurity: (security: DemoSecurity) => void;
  securityMode: 'demo' | 'api'; securityService: SecurityMasterService; onSelectMasterSecurity: (security: SecurityMasterRecord, version: string, asOf: string, receivedAt: string) => void;
};

const money = (value: number) => value.toLocaleString('zh-CN');
export function DashboardView({ theme, searchText, onSearch, onNavigate, onSelectSecurity, securityMode, securityService, onSelectMasterSecurity }: Props) {
  const [overview, setOverview] = useState<Awaited<ReturnType<typeof mockPrototypeAdapter.getMarketOverview>> | null>(null);
  const [activity, setActivity] = useState<Awaited<ReturnType<typeof mockPrototypeAdapter.getDashboardActivity>> | null>(null);
  const [securities, setSecurities] = useState<DemoSecurity[]>([]);
  const [watchlist, setWatchlist] = useState<string[]>([]);
  const [distributionScope, setDistributionScope] = useState<DemoMarketScope>('全部');
  const [distribution, setDistribution] = useState<{ buckets: Array<{ label: string; count: number; tone: 'up' | 'down' | 'flat' }>; sampleCount: number } | null>(null);
  const [tab, setTab] = useState('市场总览');
  const [notificationsOpen, setNotificationsOpen] = useState(false);
  const [completed, setCompleted] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState(false); const [loadGeneration, setLoadGeneration] = useState(0);
  const [masterMatches, setMasterMatches] = useState<SecurityMasterRecord[]>([]); const [masterVersion, setMasterVersion] = useState(''); const [masterReceivedAt, setMasterReceivedAt] = useState(''); const [masterLoading, setMasterLoading] = useState(false); const [masterError, setMasterError] = useState(''); const [searchRetry, setSearchRetry] = useState(0);
  const [authRequired, setAuthRequired] = useState(false); const [enrollmentCode, setEnrollmentCode] = useState(''); const [authBusy, setAuthBusy] = useState(false);
  useEffect(() => { let active = true; setLoading(true); setLoadError(false); void Promise.all([mockPrototypeAdapter.getMarketOverview(), mockPrototypeAdapter.getDashboardActivity(), mockPrototypeAdapter.getSecurities(), mockPrototypeAdapter.getWatchlist()]).then(([market, nextActivity, directory, favorites]) => { if (active) { setOverview(market); setActivity(nextActivity); setSecurities(directory); setWatchlist(favorites); setLoading(false); } }).catch(() => { if (active) { setLoading(false); setLoadError(true); } }); return () => { active = false; }; }, [loadGeneration]);
  useEffect(() => { const open = () => setNotificationsOpen(true); window.addEventListener('qs-open-demo-notifications', open); return () => window.removeEventListener('qs-open-demo-notifications', open); }, []);
  useEffect(() => { let active = true; setDistribution(null); void mockPrototypeAdapter.getMarketDistribution(distributionScope).then(value => { if (active) setDistribution(value); }); return () => { active = false; }; }, [distributionScope]);
  useEffect(() => {
    if (!searchText.trim()) { setMasterMatches([]); setMasterError(''); setMasterLoading(false); return; }
    const controller = new AbortController(); setMasterLoading(true); setMasterError(''); setAuthRequired(false);
    const timer = setTimeout(() => { void securityService.search({ query: searchText.trim(), on: new Date().toISOString().slice(0, 10), limit: 50 }, controller.signal).then(result => { setMasterMatches(result.records); setMasterVersion(result.version); setMasterReceivedAt(result.receivedAt); }).catch(error => { if (!controller.signal.aborted) { setMasterMatches([]); setMasterError(error instanceof Error ? error.message : '搜索失败'); setAuthRequired(Boolean(error && typeof error === 'object' && 'status' in error && error.status === 401)); } }).finally(() => { if (!controller.signal.aborted) setMasterLoading(false); }); }, 180);
    return () => { clearTimeout(timer); controller.abort(); };
  }, [securityMode, securityService, searchText, searchRetry]);
  const matches = useMemo(() => securityMode === 'demo' ? masterMatches.map(record => securities.find(item => item.id === record.instrumentId)).filter((item): item is DemoSecurity => Boolean(item)) : [], [masterMatches, securities, securityMode]);
  const favoriteSecurities = watchlist.map(id => securities.find(item => item.id === id)).filter((item): item is DemoSecurity => Boolean(item));
  const breadth = distribution?.buckets.reduce((value, bucket) => {
    value[bucket.tone] += bucket.count;
    return value;
  }, { up: 0, down: 0, flat: 0 }) || { up: 0, down: 0, flat: 0 };
  const breadthTotal = distribution?.sampleCount || 0;
  async function toggleFavorite(id: string) { const next = watchlist.includes(id) ? watchlist.filter(item => item !== id) : [...watchlist, id]; setWatchlist(await mockPrototypeAdapter.setWatchlist(next)); }
  const submitSearch = (event: React.FormEvent) => { event.preventDefault(); if (securityMode === 'api' && masterMatches[0]) onSelectMasterSecurity(masterMatches[0], masterVersion, new Date().toISOString().slice(0, 10), masterReceivedAt); else if (matches[0]) onSelectSecurity(matches[0]); };
  async function authenticateApi() { if (!securityService.authenticate || !enrollmentCode) return; setAuthBusy(true); try { await securityService.authenticate(enrollmentCode); setEnrollmentCode(''); setAuthRequired(false); setSearchRetry(value => value + 1); } catch (error) { setMasterError(error instanceof Error ? error.message : '授权失败'); } finally { setAuthBusy(false); } }
  const trendPoints = overview?.series.map((y, index) => `${index * 100 / ((overview?.series.length || 2) - 1)},${100 - y}`).join(' ') || '';
  return <div className="dashboard" data-theme={theme}>
    <div className="dashboard-tabs">{['市场总览', '我的关注', '研究动态', '任务中心'].map(label => <button key={label} className={tab === label ? 'selected' : ''} onClick={() => setTab(label)}>{label}</button>)}
      <form className="dashboard-search" onSubmit={submitSearch}><input aria-label="Dashboard 证券搜索" placeholder="搜索证券代码 / 名称" value={searchText} onChange={event => onSearch(event.target.value)} /><button type="submit">搜索</button>
        {searchText.trim() && <div className="demo-search-results" role="listbox" aria-label="证券搜索结果">{masterLoading ? <p role="status">正在搜索 {securityMode === 'api' ? 'API 证券主数据' : 'DEMO 证券目录'}…</p> : masterError ? <div role="status">{securityMode === 'api' ? 'API' : 'DEMO'} 搜索失败：{masterError}{securityMode === 'api' && authRequired && securityService.authenticate && <div className="api-enrollment"><input type="password" minLength={32} maxLength={128} aria-label="API enrollment code" value={enrollmentCode} onChange={event => setEnrollmentCode(event.target.value)} placeholder="本次会话配对码"/><button type="button" disabled={enrollmentCode.length < 32 || authBusy} onClick={() => void authenticateApi()}>{authBusy ? '授权中…' : '授权并重试'}</button></div>}<button type="button" onClick={() => setSearchRetry(value => value + 1)}>重试</button></div> : securityMode === 'api' ? masterMatches.length ? masterMatches.map(item => <button key={item.instrumentId} type="button" role="option" onClick={() => onSelectMasterSecurity(item, masterVersion, new Date().toISOString().slice(0, 10), masterReceivedAt)}><b>{item.code}</b><span>{item.name}</span><small>{item.exchange} · API · 合成测试数据</small></button>) : <p role="status">没有匹配证券 · API 主数据</p> : matches.length ? matches.map(item => <button key={item.id} type="button" role="option" onClick={() => onSelectSecurity(item)}><b>{item.code}</b><span>{item.name}</span><small>{item.market} · DEMO</small></button>) : <p role="status">没有匹配证券 · DEMO 目录</p>}</div>}
      </form>
    </div>
    <div className="dashboard-body dashboard-reference-grid">
      <div className="index-strip">{overview?.indexes.map(index => <button className="index-card" key={index.code} onClick={() => onNavigate('行情')}><b>{index.name}</b><strong className={index.direction}>{index.value}</strong><small>{index.code} <em className={index.direction}>{index.change}　{index.percent}</em></small><svg className={`mini-spark ${index.direction}`} viewBox="0 0 100 40" preserveAspectRatio="none"><polyline points={index.sparkline.map((value, point) => `${point * 100 / (index.sparkline.length - 1)},${38 - value * .36}`).join(' ')}/></svg></button>)}</div>
      <div className="dash-row dash-top">
        <section className="dash-panel distribution"><header><b>市场涨跌分布</b><div className="distribution-scopes">{(['全部', '沪市', '深市', '创业板', '科创板'] as DemoMarketScope[]).map(scope => <button className={distributionScope === scope ? 'selected' : ''} key={scope} onClick={() => setDistributionScope(scope)}>{scope}</button>)}</div><span>样本 {distribution?.sampleCount ?? '…'} · DEMO</span></header><div className="dist-main"><div className="breadth-summary"><b className="up">上涨　{money(breadth.up)}　{breadthTotal ? (breadth.up / breadthTotal * 100).toFixed(1) : '0.0'}%</b><b className="down">下跌　{money(breadth.down)}　{breadthTotal ? (breadth.down / breadthTotal * 100).toFixed(1) : '0.0'}%</b><b>平盘　{money(breadth.flat)}　{breadthTotal ? (breadth.flat / breadthTotal * 100).toFixed(1) : '0.0'}%</b></div><div className="breadth-histogram" role="img" aria-label={`DEMO 涨跌分布，按 ${distribution?.sampleCount || 0} 个证券样本计算`}>{distribution?.buckets.map(bucket => { const max = Math.max(1, ...distribution.buckets.map(item => item.count)); return <div className={`breadth-bin ${bucket.tone}`} key={bucket.label}><b>{bucket.count}</b><i style={{ height: `${Math.max(5, bucket.count / max * 76)}%` }}/><small>{bucket.label}</small></div>})}</div><small>柱形与涨跌摘要均由 DEMO 证券目录按当前市场范围计算</small></div></section>
        <section className="dash-panel trend"><header><b>上证指数 分时走势</b><span className="up">DEMO</span></header><div className="trend-chart demo-trend"><span className="ylabels"><i>3,428</i><i>3,418</i><i>3,408</i><i>3,398</i><i>3,388</i></span><svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-label="合成指数走势"><polyline points={trendPoints}/></svg><span className="xlabels"><i>09:30</i><i>10:30</i><i>11:30</i><i>14:00</i><i>15:00</i></span></div><small className="demo-note">SYNTHETIC / DEMO · 非真实行情</small></section>
        <section className="dash-panel task-panel"><header><b>研究任务（{activity?.tasks.length || 0}）</b><button onClick={() => onNavigate('研究中心')}>＋ 新建</button></header>{activity?.tasks.map(task => <button className={`task ${completed.includes(task.id) ? 'task-done' : ''}`} key={task.id} onClick={() => setCompleted(current => current.includes(task.id) ? current.filter(id => id !== task.id) : [...current, task.id])}><span className="checkbox">{completed.includes(task.id) ? '✓' : ''}</span><span><b>{task.title}</b><small>{task.detail}</small></span><em>{completed.includes(task.id) ? '已完成' : task.status}</em></button>)}</section>
      </div>
      <div className="dash-row dash-middle">
        <section className="dash-panel watch-panel"><header><b>自选行情（{favoriteSecurities.length}）</b><span>SYNTHETIC / DEMO</span></header><div className="watch-table-scroll"><div className="watch-head"><span>代码</span><span>名称</span><span>最新价</span><span>涨跌幅</span><span>涨跌额</span><span>行业</span><span>操作</span></div>{favoriteSecurities.map(item => <div className="watch-line" key={item.id}><span>{item.code}</span><span>{item.name}</span><span>{item.price}</span><span className={item.percent.startsWith('-') ? 'down' : 'up'}>{item.percent}</span><span className={item.percent.startsWith('-') ? 'down' : 'up'}>{item.change}</span><span>{item.sector}</span><button onClick={() => toggleFavorite(item.id)}>移除</button></div>)}{favoriteSecurities.length === 0 && <button className="watch-empty" onClick={() => onNavigate('行情')}>还没有自选证券，前往行情添加</button>}</div><small className="demo-note">演示行情为合成数据；自选变更保存在本机</small></section>
        <section className="dash-panel heat-panel"><header><b>行业 / 概念热力图</b><span>行业 · DEMO</span></header><div className="heat-grid">{overview?.sectors.map(item => <div className={item.direction === 'up' ? 'heat-up' : 'heat-down'} key={item.name}><b>{item.name}</b><span>{item.percent}</span></div>)}</div></section>
        <section className="dash-panel alerts"><header><b>策略运行告警</b><button aria-label="通知入口" onClick={() => setNotificationsOpen(open => !open)}>通知 · DEMO</button></header>{activity?.alerts.map((alert, index) => <div className="alert" key={alert.title}><span>{index < 2 ? '▶' : '!'}</span><div><b>{alert.title}</b><small>{alert.detail}</small></div><strong>{alert.status}</strong></div>)}{notificationsOpen && <div className="notification-popover" role="dialog" aria-label="演示通知">4 条演示提醒：策略状态示例。不会触发真实执行。</div>}</section>
      </div>
      <div className="dash-row dash-bottom">
        <section className="dash-panel news"><header><b>市场要闻</b><span>演示内容 · DEMO</span></header>{activity?.news.map(item => <p key={item.time}><time>{item.time}</time>{item.title}</p>)}</section>
        <section className="dash-panel brief"><header><b>研究速览</b><span>演示内容 · DEMO</span></header>{activity?.briefs.map(item => <p key={item}>{item}</p>)}</section>
      </div>
    </div>
    <div className="dashboard-meta">{loading ? <DataStatus state="loading" title="正在载入演示数据" source="Mock Adapter" version="DEMO"/> : loadError ? <DataStatus state="error" title="演示数据加载失败" description="请重试原型适配器" source="Mock Adapter" version="DEMO" actionLabel="重试" onAction={() => setLoadGeneration(value => value + 1)}/> : securities.length === 0 ? <DataStatus state="empty" title="演示目录为空" source="Mock Adapter" version="DEMO"/> : <><span className="demo-pill">SYNTHETIC / DEMO</span>　数据源：统一原型 Mock Adapter　·　目录：{securities.length}　·　自选：{favoriteSecurities.length}　·　演示数据已加载　·　{securities.length} 证券</>}</div>
  </div>;
}
