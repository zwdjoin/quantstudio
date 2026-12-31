import React, {useEffect, useState} from 'react';
import {useWorkspaceContext} from './WorkspaceShell';
import { ResearchPageHeader } from './ResearchPageHeader';

type Request=(path:string,body?:unknown,method?:string)=>Promise<any>;
const base='/api/v1/factor-research';
const sample={operation:'define',arguments:{name:'均线偏离',expression:'close / MA(close,3)'}};
const strategy={operation:'strategy',arguments:{name:'均线策略',formula:'MA(C,N)',parameters:{N:5},status:'DRAFT'}};

export function FactorResearchView({request, headerVariant = 'page'}:{request:Request; headerVariant?: 'page' | 'section'}) {
  const workspace=useWorkspaceContext();
  const [input,I]=useState(JSON.stringify(sample,null,2)),[result,R]=useState<any>(null);
  const [heads,H]=useState<any[]>([]),[factors,F]=useState<any[]>([]),[error,E]=useState(''),[busy,B]=useState(false);
  useEffect(()=>{let active=true;Promise.all([request(base+'/strategies'),request(base+'/factors')]).then(([strategies,definitions])=>{if(active){H(strategies.strategies);F(definitions.factors)}}).catch(error=>{if(active)E(String(error))});return()=>{active=false}},[request]);
  async function evaluate(){
    B(true);E('');
    try{R(await request(base+'/evaluate',JSON.parse(input),'POST'))}catch(e){E(String(e))}finally{B(false)}
  }
  async function list(){
    B(true);E('');
    try{const [strategies,definitions]=await Promise.all([request(base+'/strategies'),request(base+'/factors')]);H(strategies.strategies);F(definitions.factors)}catch(e){E(String(e))}finally{B(false)}
  }
  async function open(version:string){
    B(true);E('');
    try{R(await request(base+'/strategies/'+encodeURIComponent(version)));workspace.update({strategy_version:version})}catch(e){E(String(e))}finally{B(false)}
  }
  async function save(){
    B(true);E('');
    try{
      const head=heads.find(h=>h.name===result.name);
      await request(base+'/strategies',{declaration:result,expected_version:head?.version||null},'POST');workspace.update({strategy_version:result.version});
      H((await request(base+'/strategies')).strategies);
    }catch(e){E(String(e))}finally{B(false)}
  }
  async function saveFactor(){
    B(true);E('');
    try{
      const head=factors.find(f=>f.name===result.name);
      await request(base+'/factors',{definition:result,expected_version:head?.version||null},'POST');
      F((await request(base+'/factors')).factors);
    }catch(e){E(String(e))}finally{B(false)}
  }
  async function openFactor(version:string){
    B(true);E('');
    try{R(await request(base+'/factors/'+encodeURIComponent(version)))}catch(e){E(String(e))}finally{B(false)}
  }
  function analyze(){
    const rows=['SYNTHETIC_A','SYNTHETIC_B','SYNTHETIC_C'].flatMap((symbol,symbolIndex)=>[1,2,3,4].map((n)=>{
      const d='2024-01-0'+n;
      return {symbol,trade_date:d,available_at:d+'T08:00:00Z',
        decision_at:d+'T09:00:00Z',fields:Object.fromEntries(result.fields.map((field:string)=>[field,10+n+symbolIndex*(2+n/2)]))};
    }));
    I(JSON.stringify({operation:'analyze',arguments:{definition:result,rows,data_version:'a'.repeat(64),
      as_of:'2024-01-07T00:00:00Z',source_scope:'SYNTHETIC'}},null,2));
  }
  async function computeSyntheticIc(){
    if(!Array.isArray(result?.rows))return;
    const symbols=[...new Set(result.rows.map((row:any)=>row.symbol as string))];
    const outcomes=result.rows.map((row:any)=>{const endDate=new Date(Date.parse(row.trade_date+'T00:00:00Z')+86400000).toISOString().slice(0,10),rank=symbols.indexOf(row.symbol)-1;
      return {symbol:row.symbol,trade_date:row.trade_date,end_date:endDate,available_at:endDate+'T08:00:00Z',return:rank/100,horizon:1};});
    const payload={operation:'outcomes',arguments:{report:result,outcomes,horizon:1}};
    I(JSON.stringify(payload,null,2));B(true);E('');
    try{R(await request(base+'/evaluate',payload,'POST'))}catch(e){E(String(e))}finally{B(false)}
  }
  return <section aria-label="因子研究" className="experimental-market factor-research-workbench">
    {headerVariant === 'page' ? <ResearchPageHeader title="因子与策略研究" description="实验性 API 计算 · 合成分析输入会明确标记 SYNTHETIC；结果不授予研究准入或交易执行权限。因子定义和策略声明通过后端保存为内容校验的不可变版本。" mode="API" version={workspace.value.data_version || undefined} asOf={workspace.value.as_of || undefined} instrumentId={workspace.value.instrument_id || undefined} source="因子研究 API" /> : <div className="factor-research-section-header"><h2>因子与策略研究</h2><p>实验性 API 计算 · 合成分析输入会明确标记 SYNTHETIC；结果不授予研究准入或交易执行权限。</p></div>}
    <button onClick={()=>{I(JSON.stringify(sample,null,2));R(null)}}>因子定义示例</button>
    <button onClick={()=>{I(JSON.stringify(strategy,null,2));R(null)}}>策略定义示例</button>
    <label>研究请求 JSON<textarea rows={12} value={input} onChange={e=>I(e.target.value)}/></label>
    <button disabled={busy} onClick={()=>void evaluate()}>计算或验证定义</button>
    {result?.fields&&result?.version&&<button onClick={analyze}>生成合成因子分析输入</button>}
    {result?.expression&&result?.version&&<button disabled={busy} onClick={()=>void saveFactor()}>保存因子版本</button>}
    {result?.research_eligible===false&&Array.isArray(result.rows)&&<button disabled={busy} onClick={()=>void computeSyntheticIc()}>生成合成前向收益并计算 IC</button>}
    {result?.resolved_formula&&<button disabled={busy} onClick={()=>void save()}>保存策略版本</button>}
    <button disabled={busy} onClick={()=>void list()}>刷新策略目录</button>
    {error&&<p role="alert">{error}</p>}
    {result?.mean_ic!==undefined&&<p role="status">实验性合成 IC · {result.mean_ic===null?'样本不足，无法计算':result.mean_ic} · research_eligible={String(result.research_eligible)} · 不代表真实金融研究验证</p>}
    {result&&<pre>{JSON.stringify(result,null,2)}</pre>}
    {heads.map(h=><p key={h.version}>{h.name} · {h.status} · {h.version.slice(0,12)} <button disabled={busy} onClick={()=>void open(h.version)}>查看版本定义</button></p>)}
    <h3>已保存因子定义</h3>{factors.map(f=><p key={f.version}>{f.name} · {f.version.slice(0,12)} <button disabled={busy} onClick={()=>void openFactor(f.version)}>加载因子版本</button></p>)}
  </section>;
}
