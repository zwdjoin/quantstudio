import React, {useEffect, useState} from 'react';
import {PitReplayView} from './PitReplayView';
import {CalendarPlansView} from './CalendarPlansView';
import {HistoricalIdentityView} from './HistoricalIdentityView';
import {SecurityHistoryView} from './SecurityHistoryView';
import {ResearchScopeView} from './ResearchScopeView';

type Request = (path:string, body?:unknown, method?:string, signal?:AbortSignal)=>Promise<any>;
const areas = ['数据授权中心','TDX 格式与字段规范中心','交易日历中心','公司行为与复权证据中心','PIT 与质量重放','证券历史验证','研究范围工作台'];
const levelNames = ['Raw Imported','Format Verified','Semantics Verified','Calendar Verified',
  'Corporate Actions Verified','Authorization Verified','PIT Verified'];

function Status({value}:{value:string}) {
  const color = value==='VERIFIED'||value==='ALLOWED'?'#16845c':value==='CONFLICTED'||value==='DENIED'?'#c84a48':'#ad7618';
  return <strong style={{color}}>{value||'UNKNOWN'}</strong>;
}

export function EvidenceCenterView({request, version, symbol,onSelectSymbol}:{request:Request;version:string;symbol:string;onSelectSymbol:(s:string,v:string)=>void}) {
  const [area,A]=useState(0), [data,D]=useState<any>(null), [error,E]=useState('');
  const [coverage,C]=useState<any>(null);
  const [market,M]=useState(''), [selected,S]=useState(''), [source,U]=useState('');
  useEffect(()=>{
    D(null);E('');if(!version)return;
    const c=new AbortController();
    request('/api/v1/experimental/evidence-center?'+new URLSearchParams({version}),undefined,undefined,c.signal)
      .then(r=>{if(!c.signal.aborted)D(r)})
      .catch(e=>{if(!c.signal.aborted)E(String(e))});
    return ()=>c.abort();
  },[request,version]);
  useEffect(()=>{
    C(null);if(area!==2||!version||!symbol)return;
    const c=new AbortController();
    request('/api/v1/experimental/calendar-coverage?'+new URLSearchParams({version,symbol}),undefined,undefined,c.signal)
      .then(r=>{if(!c.signal.aborted)C(r)})
      .catch(e=>{if(!c.signal.aborted)E(String(e))});
    return ()=>c.abort();
  },[request,area,version,symbol]);
  const rows=(data?.rows||[]).filter((r:any)=>(!selected||r.symbol===selected)&&
    (!market||({sh:'SSE',sz:'SZSE',bj:'BSE'} as Record<string,string>)[r.symbol.slice(0,2)]===market));
  return <details className="evidence-center"><summary>数据证据与标准化工作台</summary>
    <p>只读证据 · 当前版本 {version||'未选择'} · Standard / Strict PIT / 正式复权均关闭</p>
    <div className="toolbar">
      <label>证券 <select value={selected} onChange={e=>S(e.target.value)} aria-label="证据证券">
        <option value="">全部</option>{data?.rows.map((r:any)=><option key={r.symbol}>{r.symbol}</option>)}</select></label>
      <label>市场 <select value={market} onChange={e=>M(e.target.value)} aria-label="证据市场">
        <option value="">全部</option>{['SSE','SZSE','BSE','HKEX'].map(m=><option key={m}>{m}</option>)}</select></label>
      <label>来源 <select value={source} onChange={e=>U(e.target.value)} aria-label="证据来源">
        <option value="">全部</option>{data?.sources.map((s:any)=><option key={s.source_id} value={s.source_id}>{s.source_name}</option>)}</select></label>
      <button onClick={()=>{S('');M('');U('')}}>清除筛选</button>
    </div>
    <nav className="toolbar">{areas.map((name,i)=><button key={name} aria-pressed={area===i} onClick={()=>A(i)}>{name}</button>)}</nav>
    {area===0&&<HistoricalIdentityView request={request}/>}
    {area===2&&<CalendarPlansView request={request}/>}
    {area===5&&<SecurityHistoryView request={request} version={version} symbol={symbol}/>}
    {area===6&&<ResearchScopeView request={request} version={version} symbol={symbol}
      onEvidence={(s,v)=>{onSelectSymbol(s,v);A(5);}}/>}
    {area===4&&<PitReplayView request={request} version={version}/>}
    {error&&<p role="alert">{error}</p>}
    {!data&&!error&&<p>暂无证据报告</p>}
    {data&&<>
      {area===0&&<><h3>来源登记</h3>{data.sources.filter((s:any)=>!source||s.source_id===source).map((s:any)=>
        <p key={s.source_id}>{s.source_name} · {s.source_type} · <Status value={s.verification_status}/></p>)}
        <h3>用途授权</h3><p>30 天内到期 · {data.license_expiring_30d===null?'UNKNOWN':data.license_expiring_30d?'是':'否'}</p><table><thead><tr><th>用途</th><th>状态</th></tr></thead><tbody>
          {Object.entries(data.license_uses).map(([k,v])=><tr key={k}><td>{k}</td><td><Status value={String(v)}/></td></tr>)}</tbody></table></>}
      {area===1&&<><h3>格式版本</h3>{data.formats.map((f:any)=><p key={f.format_id+f.version}>{f.format_id} / {f.version} · {f.byte_order} · {f.record_length} bytes · <Status value={f.status}/></p>)}
        <details><summary>标准字段字典</summary><pre>{JSON.stringify(data.field_dictionary,null,2)}</pre></details>
        {rows.map((r:any)=><details key={r.symbol} open={!selected?false:true}><summary>{r.symbol} 字段证据</summary>
          <table><thead><tr><th>字段</th><th>单位</th><th>状态</th></tr></thead><tbody>
          {Object.entries(r.fields).map(([k,v]:[string,any])=><tr key={k}><td>{k}</td><td>{v.unit}</td><td><Status value={v.status}/></td></tr>)}</tbody></table></details>)}</>}
      {area===2&&<><h3>日历覆盖与缺失日期</h3>{coverage&&<pre>{JSON.stringify(coverage.reports,null,2)}</pre>}{data.calendars.length?<pre>{JSON.stringify(data.calendars,null,2)}</pre>:<p><Status value="UNKNOWN"/> · 未登记经核验的市场历史日历或停复牌证据</p>}</>}
      {area===3&&<><h3>公司行为时间线</h3>{data.actions.length?<pre>{JSON.stringify(data.actions,null,2)}</pre>:<p><Status value="UNKNOWN"/> · 暂无已核验事件</p>}
        <h3>研究复权因子</h3>{data.factors.length?<pre>{JSON.stringify(data.factors,null,2)}</pre>:<p><Status value="UNKNOWN"/> · 暂无可复算因子</p>}</>}
      <h3>原始指纹与质量</h3>{rows.map((r:any)=><details key={r.symbol}>
        <summary>{r.symbol} 血缘与质量</summary><p>Raw 版本 {r.raw_lineage?.raw_version||'UNKNOWN'}</p>
        <p>原文件 SHA-256 {r.raw_lineage?.file_sha256||'UNKNOWN'}</p>
        <p>实验清单 SHA-256 {r.raw_lineage?.manifest_sha256||'UNKNOWN'}</p>
        <pre>{JSON.stringify(r.quality,null,2)}</pre></details>)}
      <h3>独立准入条件</h3>{rows.map((r:any)=><details key={r.symbol}><summary>{r.symbol} 准入报告</summary>
        {Object.entries(r.decisions?.STANDARD?.blockers||{}).map(([k,v]:[string,any])=><p key={k}>
          <Status value={v.status}/> · {v.needed}</p>)}
        <table><tbody>{Object.entries(r.levels).map(([k,v],i)=><tr key={k}><td>{k} · {levelNames[i]}</td><td><Status value={String(v)}/></td></tr>)}</tbody></table></details>)}
      <details><summary>历史准入决策</summary>{data.admission_history?.length?
        <pre>{JSON.stringify(data.admission_history,null,2)}</pre>:<p>UNKNOWN · 暂无签名历史决策</p>}</details>
      <details><summary>证据审计记录</summary>{data.evidence.map((e:any)=><p key={e.evidence_id}>
        {e.evidence_type} · {e.subject} · <Status value={e.status}/> · 观察 {e.observed_at||'UNKNOWN'} · 记录 {e.recorded_at||'UNKNOWN'}</p>)}</details>
      <h3>未解决问题</h3><ul>{data.unresolved.map((v:string)=><li key={v}>{v}</li>)}</ul>
    </>}
  </details>;
}
