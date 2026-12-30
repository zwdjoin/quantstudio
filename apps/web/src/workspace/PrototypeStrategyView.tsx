import React, { useEffect, useState } from 'react';
import { emitPrototypeActivity, mockPrototypeAdapter, type DemoBacktest, type DemoStrategy } from '../services/prototype';
import { BacktestSummary, PageHeader } from '../design-system';

const readHistory = (): DemoBacktest[] => { try { return JSON.parse(localStorage.getItem('qs.demo.backtest.history') || '[]') as DemoBacktest[]; } catch { return []; } };
export function PrototypeStrategyView({ onOpenLegacy, securityContext }: { onOpenLegacy: () => void; securityContext?: { code: string; name: string } | null }) {
  const [strategies, setStrategies] = useState<DemoStrategy[]>([]); const [selectedId, setSelectedId] = useState('S-001');
  const [params, setParams] = useState<Record<string, number>>({ short: 5, long: 20 }); const [risk, setRisk] = useState({ stopLoss: 8, maxPosition: 10 });
  const [code, setCode] = useState(''); const [result, setResult] = useState<DemoBacktest | null>(null); const [progress, setProgress] = useState(0); const [running, setRunning] = useState(false); const [saved, setSaved] = useState<string[]>([]); const [history, setHistory] = useState<DemoBacktest[]>(readHistory);
  useEffect(() => { let active = true; void mockPrototypeAdapter.getStrategies().then(items => { if (active) { setStrategies(items); setCode(items[0].code); setParams(items[0].params); } }); try { setSaved(JSON.parse(localStorage.getItem('qs.demo.saved-strategies') || '[]') as string[]); } catch { setSaved([]); } return () => { active = false; }; }, []);
  const selected = strategies.find(item => item.id === selectedId) || strategies[0];
  function choose(item: DemoStrategy) { setSelectedId(item.id); setParams(item.params); setCode(item.code); setResult(null); }
  async function run() {
    if (!selected || running) return;
    setRunning(true); setProgress(0); setResult(null);
    emitPrototypeActivity('task', `模拟回测已启动：${selected.name}${securityContext ? ` · ${securityContext.code} ${securityContext.name}` : ''} · DEMO`);
    try {
      const finished = await mockPrototypeAdapter.runBacktest(selected, params, setProgress); setResult(finished);
      const nextHistory = [finished, ...history].slice(0, 30); setHistory(nextHistory); localStorage.setItem('qs.demo.backtest.history', JSON.stringify(nextHistory));
      localStorage.setItem('qs.demo.latest-backtest', JSON.stringify({ id: finished.id, strategyId: finished.strategyId, security: securityContext?.code || '', source: finished.source, riskDemo: risk }));
      emitPrototypeActivity('result', `模拟回测完成：${finished.id} · 收益 ${finished.totalReturn.toFixed(2)}% · SYNTHETIC / DEMO`);
    } finally { setRunning(false); }
  }
  function save() { if (!selected) return; const next = [...new Set([...saved, selected.id])]; setSaved(next); localStorage.setItem('qs.demo.saved-strategies', JSON.stringify(next)); emitPrototypeActivity('log', `保存策略：${selected.id} ${selected.name} · DEMO`); }
  const polyline = result?.equity.map((value, index) => `${index * 100 / (result.equity.length - 1)},${100 - value / Math.max(...result.equity) * 90}`).join(' ') || '';
  const drawdownPolyline = result?.drawdown.map((value, index) => `${index * 100 / (result.drawdown.length - 1)},${Math.max(2, Math.min(98, Math.abs(value) / 30 * 100))}`).join(' ') || '';
  return <section className="prototype-strategy">
    <PageHeader title="策略实验室" description={<>SYNTHETIC / DEMO · 模拟回测，不调用真实策略执行器{securityContext ? ` · 上下文 ${securityContext.code} ${securityContext.name}` : ''}</>} actions={<><button onClick={onOpenLegacy}>API 回测页面</button><button onClick={save}>保存策略 · DEMO</button><button className="run-demo" onClick={() => void run()} disabled={running || !selected}>{running ? `模拟运行 ${progress}%` : '▶ 运行模拟回测'}</button></>}/>
    <div className="strategy-layout">
      <aside className="strategy-directory"><h3>策略目录（{strategies.length}）</h3><details open className="strategy-tree"><summary>▾ 策略集合 · DEMO</summary>{['趋势类', '反转类', '低波动类'].map((category, categoryIndex) => <details open key={category} className="strategy-category"><summary>{category}</summary>{strategies.filter((_, index) => index === categoryIndex).map(item => <button key={item.id} className={selectedId === item.id ? 'selected' : ''} onClick={() => choose(item)}><b>{item.id}　{item.name}</b><small>{item.version} · {saved.includes(item.id) ? '已保存' : 'DEMO'}</small></button>)}</details>)}</details><h3>实验历史（{history.length}）</h3>{history.map(item => <button key={item.id} className={result?.id === item.id ? 'selected' : ''} onClick={() => setResult(item)}>{item.id} · 已完成<small>{item.source} · {item.totalReturn.toFixed(2)}%</small></button>)}</aside>
      <main className="strategy-editor">
        <div className="strategy-meta"><label>策略名称<input value={selected?.name || ''} readOnly/></label><label>策略版本<input value={`${selected?.version || ''} · DEMO`} readOnly/></label><label>数据集<select defaultValue="DEMO-日线"><option>DEMO-日线</option><option>DEMO-周线</option></select></label><button onClick={save}>保存</button></div>
        <div className="strategy-workarea">
          <section className="code-editor"><div>策略代码　·　DEMO 编辑区</div><div className="code-editor-body"><pre className="code-line-numbers" aria-hidden="true">{code.split('\n').map((_, index) => index + 1).join('\n')}</pre><textarea aria-label="策略代码编辑器" spellCheck={false} value={code} onChange={event => setCode(event.target.value)}/></div></section>
          <aside className="strategy-signals"><h3>信号分析 · DEMO 规则</h3><article><b>⌁　均线趋势</b><span>MA({params.short}) 与 MA({params.long}) 交叉信号</span><em>{params.short < params.long ? '参数可用' : '短周期需小于长周期'}</em></article><article><b>↗　买入条件</b><span>短期均线上穿长期均线</span><em>策略规则 · DEMO</em></article><article><b>↘　卖出条件</b><span>短期均线下穿长期均线</span><em>策略规则 · DEMO</em></article><article className="risk-card"><b>盾　风险约束</b><label>止损阈值<input aria-label="演示止损阈值" type="number" min="0" max="100" value={risk.stopLoss} onChange={event => setRisk(current => ({ ...current, stopLoss: Number(event.target.value) }))}/> %</label><label>单股仓位上限<input aria-label="演示仓位上限" type="number" min="1" max="100" value={risk.maxPosition} onChange={event => setRisk(current => ({ ...current, maxPosition: Number(event.target.value) }))}/> %</label><small>可交互的 DEMO 参数；当前固定演示结果序列不执行风险计算。</small></article></aside>
          <aside className="strategy-params"><h3>回测配置</h3><label>标的范围<select defaultValue="DEMO 自选篮子"><option>DEMO 自选篮子</option><option>DEMO 全部证券</option></select></label><label>开始日期<input type="date" defaultValue="2024-01-01"/></label><label>结束日期<input type="date" defaultValue="2026-12-18"/></label><label>初始资金（CNY）<input type="number" defaultValue="1000000"/></label><h3>策略参数</h3>{Object.entries(params).map(([key, value]) => <label key={key}>{key}<input aria-label={`策略参数 ${key}`} type="number" value={value} onChange={event => setParams(current => ({ ...current, [key]: Number(event.target.value) }))}/></label>)}</aside>
        </div>
        <div className="strategy-results"><div className="strategy-result-head"><b>{result ? `回测结果：${result.id}` : '模拟回测结果'}</b><span>{result ? `状态 已完成 · ${result.source}` : running ? `任务进度 ${progress}% · DEMO` : '尚未运行 · DEMO'}</span></div>{running && <progress max="100" value={progress}/ >}{result ? <div className="result-grid"><section className="equity-demo"><h3>收益曲线 · DEMO</h3><svg viewBox="0 0 100 100" preserveAspectRatio="none"><polyline points={polyline}/></svg><b>累计收益 +{result.totalReturn.toFixed(2)}%</b><h3>回撤分析 · DEMO</h3><svg className="drawdown-demo" viewBox="0 0 100 100" preserveAspectRatio="none"><polyline points={drawdownPolyline}/></svg></section><section><BacktestSummary title="绩效摘要" columns={2} source={result.source} metrics={[
            {id:'return',label:'累计收益',value:result.totalReturn,unit:'%',decimals:2},
            {id:'drawdown',label:'最大回撤',value:result.maxDrawdown,unit:'%',decimals:2},
          ]}/><h3>实验绩效比较 · DEMO</h3><table className="experiment-comparison"><thead><tr><th>实验</th><th>收益</th><th>回撤</th></tr></thead><tbody>{history.slice(0, 4).map(item => <tr key={item.id}><td><button onClick={() => setResult(item)}>{item.id}</button></td><td>{item.totalReturn.toFixed(2)}%</td><td>{item.maxDrawdown}%</td></tr>)}</tbody></table><h3>成交记录</h3>{result.trades.map((trade, index) => <p key={index}>{trade.date} · {trade.side} · {trade.price} · {trade.quantity} 股</p>)}</section></div> : <div className="strategy-empty">运行模拟回测后查看收益、回撤和成交记录。此结果只用于界面演示。</div>}</div>
      </main>
    </div>
  </section>;
}
