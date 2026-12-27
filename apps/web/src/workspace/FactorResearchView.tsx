import React, {useState} from 'react';

type Request=(path:string,body?:unknown,method?:string)=>Promise<any>;
const base='/api/v1/factor-research';
const sample={operation:'define',arguments:{name:'均线偏离',expression:'close / MA(close,3)'}};
const strategy={operation:'strategy',arguments:{name:'均线策略',formula:'MA(C,N)',parameters:{N:5},status:'DRAFT'}};

export function FactorResearchView({request}:{request:Request}) {
  const [input,I]=useState(JSON.stringify(sample,null,2)),[result,R]=useState<any>(null);
  const [heads,H]=useState<any[]>([]),[error,E]=useState(''),[busy,B]=useState(false);
  async function evaluate(){
    B(true);E('');
    try{R(await request(base+'/evaluate',JSON.parse(input),'POST'))}catch(e){E(String(e))}finally{B(false)}
  }
  async function list(){
    B(true);E('');
    try{H((await request(base+'/strategies')).strategies)}catch(e){E(String(e))}finally{B(false)}
  }
  async function open(version:string){
    B(true);E('');
    try{R(await request(base+'/strategies/'+encodeURIComponent(version)))}catch(e){E(String(e))}finally{B(false)}
  }
  async function save(){
    B(true);E('');
    try{
      const head=heads.find(h=>h.name===result.name);
      await request(base+'/strategies',{declaration:result,expected_version:head?.version||null},'POST');
      H((await request(base+'/strategies')).strategies);
    }catch(e){E(String(e))}finally{B(false)}
  }
  function analyze(){
    const rows=[1,2,3,4].map((n)=>{
      const d='2024-01-0'+n;
      return {symbol:'SYNTHETIC_A',trade_date:d,available_at:d+'T08:00:00Z',
        decision_at:d+'T09:00:00Z',fields:Object.fromEntries(result.fields.map((field:string)=>[field,10+n]))};
    });
    I(JSON.stringify({operation:'analyze',arguments:{definition:result,rows,data_version:'a'.repeat(64),
      as_of:'2024-01-05T00:00:00Z',source_scope:'SYNTHETIC'}},null,2));
  }
  return <section aria-label="因子研究" className="experimental-market">
    <h2>因子与策略研究</h2><p>实验性 API 计算 · 合成分析输入会明确标记 SYNTHETIC；结果不授予研究准入或交易执行权限。</p>
    <button onClick={()=>{I(JSON.stringify(sample,null,2));R(null)}}>因子定义示例</button>
    <button onClick={()=>{I(JSON.stringify(strategy,null,2));R(null)}}>策略定义示例</button>
    <label>研究请求 JSON<textarea rows={12} value={input} onChange={e=>I(e.target.value)}/></label>
    <button disabled={busy} onClick={()=>void evaluate()}>计算或验证定义</button>
    {result?.fields&&result?.version&&<button onClick={analyze}>生成合成因子分析输入</button>}
    {result?.resolved_formula&&<button disabled={busy} onClick={()=>void save()}>保存策略版本</button>}
    <button disabled={busy} onClick={()=>void list()}>刷新策略目录</button>
    {error&&<p role="alert">{error}</p>}
    {result&&<pre>{JSON.stringify(result,null,2)}</pre>}
    {heads.map(h=><p key={h.version}>{h.name} · {h.status} · {h.version.slice(0,12)} <button disabled={busy} onClick={()=>void open(h.version)}>查看版本定义</button></p>)}
  </section>;
}
