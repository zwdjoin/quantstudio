import React, {useEffect, useState} from 'react';

type Request = (path:string, body?:unknown, method?:string, signal?:AbortSignal)=>Promise<any>;
type Notice = {exchange:string; year:number; version:string; source:string; published_date:string};

export function CalendarPlansView({request}:{request:Request}) {
  const [notices,N]=useState<Notice[]>([]), [version,V]=useState('XSHG-2025-ANNUAL');
  const [result,R]=useState<any>(null), [error,E]=useState('');
  const notice=notices.find(n=>n.version===version);
  useEffect(()=>{
    const c=new AbortController();
    request('/api/v1/data-center/calendar-plans',undefined,undefined,c.signal)
      .then(r=>{if(!c.signal.aborted)N(r.items)}).catch(e=>{if(!c.signal.aborted)E(String(e))});
    return ()=>c.abort();
  },[request]);
  useEffect(()=>{
    R(null);E('');if(!notice)return;
    const c=new AbortController(), year=notice.year;
    const query=new URLSearchParams({start:year+'-01-01',end:year+'-12-31'});
    request('/api/v1/data-center/calendar-plans/'+notice.exchange+'/'+year+'?'+query,undefined,undefined,c.signal)
      .then(r=>{if(!c.signal.aborted)R(r)}).catch(e=>{if(!c.signal.aborted)E(String(e))});
    return ()=>c.abort();
  },[request,notice]);
  return <section><h3>交易所年度休市计划</h3>
    <label>市场与版本 <select value={version} onChange={e=>V(e.target.value)}>
      {notices.map(n=><option key={n.version} value={n.version}>{n.exchange} · {n.year}</option>)}
    </select></label>
    {notice&&<p>CANDIDATE · 公告日期 {notice.published_date} · <a href={notice.source} target="_blank" rel="noreferrer">交易所公告</a></p>}
    <p>计划开市不代表实际成交；临时休市和证券停复牌仍需独立证据。</p>
    {error&&<p role="alert">{error}</p>}
    {result&&<><p>覆盖统计：{Object.entries(result.coverage).map(([k,v])=>k+' '+v).join(' · ')}</p>
      <details><summary>逐日计划</summary><table><thead><tr><th>日期</th><th>计划状态</th></tr></thead>
        <tbody>{result.items.map((r:any)=><tr key={r.date}><td>{r.date}</td><td>{r.state}</td></tr>)}</tbody></table></details></>}
  </section>;
}
