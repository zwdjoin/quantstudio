import React, {useState} from 'react';

type Request = (path:string, body?:unknown, method?:string, signal?:AbortSignal)=>Promise<any>;

export function PitReplayView({request, version}:{request:Request;version:string}) {
  const [asOf,A]=useState(''), [date,D]=useState(''), [pool,P]=useState(''), [previous,V]=useState('');
  const [record,Q]=useState(''), [runId,I]=useState('');
  const [result,R]=useState<any>(null), [error,E]=useState(''), [busy,B]=useState(false);
  async function run(compare:boolean) {
    if(!version||!asOf||!date||!pool||(compare&&!previous))return;
    B(true);E('');R(null);
    const params=new URLSearchParams({version,as_of:asOf,business_date:date,pool_id:pool});
    if(compare)params.set('previous_version',previous);
    try {R(await request('/api/v1/experimental/pit-replay'+(compare?'/compare':'')+'?'+params))}
    catch(e){E('重放不可用，请核对授权、历史证据及查询参数。 '+String(e))}
    finally {B(false)}
  }
  async function preview() {
    if(!version||!record)return;
    B(true);E('');R(null);
    try {R(await request('/api/v1/experimental/standard-preview?'+new URLSearchParams({version,record_id:record})))}
    catch(e){E('标准预览未通过证据准入。 '+String(e))}
    finally {B(false)}
  }
  async function backtest() {
    if(!version||!runId)return;
    B(true);E('');R(null);
    try {R(await request('/api/v1/experimental/historical-backtest?'+new URLSearchParams({version,run_id:runId})))}
    catch(e){E('历史回测不可用，请核对研究授权及签名证据。 '+String(e))}
    finally {B(false)}
  }
  return <section aria-label="PIT 与质量重放">
    <h3>PIT 与质量重放</h3>
    <p>只读研究诊断 · 必须具备当前研究用途授权及逐记录历史证据。严格 PIT 和 Standard 发布保持关闭。</p>
    <form onSubmit={e=>{e.preventDefault();void run(false)}}>
      <label>决策时刻（含时区） <input required value={asOf} onChange={e=>A(e.target.value)} placeholder="2025-01-10T15:00:00+08:00"/></label>
      <label>业务日期 <input required type="date" value={date} onChange={e=>D(e.target.value)}/></label>
      <label>历史标的池 ID <input required value={pool} onChange={e=>P(e.target.value)}/></label>
      <button disabled={busy||!version}>重放历史版本</button>
      <label>对比版本 <input value={previous} onChange={e=>V(e.target.value)}/></label>
      <button type="button" disabled={busy||!version||!previous||!asOf||!date||!pool}
        onClick={()=>void run(true)}>比较重放版本</button>
    </form>
    <form onSubmit={e=>{e.preventDefault();void preview()}}>
      <label>原始记录 ID <input required value={record} onChange={e=>Q(e.target.value)}/></label>
      <button disabled={busy||!version}>查看标准化预览</button>
    </form>
    <form onSubmit={e=>{e.preventDefault();void backtest()}}>
      <label>已登记历史回测 ID <input required value={runId} onChange={e=>I(e.target.value)}/></label>
      <button disabled={busy||!version}>执行历史研究回测</button>
    </form>
    {result?.result&&<details open><summary>回测结果和证据</summary><pre>{JSON.stringify(result,null,2)}</pre></details>}
    {result?.reason&&<p role="alert">{result.reason}</p>}
    {result?.classification==='RESEARCH_PREVIEW'&&<pre>{JSON.stringify(result,null,2)}</pre>}
    {error&&<p role="alert">{error}</p>}
    {result&&<><p role="status">{result.status||result.classification||'版本比较'} · {result.sha256||result.current_sha256}</p>
      {result.issues?.map((x:any,i:number)=><p key={i}>{x.reason} · {x.instrument||x.record_id||x.key}</p>)}
      {result.conflicts?.map((x:any,i:number)=><p key={i}>CONFLICTED · {x.domain} · {x.key}</p>)}
      <details><summary>研究指标、版本血缘及差异</summary>
        <pre>{JSON.stringify({metrics:result.metrics,factors:result.factor_results,risks:result.pit_risks,
          lineage:result.lineage,changes:result.changes},null,2)}</pre></details>
    </>}
  </section>;
}
