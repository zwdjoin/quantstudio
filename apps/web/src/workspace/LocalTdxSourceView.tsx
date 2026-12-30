import React, {useEffect, useState} from 'react';
import { PageHeader } from '../design-system';
import {Bar, Charts} from './ExperimentalMarketView';

type Asset={symbol:string;name:string|null;asset_type:string};
type Request=(path:string,body?:unknown,method?:string,signal?:AbortSignal)=>Promise<any>;
type Envelope={scope:string;source:string;source_version:string;symbol:string;identity_status:string;
  price_basis:string;semantics:Record<string,string>;hypotheses:Record<string,string>;
  pit_status:string;calendar_status:string;corporate_actions_status:string;quality_status:string;
  standard_allowed:boolean;historical_availability_claimed:boolean;rows:Bar[];quality:any;limitations:string[]};

export function LocalTdxSourceView({request,theme}:{request:Request;theme:string}) {
  const [query,Q]=useState(''),[assets,A]=useState<Asset[]>([]),[total,T]=useState(0);
  const [symbol,S]=useState(''),[data,D]=useState<Envelope|null>(null),[error,E]=useState('');
  const [start,Start]=useState(''),[end,End]=useState(''),[applied,Applied]=useState({start:'',end:''});
  const [averages,Average]=useState(true),[busy,Busy]=useState(false),[retry,Retry]=useState(0);
  const [formula,Formula]=useState('MA(C,20)'),[cash,Cash]=useState('100000'),[quantity,Quantity]=useState('100');
  const [commission,Commission]=useState('5'),[slippage,Slippage]=useState('0');
  const [buyFee,BuyFee]=useState('0'),[sellFee,SellFee]=useState('0');
  const [priceDivisor,PriceDivisor]=useState('100'),[volumeMultiplier,VolumeMultiplier]=useState('1');
  const [turnoverMultiplier,TurnoverMultiplier]=useState('1'),[backtest,Backtest]=useState<any>(null);
  const [backtestBusy,BacktestBusy]=useState(false);

  useEffect(()=>{
    const c=new AbortController();
    const timer=window.setTimeout(()=>{
      request('/api/v1/local-tdx/assets?'+new URLSearchParams({q:query,limit:'100',offset:'0'}),undefined,undefined,c.signal)
        .then(result=>{if(c.signal.aborted)return;A(result.items);T(result.total);S(old=>result.items.some((item:Asset)=>item.symbol===old)?old:result.items[0]?.symbol||'');E('')})
        .catch(reason=>{if(!c.signal.aborted){A([]);T(0);E('本地 TDX 源目录不可用：'+String(reason))}});
    },180);
    return ()=>{window.clearTimeout(timer);c.abort()};
  },[request,query,retry]);

  useEffect(()=>{
    D(null);if(!symbol)return;
    const c=new AbortController();Busy(true);E('');
    const params=new URLSearchParams({symbol});if(applied.start)params.set('start',applied.start);if(applied.end)params.set('end',applied.end);
    request('/api/v1/local-tdx/bars?'+params,undefined,undefined,c.signal)
      .then(result=>{if(c.signal.aborted)return;if(result.scope!=='LOCAL_REAL'||result.standard_allowed||result.historical_availability_claimed)throw Error('本地数据准入边界不匹配');D(result);Busy(false)})
      .catch(reason=>{if(!c.signal.aborted){D(null);E('本地行情读取失败：'+String(reason));Busy(false)}});
    return ()=>c.abort();
  },[request,symbol,applied]);

  async function runResearchCandidate() {
    if(!data||!data.rows.length)return;
    BacktestBusy(true);Backtest(null);E('');
    try {
      const result=await request('/api/v1/local-tdx/research-backtest',{
        symbol:data.symbol,source_version:data.source_version,
        start:applied.start||data.rows[0].trade_date,end:applied.end||data.rows[data.rows.length-1].trade_date,
        formula,initial_cash:cash,quantity:Number(quantity),commission_per_fill:commission,
        slippage_bps:slippage,buy_fee_bps:buyFee,sell_fee_bps:sellFee,
        price_divisor:priceDivisor,volume_multiplier:volumeMultiplier,turnover_multiplier:turnoverMultiplier,
      },'POST');
      if(result.status!=='RESEARCH_CANDIDATE_ONLY'||result.strict_pit_allowed||result.standard_allowed)throw Error('回测准入边界不匹配');
      Backtest(result);
    } catch(reason) { E('候选回测未完成：'+String(reason)); }
    finally { BacktestBusy(false); }
  }

  return <section className="experimental-market" style={{padding:20,overflow:'auto',minHeight:420}}>
    <PageHeader
      title="本地通达信源文件"
      eyebrow="LOCAL REAL · NON-PIT · 原始文件只读"
      description="按当前本地源目录直接查看候选日线。证券名称和资产类型未知；单位、复权、日历、公司行为及历史可用时间未验证。"
    />
    <div className="toolbar">
      <input aria-label="本地 TDX 代码搜索" placeholder="代码搜索" value={query} onChange={event=>Q(event.target.value)}/>
      <select aria-label="本地 TDX 证券代码" value={symbol} onChange={event=>S(event.target.value)}>
        {assets.map(item=><option key={item.symbol} value={item.symbol}>{item.symbol} · 类型未知</option>)}
      </select>
      <span>搜索结果 {total}</span>
      <label>起始 <input aria-label="本地 TDX 起始日期" type="date" value={start} onChange={event=>Start(event.target.value)}/></label>
      <label>结束 <input aria-label="本地 TDX 结束日期" type="date" value={end} onChange={event=>End(event.target.value)}/></label>
      <button disabled={!symbol} onClick={()=>Applied({start,end})}>加载源文件</button>
      <label><input type="checkbox" aria-label="本地 TDX 移动平均线显示" checked={averages} onChange={event=>Average(event.target.checked)}/> MA5 / MA10 / MA20</label>
    </div>
    {error&&<p role="alert">{error} <button onClick={()=>Retry(value=>value+1)}>重试</button></p>}
    {busy&&<p>只读解析中</p>}
    {data&&<>
      <dl>
        <dt>源代码</dt><dd>{data.symbol} · security identity {data.identity_status}</dd>
        <dt>文件版本</dt><dd>{data.source_version}</dd>
        <dt>质量</dt><dd>{data.quality_status} · 输入 {data.quality.input_records} · 候选 {data.quality.candidate_records} · 隔离 {data.quality.rejected_records}</dd>
        <dt>价格口径</dt><dd>{data.price_basis} · divisor {data.hypotheses.price_divisor}</dd>
        <dt>成交量</dt><dd>{data.semantics.volume}</dd>
        <dt>成交额</dt><dd>{data.semantics.turnover}</dd>
        <dt>PIT / 日历 / 公司行为</dt><dd>{data.pit_status} / {data.calendar_status} / {data.corporate_actions_status}</dd>
      </dl>
      <p>MA 仅基于结束日期及之前观察到的日线；目录缺失日期不解释为停牌。此页不生成 Standard 或 PIT 数据。</p>
      {data.rows.length? <Charts rows={data.rows} theme={theme} averages={averages}/> : <p>该范围无可读取候选日线。</p>}
      <details><summary>质量异常与限制</summary><pre style={{whiteSpace:'pre-wrap'}}>{JSON.stringify({quality:data.quality,limitations:data.limitations},null,2)}</pre></details>
      <details>
        <summary>限定范围候选研究回测（非 PIT）</summary>
        <p>公式只看观察到的收盘价；信号在收盘生成，下一条观察到的日线开盘模拟成交。日期缺口、真实交易规则、公司行为、历史修订和幸存者偏差仍未知。以下费用与单位缩放是显式研究假设，不是已验证市场口径。</p>
        <div className="toolbar">
          <label>公式 <input aria-label="本地候选回测公式" value={formula} onChange={event=>Formula(event.target.value)}/></label>
          <label>初始资金 <input aria-label="本地候选回测初始资金" value={cash} onChange={event=>Cash(event.target.value)}/></label>
          <label>数量 <input aria-label="本地候选回测数量" value={quantity} onChange={event=>Quantity(event.target.value)}/></label>
          <label>单次费用 <input aria-label="本地候选回测单次费用" value={commission} onChange={event=>Commission(event.target.value)}/></label>
          <label>滑点 bp <input aria-label="本地候选回测滑点" value={slippage} onChange={event=>Slippage(event.target.value)}/></label>
          <label>买入费率 bp <input aria-label="本地候选回测买入费率" value={buyFee} onChange={event=>BuyFee(event.target.value)}/></label>
          <label>卖出费率 bp <input aria-label="本地候选回测卖出费率" value={sellFee} onChange={event=>SellFee(event.target.value)}/></label>
          <label>价格除数 <input aria-label="本地候选回测价格除数" value={priceDivisor} onChange={event=>PriceDivisor(event.target.value)}/></label>
          <label>量乘数 <input aria-label="本地候选回测量乘数" value={volumeMultiplier} onChange={event=>VolumeMultiplier(event.target.value)}/></label>
          <label>额乘数 <input aria-label="本地候选回测额乘数" value={turnoverMultiplier} onChange={event=>TurnoverMultiplier(event.target.value)}/></label>
          <button disabled={backtestBusy||!data.rows.length} onClick={()=>void runResearchCandidate()}>{backtestBusy?'回测中':'运行候选回测'}</button>
        </div>
        {backtest&&<><p>{backtest.status} · {backtest.symbol} · {backtest.range.start} ~ {backtest.range.end} · PIT {backtest.source_context.pit_status} · Standard {backtest.standard_allowed?'允许':'关闭'}</p>
          <p>数据版本 {backtest.source_version} · 成交 {backtest.result.fills.length} 笔 · 现金 {backtest.result.cash} · 期末权益 {backtest.result.equity??'未知'}</p>
          <details><summary>回测订单、成交和风险披露</summary><pre style={{whiteSpace:'pre-wrap'}}>{JSON.stringify({assumptions:backtest.assumptions,orders:backtest.result.orders,fills:backtest.result.fills,equity_curve:backtest.result.equity_curve,limitations:backtest.result.limitations},null,2)}</pre></details></>}
      </details>
    </>}
  </section>;
}
