import React, {useEffect, useState} from 'react';

type Request=(path:string,body?:unknown,method?:string,signal?:AbortSignal)=>Promise<any>;
const base='/api/v1/experimental/research-runs';

export function ResearchRunPanel({request,snapshot,status}:{request:Request;snapshot:string;status:string}) {
  const [definitions,D]=useState<any[]>([]),[selected,S]=useState(''),[parameters,P]=useState('{}');
  const [result,R]=useState<any>(null),[history,H]=useState<any[]>([]),[other,O]=useState('');
  const [comparison,C]=useState<any>(null),[error,E]=useState(''),[busy,B]=useState(false);
  const [analysis,A]=useState<any>(null),[reproduction,V]=useState<any>(null),[ledgerAudit,L]=useState<any>(null);
  useEffect(()=>{
    let active=true;
    D([]);S('');P('{}');R(null);C(null);A(null);V(null);L(null);V(null);L(null);E('');O('');
    if(snapshot&&status==='PASS') {
      request('/api/v1/experimental/research-run-definitions?'+new URLSearchParams({snapshot_id:snapshot}))
        .then(x=>{if(active)D(x.definitions)}).catch(e=>{if(active)E(String(e))});
    }
    return ()=>{active=false};
  },[request,snapshot,status]);
  async function refresh(){const h=await request(base);H(h.runs);}
  function select(id:string){
    S(id);P(JSON.stringify(definitions.find(x=>x.run_id===id)?.parameters||{},null,2));R(null);C(null);A(null);V(null);L(null);
  }
  async function run(){
    B(true);E('');R(null);C(null);A(null);V(null);L(null);
    try {
      const x=await request(base,{snapshot_id:snapshot,run_id:selected,parameters:JSON.parse(parameters),persist:true},'POST');
      R(x);if(x.status==='RESEARCH_ONLY')await refresh();
    }catch(e){E(String(e))}finally{B(false)}
  }
  async function open(id:string){
    if(!id)return;
    B(true);E('');C(null);A(null);V(null);L(null);
    try{R(await request(base+'/'+id))}catch(e){E(String(e))}finally{B(false)}
  }
  async function compare(){
    B(true);E('');
    try{C(await request('/api/v1/experimental/research-run-compare?'+new URLSearchParams({left:other,right:result.result_hash})));}
    catch(e){E(String(e))}finally{B(false)}
  }
  async function analyze(reference?:string){
    B(true);E('');
    try{A(await request('/api/v1/experimental/research-run-analysis/'+result.result_hash+
      (reference?'?'+new URLSearchParams({reference}):'')))}
    catch(e){E(String(e))}finally{B(false)}
  }
  async function audit(){
    B(true);E('');L(null);
    try{L(await request('/api/v1/experimental/research-run-ledger-audit/'+result.result_hash))}
    catch(e){E(String(e))}finally{B(false)}
  }
  async function reproduce(){
    B(true);E('');V(null);L(null);
    try{V(await request('/api/v1/experimental/research-run-reproduction/'+result.result_hash))}
    catch(e){E(String(e))}finally{B(false)}
  }
  const marks=result?.replay?.result?.equity_curve||[];
  const equities:number[]=marks.filter((m:any)=>m.equity!==null).map((m:any)=>Number(m.equity));
  const lo=Math.min(...equities),hi=Math.max(...equities);
  const points=marks.map((m:any,i:number)=>m.equity===null?null:
    `${10+i*580/Math.max(1,marks.length-1)},${150-(Number(m.equity)-lo)*130/Math.max(hi-lo,1e-9)}`);
  return <section aria-label="历史研究回测"><h3>历史研究回测</h3>
    <p>仅对通过准入的已保存快照执行。当前支持单证券、不复权及有开盘容量证据的区间。</p>
    {(!snapshot||status!=='PASS')&&<p>请先保存 PASS 研究范围快照。</p>}
    {snapshot&&status==='PASS'&&!definitions.length&&<p>暂无与该快照绑定的已签名执行定义。</p>}
    <label>执行定义 <select value={selected} disabled={busy} onChange={e=>select(e.target.value)}>
      <option value="">选择</option>{definitions.map(d=><option key={d.run_id} value={d.run_id}>{d.run_id}</option>)}</select></label>
    <label>策略与费用参数 JSON <textarea value={parameters} disabled={!selected||busy} onChange={e=>P(e.target.value)}/></label>
    <button disabled={!selected||busy||status!=='PASS'} onClick={()=>void run()}>执行并保存研究结果</button>
    <button disabled={busy} onClick={()=>void refresh().catch(e=>E(String(e)))}>刷新结果历史</button>
    <label>已保存结果 <select value="" disabled={busy} onChange={e=>void open(e.target.value)}><option value="">选择</option>
      {history.map(h=><option key={h.result_hash} value={h.result_hash}>{h.run_id} · {h.result_hash.slice(0,12)}</option>)}</select></label>
    {error&&<p role="alert">{error}</p>}
    {result?.reason&&<p role="alert">{result.status} · {result.reason}</p>}
    {result?.replay&&<><h4>回测结果</h4><p>{result.instrument} · {result.start} – {result.end} · {result.price_basis}</p>
      <p>结果指纹 {result.result_hash}</p><p>{result.risks.join(' · ')}</p>
      <pre>{JSON.stringify(result.replay.result.metrics,null,2)}</pre>
      <button disabled={busy} onClick={()=>void analyze()}>计算绩效分析</button>
      <button disabled={busy} onClick={()=>void reproduce()}>重新执行并核对指纹</button>
      <button disabled={busy} onClick={()=>void audit()}>独立核对账本</button>
      {ledgerAudit&&<details open><summary>账本核对 {ledgerAudit.status}</summary><pre>{JSON.stringify(ledgerAudit,null,2)}</pre></details>}
      {reproduction&&<p role="status">复现 {reproduction.status} · {reproduction.reason||'同一引擎重放，独立实现验证仍需另行执行'}</p>}
      {analysis&&<details open><summary>绩效指标及计算口径</summary><pre>{JSON.stringify(analysis,null,2)}</pre></details>}
      {!!analysis?.drawdown_curve?.length&&<svg viewBox="0 0 600 120" role="img" aria-label="回撤曲线">
        <polyline fill="none" stroke="currentColor" strokeWidth="2" points={analysis.drawdown_curve.map((p:any,i:number)=>
          `${i*600/Math.max(1,analysis.drawdown_curve.length-1)},${Number(p.fraction)*110}`).join(' ')}/></svg>}
      {equities.length>0&&<svg viewBox="0 0 600 160" role="img" aria-label="净值曲线">
        {points.map((p:string|null,i:number)=>p&&i>0&&points[i-1]&&<polyline key={i} points={points[i-1]+' '+p}
          fill="none" stroke="currentColor" strokeWidth="2"/>)}</svg>}
      <details><summary>交易明细</summary><pre>{JSON.stringify(result.replay.result.fills,null,2)}</pre></details>
      <details><summary>订单与版本证据</summary><pre>{JSON.stringify({orders:result.replay.result.orders,versions:result.versions},null,2)}</pre></details>
      <label>对比结果 <select value={other} onChange={e=>O(e.target.value)}><option value="">选择</option>
        {history.map(h=><option key={h.result_hash} value={h.result_hash}>{h.result_hash.slice(0,12)}</option>)}</select></label>
      <button disabled={!other||busy} onClick={()=>void compare()}>比较回测</button>
      <button disabled={!other||busy} onClick={()=>void analyze(other)}>计算对照收益差异</button>
      {comparison&&<pre>{JSON.stringify(comparison,null,2)}</pre>}</>}
  </section>;
}
