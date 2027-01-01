import React, { useEffect, useMemo, useState } from 'react';
import { MarketDataError, type MarketService } from '../services/market';
import type { SecurityMasterRecord, SecurityMasterService } from '../services/securityMaster';
import type { WatchlistService, WatchlistSnapshot } from '../services/watchlist';
import { MetricCard, PageHeader } from '../design-system';

type ApiRequest=(path:string,body?:unknown,method?:string,signal?:AbortSignal)=>Promise<any>;
type Props = { request:ApiRequest; securityService: SecurityMasterService; marketService: MarketService; watchlistService: WatchlistService; searchText: string; onSearch: (value:string)=>void; version: string; asOf: string; onSelect:(record:SecurityMasterRecord,version:string,asOf:string,receivedAt:string)=>void; onWatchlistSnapshot:(snapshot:WatchlistSnapshot)=>void; onNavigate:(section:string)=>void };
type Sample = { record:SecurityMasterRecord; close:number|null; change:number|null; source:string; receivedAt:string; error?:string };

export function ApiDashboardOverview({request,securityService,marketService,watchlistService,searchText,onSearch,version,asOf,onSelect,onWatchlistSnapshot,onNavigate}:Props) {
  const [records,R]=useState<SecurityMasterRecord[]>([]),[masterVersion,V]=useState(''),[masterTime,MT]=useState(''),[total,Total]=useState(0);
  const [samples,S]=useState<Sample[]>([]),[watchlist,W]=useState<WatchlistSnapshot|null>(null),[error,E]=useState(''),[loading,L]=useState(true),[busy,B]=useState(false),[retry,Retry]=useState(0),[authRequired,AuthRequired]=useState(false),[enrollmentCode,EnrollmentCode]=useState(''),[authBusy,AuthBusy]=useState(false);
  const [operations,Operations]=useState<any>(null),[operationsError,OperationsError]=useState(''),[operationsRetry,OperationsRetry]=useState(0);
  useEffect(()=>{const controller=new AbortController();let active=true;L(true);E('');
    const timer=window.setTimeout(()=>void securityService.search({query:searchText.trim(),on:asOf.slice(0,10),versionId:version||undefined,limit:50},controller.signal).then(async result=>{
      if(!active)return;R(result.records);V(result.version);MT(result.receivedAt);Total(result.totalCount);
      AuthRequired(false);
      if(searchText.trim()){S([]);return}
      const start=new Date(Date.parse(asOf.slice(0,10)+'T00:00:00Z')-45*86400000).toISOString().slice(0,10);
      const values=await Promise.all(result.records.slice(0,20).map(async record=>{
        try{
          const market=await marketService.getBars({instrumentId:record.instrumentId,start,end:asOf.slice(0,10),asOf,version:result.version,priceView:'raw',anchor:'',period:'1d'},controller.signal);
          const bars=market.bars.filter(bar=>bar.close!==null),last=bars.at(-1),prior=bars.at(-2);
          return {record,close:last?.close??null,change:last&&last.close!==null&&prior&&prior.close!==null?last.close-prior.close:null,source:market.source,receivedAt:market.receivedAt};
        }catch(reason){if(reason instanceof MarketDataError&&reason.status===401)throw reason;return {record,close:null,change:null,source:'API',receivedAt:'',error:reason instanceof Error?reason.message:String(reason)}}
      }));
      if(active)S(values);
    }).catch(reason=>{if(active&&!controller.signal.aborted){R([]);S([]);const message=reason instanceof Error?reason.message:'API 市场快照读取失败';AuthRequired(Boolean(reason&&typeof reason==='object'&&'status' in reason&&(reason as {status?:number}).status===401));E(searchText.trim()?`API 搜索失败：${message}`:message)}}).finally(()=>{if(active&&!controller.signal.aborted)L(false)}),180);
    return()=>{active=false;window.clearTimeout(timer);controller.abort()};
  },[securityService,marketService,searchText,version,asOf,retry]);
  useEffect(()=>{const controller=new AbortController();Operations(null);OperationsError('');void request('/api/v1/data-operations',undefined,'GET',controller.signal).then(value=>{if(!controller.signal.aborted)Operations(value)}).catch(reason=>{if(!controller.signal.aborted)OperationsError(reason instanceof Error?reason.message:'数据运营状态读取失败')});return()=>controller.abort()},[request,operationsRetry]);
  useEffect(()=>{const controller=new AbortController();let active=true;void watchlistService.load('我的自选',controller.signal).then(snapshot=>{if(active){W(snapshot);onWatchlistSnapshot(snapshot)}}).catch(reason=>{if(active&&!controller.signal.aborted)E(reason instanceof Error?reason.message:'API 自选读取失败')});return()=>{active=false;controller.abort()}},[watchlistService,retry]);
  const breadth=useMemo(()=>samples.reduce((sum,row)=>{if(row.change===null)sum.unknown++;else if(row.change>0)sum.up++;else if(row.change<0)sum.down++;else sum.flat++;return sum},{up:0,down:0,flat:0,unknown:0}),[samples]);
  async function mutate(action:()=>Promise<WatchlistSnapshot>){B(true);E('');try{const result=await action();W(result);onWatchlistSnapshot(result)}catch(reason){E(reason instanceof Error?reason.message:'API 自选操作失败')}finally{B(false)}}
  async function authenticate(){if(!securityService.authenticate||!enrollmentCode)return;AuthBusy(true);try{await securityService.authenticate(enrollmentCode);EnrollmentCode('');AuthRequired(false);E('');Retry(value=>value+1)}catch(reason){E(reason instanceof Error?reason.message:'API 授权失败')}finally{AuthBusy(false)}}
  const on=asOf.slice(0,10);
  return <section className="dashboard" aria-label="API 市场总览">
    <PageHeader title="市场总览" description={`API · SYNTHETIC VALIDATION · ${on}`} actions={<><form className="dashboard-search" onSubmit={event=>event.preventDefault()}><input aria-label="Dashboard 证券搜索" placeholder="搜索证券代码 / 名称" value={searchText} onChange={event=>onSearch(event.target.value)}/></form><button onClick={()=>onNavigate('行情')}>打开行情中心</button></>}/>
    <div className="dashboard-body">
      <header><h2>版本化市场快照</h2><span>API · SYNTHETIC VALIDATION · {on}</span></header>
      {loading&&<p role="status">正在读取版本化证券主数据与日线样本…</p>}
      {error&&<p role={searchText.trim()?'status':'alert'}>{error} <button onClick={()=>Retry(value=>value+1)}>重试</button>{authRequired&&securityService.authenticate&&<span className="api-enrollment"><input type="password" minLength={32} maxLength={128} aria-label="API enrollment code" value={enrollmentCode} onChange={event=>EnrollmentCode(event.target.value)} placeholder="本次会话配对码"/><button disabled={enrollmentCode.length<32||authBusy} onClick={()=>void authenticate()}>{authBusy?'授权中…':'授权并重试'}</button></span>}</p>}
      {!loading&&!error&&<>
        <section className="dash-row dash-top" aria-label="API 市场摘要">
          <MetricCard className="dashboard-api-metric" title="主数据目录" value={total} unit="只" description={`${records.length} 条已读取 · ${records.length<total?'分页样本':'当前目录完整'} · 版本 ${masterVersion}`}/>
          <MetricCard className="dashboard-api-metric" title="日线样本上涨" value={samples.length ? breadth.up : null} unit="只" description={samples.length ? `下跌 ${breadth.down} · 平盘 ${breadth.flat} · 无可比前值 ${breadth.unknown}；按最多 20 条当前版本证券样本统计，不代表全市场。` : '暂无可比日线样本'}/>
          <article className="dash-panel"><h3>数据上下文</h3><p>查询时点 {asOf}</p><p>证券主数据接收 {masterTime||'—'}</p><p>行情数据接收 {samples.find(row=>row.receivedAt)?.receivedAt||'—'}</p><p>行情来源 {samples.find(row=>row.source)?.source||'无样本'}</p><p>行情失败样本 {samples.filter(row=>row.error).length}</p></article><article className="dash-panel"><h3>数据健康与任务</h3>{operationsError?<p role="status">运营状态读取失败 · {operationsError}</p>:!operations?<p role="status">正在读取本机运营状态…</p>:!operations.enabled?<p>本机数据运营服务未配置</p>:<><p>Worker {operations.scheduling?.workers?.some((worker:any)=>worker.recent)?'在线':'未连接'}</p><p>任务 {operations.tasks?.length||0} · 活动 {operations.tasks?.filter((task:any)=>['queued','running','paused'].includes(task.state)).length||0} · 失败 {operations.tasks?.filter((task:any)=>task.state==='failed').length||0}</p>{operations.assets?.datasets?.[0]&&<p>数据版本 {operations.assets.datasets[0].version} · 质量 {JSON.stringify(operations.assets.datasets[0].quality)}</p>}<button onClick={()=>onNavigate('数据中心')}>打开数据中心</button></>}<button onClick={()=>OperationsRetry(value=>value+1)}>刷新运营状态</button></article>
        </section>
        {searchText.trim()?<section className="dash-panel" role="listbox" aria-label="证券搜索结果"><h3>证券搜索结果</h3>{records.map(record=><article key={record.instrumentId} role="option"><b>{record.code} · {record.name}</b><span> {record.exchange} · {record.status} · {record.instrumentId}</span><button onClick={()=>onSelect(record,masterVersion,asOf,masterTime)}>查看行情</button><button disabled={busy||Boolean(watchlist?.items.some(item=>item.instrumentId===record.instrumentId))} onClick={()=>void mutate(()=>watchlistService.add(record.instrumentId,'我的自选'))}>加入自选</button></article>)}{records.length===0&&<p role="status">没有匹配证券 · API 主数据</p>}</section>:<>
          <section className="dash-panel"><h3>版本化证券日线样本 ({samples.length})</h3>{samples.map(row=><article className="watch-line" key={row.record.instrumentId}><span>{row.record.code}</span><button className="watch-open" onClick={()=>onSelect(row.record,masterVersion,asOf,row.receivedAt)}>{row.record.name}</button><span>{row.error?'行情读取失败':row.close??'缺失'}</span><span className={row.change===null?'':row.change>=0?'up':'down'}>{row.error?row.error:row.change===null?'无前值':row.change.toFixed(2)}</span><span>{row.record.exchange} · {row.record.status}</span><button disabled={busy||Boolean(watchlist?.items.some(item=>item.instrumentId===row.record.instrumentId))} onClick={()=>void mutate(()=>watchlistService.add(row.record.instrumentId,'我的自选'))}>加入自选</button></article>)}{samples.length===0&&<p>当前版本无可读取的日线样本。</p>}</section>
          <section className="dash-panel watch-panel"><h3>我的关注 · API Preferences</h3>{watchlist?.items.map(item=><article key={item.instrumentId}><button onClick={()=>onSelect(item,item.masterVersion,asOf,watchlist.receivedAt)}>{item.code} · {item.name}</button><span>{item.exchange} · {item.status} · {item.instrumentId}</span><button disabled={busy} onClick={()=>void mutate(()=>watchlistService.remove(item.instrumentId,'我的自选'))}>移除</button></article>)}{watchlist&&!watchlist.items.length&&<p>自选列表为空，可从上方版本化样本加入。</p>}</section>
        </>}
      </>}
    </div>
  </section>;
}
