import React, {useEffect, useRef, useState} from 'react';
import {EvidenceCenterView} from './EvidenceCenterView';
import { PageHeader } from '../design-system';
import {createChart, CandlestickSeries, HistogramSeries, LineSeries} from 'lightweight-charts';

type Version = {version:string; source:string; quality_status:string; pit_status:string; imported_at:string; parent:string|null; symbols:string[]};
type Security = {symbol:string; name:string};
export type Bar = {trade_date:string; open:string; high:string; low:string; close:string; volume:string; turnover:string;
  ma5:number|null; ma10:number|null; ma20:number|null};
type Envelope = {scope:string; version:string; source:string; quality_status:string; pit_status:string; rows:Bar[]};
type Request = (path:string, body?:unknown, method?:string, signal?:AbortSignal)=>Promise<any>;

export function Charts({rows, theme, averages}:{rows:Bar[]; theme:string; averages:boolean}) {
  const price=useRef<HTMLDivElement>(null), volume=useRef<HTMLDivElement>(null), turnover=useRef<HTMLDivElement>(null);
  const [detail, setDetail]=useState<Bar|null>(null);
  useEffect(()=>{
    if (!price.current || !volume.current || !turnover.current || !rows.length) return;
    const options={autoSize:true,layout:{background:{color:theme==='light'?'#f4f7fa':'#0b1420'} as any,
      textColor:theme==='light'?'#334c63':'#9aadc0'},grid:{vertLines:{color:'#192a3d'},horzLines:{color:'#192a3d'}}};
    const p=createChart(price.current,options), v=createChart(volume.current,options), t=createChart(turnover.current,options);
    const candles=p.addSeries(CandlestickSeries,{upColor:'#ef5965',downColor:'#20b58a',wickUpColor:'#ef5965',wickDownColor:'#20b58a',borderVisible:false});
    candles.setData(rows.map(r=>({time:r.trade_date,open:+r.open,high:+r.high,low:+r.low,close:+r.close})) as any);
    if (averages) (['ma5','ma10','ma20'] as const).forEach((key,i)=>{
      const line=p.addSeries(LineSeries,{color:['#e9b849','#48b5f2','#bf73dc'][i],lineWidth:1,priceLineVisible:false});
      line.setData(rows.flatMap(r=>r[key]===null?[]:[{time:r.trade_date,value:r[key]}]) as any);
    });
    v.addSeries(HistogramSeries,{priceFormat:{type:'volume'}}).setData(rows.map(r=>({time:r.trade_date,value:+r.volume})) as any);
    t.addSeries(HistogramSeries,{priceFormat:{type:'volume'}}).setData(rows.map(r=>({time:r.trade_date,value:+r.turnover})) as any);
    const byDate=new Map(rows.map(r=>[r.trade_date,r]));
    setDetail(rows[rows.length-1]);
    p.subscribeCrosshairMove(e=>{const r=byDate.get(String(e.time)); if(r)setDetail(r)});
    const charts=[p,v,t]; let syncing=false;
    charts.forEach(c=>c.timeScale().fitContent());
    charts.forEach(c=>c.timeScale().subscribeVisibleLogicalRangeChange(range=>{
      if(!range||syncing)return; syncing=true;
      charts.filter(other=>other!==c).forEach(other=>other.timeScale().setVisibleLogicalRange(range)); syncing=false;
    }));
    return ()=>charts.forEach(c=>c.remove());
  },[rows,theme,averages]);
  return <div className="real-charts">
    {detail&&<p>{detail.trade_date}　开 {detail.open}　高 {detail.high}　低 {detail.low}　收 {detail.close}　量 {detail.volume}　额 {detail.turnover}</p>}
    <div ref={price} aria-label="真实实验日 K 线" style={{height:350}}/>
    <small>成交量 · 候选单位</small><div ref={volume} aria-label="真实实验成交量" style={{height:110}}/>
    <small>成交额 · 候选单位</small><div ref={turnover} aria-label="真实实验成交额" style={{height:110}}/>
  </div>;
}

