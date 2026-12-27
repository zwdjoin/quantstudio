import React, {useEffect, useState} from 'react';
type Request = (path:string, body?:unknown, method?:string, signal?:AbortSignal)=>Promise<any>;

export function SecurityHistoryView({request,version,symbol}:{request:Request;version:string;symbol:string}) {
  const [selected,Q]=useState(symbol);
  const [start,S]=useState('2025-01-01'), [end,E]=useState('2025-12-31');
  const [fields,F]=useState('open,close'), [basis,B]=useState('RAW'), [pit,P]=useState(false);
  const [previous,V]=useState(''), [result,R]=useState<any>(null), [error,X]=useState('');
  const [loading,L]=useState(false);
  useEffect(()=>{Q(symbol);R(null);X('');},[symbol,version]);
  async function run() {
    R(null);X('');L(true);
    try {
      const q=new URLSearchParams({version,symbol:selected,start,end,fields,price_basis:basis,require_pit:String(pit)});
      if(previous)q.set('previous_version',previous);
      R(await request('/api/v1/experimental/security-history?'+q));
    } catch(e) {X(String(e));} finally {L(false);}
  }
  return <section><h3>证券历史验证 · {selected}</h3>
    <label>证券代码 <input value={selected} onChange={e=>{Q(e.target.value);R(null);}}/></label>
    <label>开始 <input type="date" value={start} onChange={e=>{S(e.target.value);R(null);}}/></label>
    <label>结束 <input type="date" value={end} onChange={e=>{E(e.target.value);R(null);}}/></label>
    <label>依赖字段 <input value={fields} onChange={e=>{F(e.target.value);R(null);}}/></label>
    <label>价格口径 <select value={basis} onChange={e=>{B(e.target.value);R(null);}}>
      {['RAW','FORWARD','BACKWARD'].map(v=><option key={v}>{v}</option>)}</select></label>
    <label><input type="checkbox" checked={pit} onChange={e=>{P(e.target.checked);R(null);}}/> 检查 PIT</label>
    <label>对比版本 <input value={previous} onChange={e=>{V(e.target.value);R(null);}}/></label>
    <button disabled={!version||loading} onClick={run}>验证历史范围</button>
    {error&&<p role="alert">{error}</p>}
    {result&&<><p>{result.review.instrument} · {result.review.start} 至 {result.review.end} · {result.review.version}</p>
      <p>范围结论 {result.review.status} · 执行权限 {String(result.review.backtest_execution_allowed)}</p>
      <p>研究准入复核 · {result.review.research_assessment.status}</p>
      <details><summary>研究依赖详情</summary><pre>{JSON.stringify(result.review.research_assessment,null,2)}</pre></details>
      <table><thead><tr><th>依赖</th><th>状态</th><th>覆盖</th><th>证据</th><th>问题</th></tr></thead><tbody>
        {Object.entries(result.review.dimensions).map(([k,v]:[string,any])=>
          <tr key={k}><td>{k}</td><td>{v.status}</td><td>{String(v.coverage)}</td>
            <td>{v.evidence.join(', ')||'—'}</td><td>{v.issues.join(', ')||'—'}</td></tr>)}
      </tbody></table>
      <h4>公告候选</h4>{result.candidate_notices.map((n:any,i:number)=><p key={i}>
        {n.type} · {n.effective_date||'UNKNOWN'} · CANDIDATE · <a href={n.source} target="_blank" rel="noreferrer">来源</a></p>)}
      {result.comparison&&<details><summary>版本差异</summary><pre>{JSON.stringify(result.comparison,null,2)}</pre></details>}
    </>}
  </section>;
}
