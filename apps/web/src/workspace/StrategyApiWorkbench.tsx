import React, { useEffect, useRef, useState } from 'react';
import type { StrategyService, BacktestRun, BacktestSummary, LedgerAudit } from '../services/strategy';
import {useWorkspaceContext} from './WorkspaceShell';
import { BacktestSummary as BacktestSummaryView, DataTable, PageHeader } from '../design-system';

export function StrategyApiWorkbench({ service, version, asOf, instrumentId, onOpenQc }: { service: StrategyService; version: string; asOf: string; instrumentId?: string; onOpenQc?: (instrumentId:string,version:string,asOf:string)=>void }) {
  const workspace=useWorkspaceContext();
  const [definition, setDefinition] = useState({ version:version||workspace.value.data_version||'', instrumentId: instrumentId || workspace.value.instrument_id || '', start: workspace.value.date_range?.start||'2024-01-02', end: workspace.value.date_range?.end||'2024-01-08', asOf:asOf||workspace.value.as_of||'', formula: 'MA(C,2)', initialCash: '1000', quantity: 10, commissionPerFill: '1' });
  const [name, setName] = useState('日线研究回测');
  const [runs, setRuns] = useState<BacktestSummary[]>([]);
  const [run, setRun] = useState<BacktestRun | null>(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState('');
  const [ledgerAudit, LedgerAuditState] = useState<LedgerAudit|null>(null);
  const lock = useRef(false);
  async function refresh() { setRuns(await service.list()); }
  useEffect(() => { let active = true; const controller = new AbortController(); service.list(controller.signal).then(items => { if (active) setRuns(items); }).catch(e => { if (active) setError(String(e)); }); return () => { active = false; controller.abort(); }; }, [service]);
  async function action(fn: () => Promise<void>) {
    if (lock.current) return;
    lock.current = true; setBusy(true); setError(''); setNotice('');
    try { await fn(); } catch (e) { setError(e instanceof Error ? e.message : String(e)); }
    finally { lock.current = false; setBusy(false); }
  }
  async function select(id: string) {
    if (!id) { setRun(null);workspace.update({backtest_run_id:null}); return; }
    await action(async () => {
      const item = await service.get(id); const d = item.definition;
      setRun(item);workspace.update({backtest_run_id:item.id,data_version:String(d.version),as_of:String(d.as_of),instrument_id:String(d.instrument_id),date_range:{start:String(d.start),end:String(d.end)}}); LedgerAuditState(null); setName(item.name);
      setDefinition({ version: String(d.version), instrumentId: String(d.instrument_id), start: String(d.start), end: String(d.end), asOf: String(d.as_of), formula: String(d.formula), initialCash: String(d.initial_cash), quantity: Number(d.quantity), commissionPerFill: String(d.commission_per_fill) });
    });
  }
  const field = (key: 'version'|'instrumentId'|'start'|'end'|'asOf'|'formula'|'initialCash'|'commissionPerFill', label: string, type = 'text') =>
    <label>{label}<input aria-label={label} type={type} value={definition[key]} onChange={e => setDefinition(d => ({ ...d, [key]: e.target.value }))}/></label>;
  const curve = run?.result.equity_curve || [];
  const values = curve.map(p => p.equity === null ? null : Number(p.equity));
  const known = values.filter((v): v is number => v !== null && Number.isFinite(v));
  const completeEquity = curve.length > 0 && known.length === curve.length && known[0] > 0;
  const totalReturn = completeEquity ? (known.at(-1)! / known[0] - 1) * 100 : null;
  let peak = -Infinity, maxDrawdown = 0;
  for (const value of known) { peak = Math.max(peak, value); if (peak > 0) maxDrawdown = Math.min(maxDrawdown, (value / peak - 1) * 100); }
  const min = Math.min(...known), max = Math.max(...known);
  const points = values.map((v, i) => v === null ? '' : `${i * 100 / Math.max(1, values.length - 1)},${95 - (v - min) * 90 / Math.max(1, max - min)}`).filter(Boolean).join(' ');
  return <section className="prototype-strategy">
    <PageHeader title="策略实验室" description="API · 合成日线研究回测 · 单标的 / 原始价格" actions={<><button disabled={!definition.instrumentId||!definition.version||!onOpenQc} onClick={()=>onOpenQc?.(definition.instrumentId,definition.version,definition.asOf)}>在 QC 查看此证券版本</button>
      <button disabled={busy || !definition.version || !definition.instrumentId} onClick={() => void action(async () => { const saved=await service.run(name, definition);setRun(saved);workspace.update({backtest_run_id:saved.id,data_version:String(saved.definition.version),as_of:String(saved.definition.as_of),instrument_id:String(saved.definition.instrument_id),date_range:{start:String(saved.definition.start),end:String(saved.definition.end)}});LedgerAuditState(null); await refresh(); setNotice('同步运行完成'); })}>运行日线回测</button>
      <button disabled={busy || !run} onClick={() => void action(async () => { if (!run) return; const r = await service.replay(run.id); setRun(r.replay);workspace.update({backtest_run_id:r.replay.id}); await refresh(); setNotice(r.matches_original ? '复现完成，账本结果一致' : '复现结果与原运行不同'); })}>复现回测</button><button disabled={busy||!run} onClick={()=>void action(async()=>{if(!run)return;LedgerAuditState(await service.auditLedger(run.id));})}>独立核对账本</button></>}/>
    <div className="strategy-layout">
      <aside className="strategy-directory"><h3>回测历史</h3><button onClick={() => setRun(null)}>新建运行</button>{runs.map(r => <button key={r.id} onClick={() => void select(r.id)}>{r.name}<small>{r.started_at} · {r.status}</small></button>)}</aside>
      <main className="strategy-editor">
        <div className="strategy-meta"><label>运行名称<input value={name} onChange={e => setName(e.target.value)}/></label>{field('version','数据版本')}</div>
        <div className="strategy-workarea">
          <section className="code-editor"><div>受限公式 · 收盘与公式比较</div><textarea aria-label="回测公式" value={definition.formula} onChange={e => setDefinition(d => ({ ...d, formula: e.target.value }))}/></section>
          <aside className="strategy-signals"><h3>执行规则</h3><article>收盘高于公式时产生买入信号</article><article>收盘低于公式时产生卖出信号</article><article>下一交易日开盘成交。固定数量和手续费。</article><article>滑点、公司行为和风控参数尚不支持</article></aside>
          <aside className="strategy-params"><h3>回测配置</h3>{field('instrumentId','回测标的')}{field('start','开始日期','date')}{field('end','结束日期','date')}{field('asOf','PIT 时点')}{field('initialCash','初始现金')}{field('commissionPerFill','单次手续费')}<label>固定股数<input type="number" min="1" value={definition.quantity} onChange={e => setDefinition(d => ({ ...d, quantity: Number(e.target.value) }))}/></label></aside>
        </div>
        {error && <p role="alert">{error}</p>}{notice && <p role="status">{notice}</p>}{ledgerAudit&&<details open aria-label="独立账本核对"><summary>独立账本核对 · {ledgerAudit.status}</summary><p>运行 {ledgerAudit.run_id} · {ledgerAudit.instrument_id} · {ledgerAudit.version} · PIT {ledgerAudit.as_of}</p>{ledgerAudit.reason&&<p>{ledgerAudit.reason}</p>}<p>{ledgerAudit.sessions??'—'} 个交易日 · {ledgerAudit.fills??'—'} 笔成交</p>{ledgerAudit.issues?.map((issue,index)=><p key={index}>{issue.code} · {issue.date||'运行级'}</p>)}<ul>{ledgerAudit.limitations.map((item,index)=><li key={index}>{item}</li>)}</ul></details>}
        <div className="strategy-results"><h3>回测结果</h3>{run ? <>
          <p>{run.status} · {run.result.source} · {run.result.license} · {run.result.quality_status}</p>
          <p>期末权益 {run.result.equity ?? '未知'} CNY · 现金 {run.result.cash} · 持仓 {run.result.position}</p>
          <BacktestSummaryView title="回测区间统计" columns={2} source={`${run.result.source} · ${completeEquity ? '完整权益序列' : '权益估值不完整'}`} metrics={[
            {id:'return',label:'区间收益',value:totalReturn,unit:'%',decimals:2,description:completeEquity?'按首末已知权益计算':'未知估值，无法计算'},
            {id:'drawdown',label:'区间最大回撤',value:completeEquity?maxDrawdown:null,unit:'%',decimals:2,description:completeEquity?'按逐日权益峰值计算':'未知估值，无法计算'},
          ]}/>
          <section className="equity-demo"><h3>权益曲线</h3><svg viewBox="0 0 100 100" preserveAspectRatio="none"><polyline points={points}/></svg></section>
          <h3>成交记录</h3><DataTable ariaLabel="回测成交记录" data={run.result.fills} columns={[
            {accessorKey:'fill_date',header:'日期'},
            {accessorKey:'side',header:'方向'},
            {accessorKey:'price',header:'价格'},
            {accessorKey:'quantity',header:'数量'},
            {accessorKey:'commission',header:'手续费'},
          ]}/>
          <p>{run.result.limitations.join(' · ')}</p>
        </> : <p>尚无回测结果。编辑当前参数后可提交到现有 API 回测引擎；已保存的回测快照列在左侧历史中。</p>}</div>
      </main>
    </div>
  </section>;
}
