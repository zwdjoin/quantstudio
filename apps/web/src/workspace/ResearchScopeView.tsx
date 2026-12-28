import React, {useEffect, useState} from 'react';
import {ResearchRunPanel} from './ResearchRunPanel';
import {useWorkspaceContext} from './WorkspaceShell';
type Request=(path:string,body?:unknown,method?:string,signal?:AbortSignal)=>Promise<any>;
const base='/api/v1/experimental/research-scopes';
function nextDay(d:string) {const x=new Date(d+'T00:00:00Z');return Number.isNaN(x.valueOf())?'':new Date(x.valueOf()+86400000).toISOString().slice(0,10);}
function inputOf(d:any) {
  return {universe:{kind:d.universe.kind,members:d.universe.members,...(d.universe.index_id?{index_id:d.universe.index_id}:{})},start:d.start,end:d.end,
    markets:d.markets,security_types:d.security_types,frequency:d.frequency,fields:d.fields,
    price_basis:d.price_basis,pit:d.pit,decision_time:d.decision_time||null,data_version:d.data_version,dependencies:d.dependencies};
}
export function ResearchScopeView({request,version,symbol,onEvidence}:{request:Request;version:string;symbol:string;onEvidence:(s:string,v:string)=>void}) {
  const workspace=useWorkspaceContext();
  const [start,S]=useState(()=>workspace.value.date_range?.start||'2025-01-01'),[end,E]=useState(()=>workspace.value.date_range?.end||'2025-12-31');
  const [kind,K]=useState('CUSTOM'),[members,M]=useState(''),[basis,B]=useState('RAW'),[pit,P]=useState(false);
  const [fields,F]=useState('open,high,low,close'),[required,D]=useState(''),[optional,O]=useState('');
  const [mode,T]=useState('ANALYSIS'),[markets,X]=useState('XSHG,XSHE,XBSE'),[types,Y]=useState('EQUITY,ETF,FUND,INDEX,OTHER');
  const [report,R]=useState<any>(null),[snapshot,N]=useState(''),[history,H]=useState<any[]>([]);
  const [enabled,Z]=useState(false),[compare,C]=useState<any>(null),[other,V]=useState(''),[error,Q]=useState(''),[busy,L]=useState(false);
  const [previous,J]=useState(''),[conditional,G]=useState('{}');
  const [membership,U]=useState('');
  const [indexId,I]=useState('');
  const [decisionTime,Utime]=useState('');
  const split=(s:string)=>s.split(',').map(x=>x.trim()).filter(Boolean);
  useEffect(()=>{M(symbol||'');U('');R(null);N('');C(null);J('');},[symbol,version]);
  async function refresh() {
    const data=await request(base+'/snapshots');H(data.snapshots);Z(data.enabled);
  }
  useEffect(()=>{if(version)void refresh().catch(e=>Q(String(e)));},[request,version]);
  function definition() {
    const symbols=members.split(/[\s,]+/).filter(Boolean);
    const entries=membership.trim()?JSON.parse(membership):
      symbols.map(s=>({symbol:s,from:start,until:nextDay(end)}));
    return {universe:{kind,members:entries,...(kind==='HISTORICAL_INDEX'?{index_id:indexId}:{})},
      start,end,markets:split(markets),security_types:split(types),frequency:'DAY',fields:split(fields),
      price_basis:basis,pit,decision_time:decisionTime||null,data_version:version,
      dependencies:{mode,required:split(required),optional:split(optional),conditional:JSON.parse(conditional)}};
  }
  function load(d:any) {
    S(d.start);E(d.end);K(d.universe.kind);M(d.universe.members.map((m:any)=>m.symbol).join(','));
    U(JSON.stringify(d.universe.members,null,2));
    I(d.universe.index_id||'');
    Utime(d.decision_time||'');
    B(d.price_basis);P(d.pit);F(d.fields.join(','));D(d.dependencies.required.join(','));
    O(d.dependencies.optional.join(','));T(d.dependencies.mode||'ANALYSIS');
    G(JSON.stringify(d.dependencies.conditional));X(d.markets.join(','));Y(d.security_types.join(','));
  }
  // Historical memberships retain their original intervals when a saved scope is loaded.
  const [exact,A]=useState<any>(null);
  useEffect(()=>{A(null);},[symbol,version]);
  function changed(){R(null);C(null);N('');J('');A(null);Q('');}
  async function run(persist:boolean,again=false) {
    L(true);Q('');C(null);
    try {
      const d=again&&report?{...inputOf(report.definition),data_version:version}:exact||definition();
      const out=await request(base+'/evaluate',{definition:d,persist,previous:persist?(again?snapshot||previous||null:previous||null):null},'POST');
      R(out.report);N(out.snapshot?.snapshot_id||'');workspace.update({data_version:out.report.definition.data_version,instrument_id:symbol||null,as_of:out.report.definition.decision_time||workspace.value.as_of,date_range:{start:d.start,end:d.end}});if(persist){J(out.snapshot.snapshot_id);workspace.update({research_run_id:out.snapshot.snapshot_id});await refresh();}
    }catch(e){Q(String(e));}finally{L(false);}
  }
  async function open(id:string) {
    if(!id)return;
    L(true);Q('');C(null);
    try {const s=await request(base+'/snapshots/'+id);R(s.report);N(id);J(id);workspace.update({research_run_id:id,data_version:s.report.definition.data_version,instrument_id:s.report.definition.universe.members[0]?.symbol||null,as_of:s.report.definition.decision_time||workspace.value.as_of,date_range:{start:s.report.definition.start,end:s.report.definition.end}});
      load(s.report.definition);A(inputOf(s.report.definition));}
    catch(e){Q(String(e));}finally{L(false);}
  }
  async function loadPool(id:string) {
    if(!id)return;
    L(true);Q('');
    try {
      const s=await request(base+'/snapshots/'+id), pool=s.report.definition.universe;
      K(pool.kind);M(pool.members.map((m:any)=>m.symbol).join(','));
      U(JSON.stringify(pool.members,null,2));I(pool.index_id||'');
      R(null);N('');J('');A(null);C(null);
    }catch(e){Q(String(e));}finally{L(false);}
  }
  const pools=history.filter((s,i)=>history.findIndex(x=>x.universe_version===s.universe_version)===i);
  return <section><h3>研究范围工作台</h3><p>范围评估提供证据结论，回测需另行通过快照和执行定义检查。</p>
    <fieldset disabled={busy} onChange={changed}><legend>研究范围</legend>
      <label>证券池类型 <select value={kind} onChange={e=>K(e.target.value)}>
        {['CUSTOM','CURRENT','HISTORICAL','HISTORICAL_WITH_DELISTED','HISTORICAL_INDEX'].map(v=><option key={v}>{v}</option>)}</select></label>
      {kind==='HISTORICAL_INDEX'&&<label>指数代码 <input value={indexId} onChange={e=>I(e.target.value)}/></label>}
      <label>证券代码 <input value={members} onChange={e=>{M(e.target.value);U('');}} placeholder="sh600000,sz000001"/></label>
      <details><summary>成员有效区间</summary><label>成员区间 JSON（填写后优先）
        <textarea value={membership} onChange={e=>U(e.target.value)}
          placeholder='[{"symbol":"sh600000","from":"2020-01-01","until":"2021-01-01"}]'/></label></details>
      <label>开始日期 <input type="date" value={start} onChange={e=>S(e.target.value)}/></label>
      <label>结束日期 <input type="date" value={end} onChange={e=>E(e.target.value)}/></label>
      <label>市场 <input value={markets} onChange={e=>X(e.target.value)}/></label>
      <label>证券类型 <input value={types} onChange={e=>Y(e.target.value)}/></label>
      <label>行情字段 <input value={fields} onChange={e=>F(e.target.value)}/></label>
      <label>价格口径 <select value={basis} onChange={e=>B(e.target.value)}>{['RAW','FORWARD','BACKWARD'].map(v=><option key={v}>{v}</option>)}</select></label>
      <label><input type="checkbox" checked={pit} onChange={e=>P(e.target.checked)}/> 要求 PIT</label>
      {pit&&<label>每日决策时间（上海） <input type="time" step="1" value={decisionTime}
        onChange={e=>Utime(e.target.value.length===5?e.target.value+':00':e.target.value)}/></label>}
      <label>研究模式 <select value={mode} onChange={e=>T(e.target.value)}><option>ANALYSIS</option><option>BACKTEST</option></select></label>
      <label>必需依赖 <input value={required} onChange={e=>D(e.target.value)}/></label>
      <label>可选依赖 <input value={optional} onChange={e=>O(e.target.value)}/></label>
      <label>条件依赖 JSON <input value={conditional} onChange={e=>G(e.target.value)}/></label>
    </fieldset>
    <label>已保存证券池版本 <select disabled={busy} value="" onChange={e=>void loadPool(e.target.value)}>
      <option value="">选择版本</option>{pools.map(s=><option key={s.universe_version} value={s.snapshot_id}>
        {s.universe_version.slice(0,12)}</option>)}</select></label>
    <p>历史池需独立成员有效期证据。未填写成员区间时，代码使用所选研究区间。区间结束日期不包含当日。</p>
    <button disabled={busy||!version} onClick={()=>run(false)}>评估研究范围</button>
    <button disabled={busy||!version||!enabled} onClick={()=>run(true)}>保存研究快照</button>
    <button disabled={busy||!snapshot||!enabled} onClick={()=>run(true,true)}>使用当前数据版本重新验证并创建快照</button>
    {!enabled&&<p>快照存储未启用，需配置独立私有目录。</p>}
    {error&&<p role="alert">{error}</p>}
    {report&&<><h4>准入结论 {report.status}</h4><p>范围版本 {report.definition.version} · 快照 {snapshot||'未保存'}</p>
      <p>{report.warnings.join(' · ')}</p><details><summary>策略依赖</summary><pre>{JSON.stringify(report.dependencies,null,2)}</pre></details>
      <table><thead><tr><th>证券</th><th>日期</th><th>状态</th><th>证据</th></tr></thead><tbody>
        {report.results.map((r:any,i:number)=><tr key={i}><td>{r.symbol}</td><td>{r.start} – {r.end}</td><td>{r.status}</td>
          <td><button onClick={()=>onEvidence(r.symbol,report.definition.data_version)}>查看证券证据</button>
            <details><summary>依赖覆盖及来源</summary>{Object.entries(r.dimensions).map(([k,v]:[string,any])=>
              <p key={k}>{k} · {v.status} · {v.sources.map((s:any)=>s.source+' / '+s.version).join(', ')||'无已验证来源'}
                {v.evidence.length>0&&' · '+v.evidence.join(', ')}</p>)}</details></td></tr>)}</tbody></table>
      <h4>证据缺口</h4>{report.gaps.map((g:any)=><p key={g.gap_id}>{g.symbol} · {g.start} – {g.end} · {g.dependency} · {g.reason} · {g.needed}
        <br/>建议来源 {g.suggested_source} · {g.state}</p>)}
    </>}
    <h4>快照历史</h4>{history.map(s=><p key={s.snapshot_id}><button onClick={()=>open(s.snapshot_id)}>{s.created_at} · {s.status} · {s.snapshot_id.slice(0,12)}</button></p>)}
    <label>对比快照 <select value={other} onChange={e=>V(e.target.value)}><option value="">选择</option>
      {history.map(s=><option key={s.snapshot_id} value={s.snapshot_id}>{s.snapshot_id.slice(0,12)}</option>)}</select></label>
    <button disabled={!snapshot||!other||busy} onClick={async()=>{try{C(await request(base+'/compare?'+new URLSearchParams({left:other,right:snapshot})));}catch(e){Q(String(e));}}}>比较快照</button>
    {compare&&<pre>{JSON.stringify(compare,null,2)}</pre>}
    <ResearchRunPanel request={request} snapshot={snapshot} status={report?.status||""}/>
  </section>;
}