export function ExperimentalMarketView({request,theme}:{request:Request;theme:string}) {
  const [versions,V]=useState<Version[]>([]), [version,VersionState]=useState(''), [securities,S]=useState<Security[]>([]);
  const [symbol,SymbolState]=useState(''), [search,Search]=useState(''), [start,Start]=useState(''), [end,End]=useState('');
  const [range,Range]=useState({start:'',end:''}), [data,D]=useState<Envelope|null>(null), [quality,Q]=useState<any>(null);
  const [securityVersion,SecurityVersion]=useState(''), [overview,O]=useState<any>(null), [evidence,Ev]=useState<any>(null);
  const effectiveVersion=securityVersion||version;
  const [error,E]=useState(''), [loading,L]=useState(false), [averages,A]=useState(true);
  const [favorites,F]=useState<string[]>(()=>{try{return JSON.parse(localStorage.getItem('qs.real.favorites')||'[]')}catch{return []}});
  const [onlyFavorites,OnlyFavorites]=useState(false), [retry,Retry]=useState(0);
  useEffect(()=>{
    const c=new AbortController(); E('');
    request('/api/v1/experimental/versions',undefined,undefined,c.signal).then(r=>{
      if(c.signal.aborted)return; V(r.versions); VersionState(r.active||r.versions[0]?.version||'');
    }).catch(e=>{if(!c.signal.aborted)E('实验数据不可用，请检查本地服务和授权。 '+String(e))});
    return ()=>c.abort();
  },[request,retry]);
  useEffect(()=>{
    if(!version){S([]);return}
    const c=new AbortController(); E('');
    request('/api/v1/experimental/securities?'+new URLSearchParams({version,q:search}),undefined,undefined,c.signal)
      .then(r=>{if(!c.signal.aborted){S(r.rows); SymbolState(old=>r.rows.some((s:Security)=>s.symbol===old&&(!onlyFavorites||favorites.includes(s.symbol)))?old:r.rows.find((s:Security)=>!onlyFavorites||favorites.includes(s.symbol))?.symbol||'')}})
      .catch(e=>{if(!c.signal.aborted){S([]);SymbolState('');E(String(e))}});
    return ()=>c.abort();
  },[request,version,search,onlyFavorites,favorites]);
  useEffect(()=>{SecurityVersion('')},[version,symbol]);
  useEffect(()=>{
    O(null);if(!version)return;
    const c=new AbortController();
    request('/api/v1/experimental/overview?'+new URLSearchParams({version}),undefined,undefined,c.signal)
      .then(o=>{if(!c.signal.aborted)O(o)})
      .catch(e=>{if(!c.signal.aborted)E(String(e))});
    return ()=>c.abort();
  },[request,version]);
  useEffect(()=>{
    Ev(null);if(!effectiveVersion||!symbol)return;
    const c=new AbortController();
    Promise.all(['semantics','admission'].map(path=>request('/api/v1/experimental/'+path+'?'+new URLSearchParams({version:effectiveVersion}),undefined,undefined,c.signal)))
      .then(([m,a])=>{if(!c.signal.aborted)Ev({matrix:m,admission:a})})
      .catch(e=>{if(!c.signal.aborted)E(String(e))});
    return ()=>c.abort();
  },[request,effectiveVersion,symbol]);
  useEffect(()=>{
    D(null); Q(null); if(!version||!symbol)return;
    const c=new AbortController(); L(true); E('');
    const params=new URLSearchParams({version:effectiveVersion,symbol}); if(range.start)params.set('start',range.start);if(range.end)params.set('end',range.end);
    Promise.all([request('/api/v1/experimental/bars?'+params,undefined,undefined,c.signal),
      request('/api/v1/experimental/quality?'+new URLSearchParams({version:effectiveVersion}),undefined,undefined,c.signal)])
      .then(([bars,quality])=>{if(!c.signal.aborted){if(bars.scope!=='LOCAL_REAL_NON_PIT')throw Error('数据范围不匹配');D(bars);Q(quality);L(false)}})
      .catch(e=>{if(!c.signal.aborted){E(String(e));L(false)}});
    return ()=>c.abort();
  },[request,version,effectiveVersion,symbol,range]);
  const toggle=()=>{const next=favorites.includes(symbol)?favorites.filter(s=>s!==symbol):[...favorites,symbol];F(next);localStorage.setItem('qs.real.favorites',JSON.stringify(next))};
  const selected=versions.find(v=>v.version===effectiveVersion);
  return <section className="experimental-market" style={{padding:20,overflow:'auto',height:'100%'}}>
    <PageHeader
      title="本地行情实验"
      eyebrow="LOCAL REAL DATA · NON-PIT"
      description="实验性候选数据 · 单位和授权需独立核验 · 不支持严格 PIT、正式复权或交易"
    />
    <EvidenceCenterView request={request} version={effectiveVersion} symbol={symbol}
      onSelectSymbol={(s,v)=>{if(versions.some(item=>item.version===v))VersionState(v);
        Search('');OnlyFavorites(false);SymbolState(s);}}/>
    <div className="toolbar">
      <label>数据源 <select aria-label="真实数据源" defaultValue="TDX_LOCAL"><option value="TDX_LOCAL">TDX 本地实验数据</option></select></label>
      <label>版本 <select aria-label="真实数据版本" value={version} onChange={e=>VersionState(e.target.value)}>
        {!versions.length&&<option value="">无版本</option>}
        {versions.map(v=><option key={v.version} value={v.version}>{v.version.slice(0,12)} · {v.quality_status}</option>)}
      </select></label>
      <input aria-label="真实证券搜索" placeholder="代码或名称" value={search} onChange={e=>Search(e.target.value)}/>
      <button onClick={()=>{const next=!onlyFavorites;OnlyFavorites(next);if(next&&!favorites.includes(symbol))SymbolState(securities.find(s=>favorites.includes(s.symbol))?.symbol||'')}}>{onlyFavorites?'全部证券':'自选'}</button>
      <select aria-label="真实证券" value={symbol} onChange={e=>SymbolState(e.target.value)}>
        {securities.filter(s=>!onlyFavorites||favorites.includes(s.symbol)).map(s=><option key={s.symbol} value={s.symbol}>{s.symbol} · {s.name}</option>)}
      </select>
      <button disabled={!symbol} onClick={toggle}>{favorites.includes(symbol)?'移出自选':'加入自选'}</button>
    </div>
    <div className="toolbar">
      <label>证券版本 <select aria-label="证券独立版本" value={effectiveVersion} onChange={e=>SecurityVersion(e.target.value)}>
        {versions.filter(v=>v.symbols?.includes(symbol)).map(v=><option key={v.version} value={v.version}>{v.version.slice(0,12)}</option>)}
      </select></label>
    </div>
    {overview&&<details open><summary>多证券概览 · {overview.total} 只</summary>
      <table><thead><tr><th>证券</th><th>历史覆盖</th><th>最新日期</th><th>有效 / 异常</th><th>来源 / 质量</th><th>版本</th></tr></thead>
      <tbody>{overview.rows.map((r:any)=><tr key={r.symbol}><td><button onClick={()=>{Search('');SymbolState(r.symbol)}}>{r.name} {r.symbol}</button></td>
      <td>{r.first_date||'未知'} ~ {r.last_date||'未知'}</td><td>{r.last_date||'未知'}</td><td>{r.valid} / {r.anomalies}</td>
      <td>{r.source} · {r.quality_status}</td><td>{r.version.slice(0,12)}</td></tr>)}</tbody></table>
      {Object.entries(overview.import_failures||{}).map(([s,reason])=><p key={s} role="status">{s} · 本次导入失败，已有版本可能为继承数据 · {String(reason)}</p>)}
    </details>}
    <div className="toolbar">
      <label>起始 <input type="date" aria-label="真实起始日期" value={start} onChange={e=>Start(e.target.value)}/></label>
      <label>结束 <input type="date" aria-label="真实结束日期" value={end} onChange={e=>End(e.target.value)}/></label>
      <button onClick={()=>Range({start,end})}>加载历史</button>
      <label><input type="checkbox" checked={averages} onChange={e=>A(e.target.checked)}/> MA5 / MA10 / MA20</label>
    </div>
    {error&&<p role="alert">{error} <button onClick={()=>Retry(n=>n+1)}>重试</button></p>}
    {loading&&<p>读取中</p>}
    {!error&&!loading&&(!data||!data.rows.length)&&<p>暂无已导入的实验性真实行情。</p>}
    {data&&<><p>来源 {data.source} · {selected?.quality_status} · PIT {data.pit_status} · 更新 {selected?.imported_at}</p>
      <Charts rows={data.rows} theme={theme} averages={averages}/>
      {evidence&&<details><summary>字段证据与 Standard 准入评估</summary>
      <pre style={{whiteSpace:'pre-wrap'}}>{JSON.stringify({fields:evidence.matrix.fields[symbol],assessment:evidence.admission.dimensions[symbol],standard_allowed:evidence.admission.standard_allowed,pit_risks:evidence.admission.pit_risks},null,2)}</pre></details>}
      <details><summary>版本质量与来源</summary><pre style={{whiteSpace:'pre-wrap'}}>{JSON.stringify(quality.reports?.[symbol]||quality,null,2)}</pre></details></>}
  </section>;
}
