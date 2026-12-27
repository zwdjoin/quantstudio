import React, {useState} from 'react';
type Request = (path:string, body?:unknown, method?:string, signal?:AbortSignal)=>Promise<any>;

export function HistoricalIdentityView({request}:{request:Request}) {
  const [exchange,X]=useState('XSHE'), [code,C]=useState('000001'), [on,D]=useState('2010-07-01');
  const [result,R]=useState<any>(null), [error,E]=useState('');
  async function search() {
    R(null);E('');
    try {
      R(await request('/api/v1/data-center/historical-identity?'+new URLSearchParams({exchange,code,on})));
    } catch(e) {E(String(e));}
  }
  return <section><h3>历史证券身份点证据</h3>
    <label>市场 <select value={exchange} onChange={e=>X(e.target.value)}>
      {['XSHG','XSHE','XBSE'].map(x=><option key={x}>{x}</option>)}</select></label>
    <label> 代码 <input value={code} maxLength={6} onChange={e=>C(e.target.value)}/></label>
    <label> 日期 <input type="date" value={on} onChange={e=>D(e.target.value)}/></label>
    <button onClick={search}>查询证据</button>
    {error&&<p role="alert">{error}</p>}
    {result&&<><p>{result.status} · 类型 {result.instrument_type} · 有效区间 {result.identity_interval}</p>
      {result.observations.map((o:any,i:number)=><p key={i}>{o.name} · <a href={o.source} target="_blank" rel="noreferrer">来源公告</a></p>)}</>}
    <p>仅返回指定日期的公告观察，不推断完整历史身份。</p>
  </section>;
}
