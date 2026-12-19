import React, {useEffect, useState} from 'react'

type Props = {
  request: (path:string, body?:unknown)=>Promise<any>
  version:string
  dates:string[]
  focus:(id:string)=>void
}
type Match = {instrument_id:string, close:number, ma:number}

export function Research({request,version,dates,focus}:Props) {
  const [date,setDate] = useState(dates[dates.length-3])
  const [window,setWindow] = useState(3)
  const [matches,setMatches] = useState<Match[]>()
  const [runs,setRuns] = useState<string[]>([])
  const [record,setRecord] = useState<any>()
  const [busy,setBusy] = useState(false)
  const [error,setError] = useState('')
  const [quantity,qty] = useState(10)
  const [initial_cash,cash] = useState(1000)
  const [fee_bps,fee] = useState(10)
  const params = {date,window,version}
  useEffect(()=>{
    request('/runs').then(setRuns).catch(e=>setError(String(e)))
  },[version])
  async function action(fn:()=>Promise<void>) {
    setBusy(true)
    setError('')
    try {await fn()} catch(e){setError(String(e))} finally {setBusy(false)}
  }
  const result = record?.result
  return <section style={{background:'#eef5f6',padding:16,borderRadius:10,maxWidth:1100}}>
    <h2 style={{marginTop:0}}>日线选股与回测</h2>
    <p>合成样本 SYN00000–00002 · 按当日可见原始收盘价选股。窗口内缺价、停牌或未上市均排除。次日开盘买入，持有至样本末日。</p>
    <fieldset disabled={busy} style={{border:0,padding:0,lineHeight:2.4}}>
      <label>信号日 <select value={date} onChange={e=>{setDate(e.target.value);setMatches(undefined)}}>
        {dates.slice(0,-1).map(d=><option key={d}>{d}</option>)}</select></label>
      <label> 均线周期 <select value={window} onChange={e=>{setWindow(+e.target.value);setMatches(undefined)}}>
        {dates.slice(2).map((_,i)=><option key={i}>{i+2}</option>)}</select></label>
      <button onClick={()=>action(async()=>setMatches((await request('/screen',params)).matches))}>筛出收盘价高于均线的标的</button>
      <br/>
      {([['本金（元）',initial_cash,cash],['股数',quantity,qty],['费率（基点）',fee_bps,fee]] as const)
        .map(([label,n,set])=><label key={label}>{label} <input type="number" style={{width:90}} value={n} onChange={e=>set(+e.target.value)}/> </label>)}
      {matches?.length===0 && <div>没有满足条件的标的</div>}
      {matches?.map(m=><div key={m.instrument_id}>
        <button onClick={()=>focus(m.instrument_id)}>{m.instrument_id} 查看日K</button>
        <span> 收盘 {m.close} · MA{window} {m.ma.toFixed(3)} </span>
        <button onClick={()=>action(async()=>{
          const r=await request('/research',{...params,instrument_id:m.instrument_id,quantity,initial_cash,fee_bps})
          setRecord(r)
          setRuns(old=>[r.run_id,...old])
        })}>回测并保存 {m.instrument_id}</button>
      </div>)}
      <div>历史实验 <select aria-label="历史实验" value={record?.run_id||''} onChange={e=>{
        const id=e.target.value
        if(id) void action(async()=>setRecord(await request('/runs/'+id)))
        else setRecord(undefined)
      }}><option value="">选择已保存记录</option>{runs.map(id=><option key={id}>{id}</option>)}</select></div>
    </fieldset>
    {error && <p role="alert">{error} · 请检查输入及数据版本</p>}
    {result && <div id="saved">
      数据版本 {result.manifest.version} · {result.config.signals[0]?.instrument_id} {result.selection?.date}
      {result.curve.some((c:any)=>c.stale_prices.length>0) &&
        <p role="alert">估值受限 · 缺价、停牌或退市持仓沿用最近可用价格，净值仅供参考，未模拟退市清算。</p>}
      <h3>期末净值 {result.final_nav} 元　收益率 {(+result.return*100).toFixed(2)}%　最大回撤 {(+result.max_drawdown*100).toFixed(2)}%</h3>
      {result.fills.map((f:any,i:number)=><div key={i}>{f.signal_date} 信号 → {f.date} 成交 {f.quantity} 股 × {f.price} 元 · 费用 {f.fee} 元</div>)}
      {result.rejects.map((r:any,i:number)=><div key={i}>拒单 {r.reason}</div>)}
      <details><summary>查看条件、逐日账本及版本信息</summary><pre style={{overflow:'auto'}}>{JSON.stringify(result,null,2)}</pre></details>
    </div>}
  </section>
}
