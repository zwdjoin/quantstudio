import React, { useEffect, useState } from 'react';
import type { DataCalendar, DataManagementService, DataVersion } from '../services/dataManagement';
import type { QCService, QualityEvidence, QualityReport } from '../services/qc';
import {useWorkspaceContext} from './WorkspaceShell';
import { WorkspacePageHeader } from './WorkspacePageHeader';

function shiftDate(value:string,days:number){const date=new Date(`${value}T00:00:00Z`);date.setUTCDate(date.getUTCDate()+days);return date.toISOString().slice(0,10)}

export function DataApiWorkspace({ data, qc, mode, onImport, initialInstrumentId, initialVersion, initialAsOf }: { data: DataManagementService; qc: QCService; mode: 'data'|'qc'; onImport: () => void; initialInstrumentId?: string; initialVersion?: string; initialAsOf?: string }) {
  const workspace=useWorkspaceContext();
  const [versions, setVersions] = useState<DataVersion[]>([]);
  const [selected, select] = useState('');
  const [evidence, setEvidence] = useState<QualityEvidence|null>(null);
  const [calendars, setCalendars] = useState<DataCalendar[]>([]);
  const [calendarKey, setCalendarKey] = useState('');
  const [instrumentId, setInstrumentId] = useState(initialInstrumentId||workspace.value.instrument_id||'INS_SYN_00000');
  const initialDate=(initialAsOf||workspace.value.as_of||'2024-01-10T00:00:00Z').slice(0,10);
  const [start, setStart] = useState(()=>shiftDate(initialDate,-2));
  const [end, setEnd] = useState(initialDate);
  const [asOf, setAsOf] = useState(initialAsOf||workspace.value.as_of||'2024-01-10T00:00:00Z');
  const [report, setReport] = useState<QualityReport|null>(null);
  const [history, setHistory] = useState<Array<{id:string;checked_at:string}>>([]);
  const [error, fail] = useState('');
  const [loading, load] = useState(true);
  const [attempt, retry] = useState(0);
  const keyOfCalendar=(item:DataCalendar)=>`${item.calendar_id}::${item.version}`;
  useEffect(() => {
    const controller = new AbortController(); load(true); fail('');
    Promise.all([data.versions(controller.signal), data.calendars(controller.signal)]).then(([items, calendarItems]) => { if (!controller.signal.aborted) { setVersions(items); const preferredVersion=initialVersion||workspace.value.data_version;select(items.find(item=>item.version===preferredVersion)?.version || items[0]?.version || ''); setEvidence(null); setCalendars(calendarItems); const preferred=calendarItems.find(item=>item.asset_type==='equity')||calendarItems[0]; setCalendarKey(preferred?keyOfCalendar(preferred):''); } })
      .catch(e => { if (!controller.signal.aborted) fail(String(e)); })
      .finally(() => { if (!controller.signal.aborted) load(false); });
    return () => controller.abort();
  }, [data, attempt, initialVersion, workspace.value.data_version]);
  useEffect(()=>{const value=initialInstrumentId||workspace.value.instrument_id;if(value)setInstrumentId(value);},[initialInstrumentId,workspace.value.instrument_id]);
  useEffect(()=>{const value=initialAsOf||workspace.value.as_of;if(value){setAsOf(value);const date=value.slice(0,10);setStart(shiftDate(date,-2));setEnd(date);}},[initialAsOf,workspace.value.as_of]);
  useEffect(() => {
    if (mode !== 'qc' || !selected) { setHistory([]); return; }
    const controller = new AbortController();
    fail('');
    qc.list(selected, controller.signal).then(items => { if (!controller.signal.aborted) setHistory(items); })
      .catch(e => { if (!controller.signal.aborted) fail(String(e)); });
    return () => controller.abort();
  }, [mode, selected, qc, attempt]);
  const current = versions.find(v => v.version === selected);
  async function inspect() {
    load(true); fail(''); setEvidence(null);
    try { setEvidence(await qc.inspect(selected)); } catch (e) { fail(String(e)); } finally { load(false); }
  }
  async function runQuality() {
    const calendar=calendars.find(item=>keyOfCalendar(item)===calendarKey);
    if(!current||!calendar)return;
    load(true);fail('');setReport(null);
    try { const result=await qc.run({version:current.version,calendar_id:calendar.calendar_id,calendar_version:calendar.version,instrument_id:instrumentId,start,end,as_of:asOf});workspace.update({data_version:current.version,instrument_id:instrumentId,as_of:asOf,date_range:{start,end}});setReport(result);setHistory(await qc.list(current.version)); }
    catch(e){fail(String(e));}
    finally{load(false);}
  }
  async function openReport(id:string) { load(true);fail('');try{setReport(await qc.get(id));}catch(e){fail(String(e));}finally{load(false);} }
  return <section className={mode === 'qc' ? 'prototype-qc' : 'prototype-data'}>
    <WorkspacePageHeader
      title={mode === 'qc' ? 'QC 验证中心' : '数据中心'}
      description={mode === 'qc' ? '按明确的数据版本、证券有效日期和 PIT 时点执行合成数据质量检查。' : '管理已登记的合成数据版本与交易日历；导入前仍需经过独立预览和确认。'}
      mode="API"
      source="合成验证数据 · project-test-only"
      version={selected || undefined}
      asOf={asOf}
      instrumentId={instrumentId}
      actions={<><button onClick={onImport}>{mode === 'data' ? '导入预览' : '文件质量校验'}</button><button disabled={loading} onClick={() => retry(n => n + 1)}>刷新版本</button></>}
    />
    {loading && <p role="status">加载中…</p>}
    {error && <p role="alert">{error} <button onClick={() => retry(n => n + 1)}>重试</button></p>}
    {!loading && !error && !versions.length && <p>暂无可用版本</p>}
    <div className="qc-layout"><aside><h3>数据版本</h3>{versions.map(v => <button key={v.version} className={selected === v.version ? 'selected' : ''} onClick={() => { select(v.version);workspace.update({data_version:v.version}); setEvidence(null); }}>{v.version}<small>{v.quality_status}</small></button>)}</aside>
      <section className="qc-detail"><h3>版本详情</h3>{current && <><p>{current.version}</p><p>来源 {current.source} · 许可 {current.license}</p><p>质量 {current.quality_status} · SYNTHETIC</p>
        {mode === 'qc' && <><button disabled={loading} onClick={() => void inspect()}>读取版本质量元数据</button>{evidence && <details open><summary>版本元数据证据</summary><pre>{JSON.stringify(evidence, null, 2)}</pre></details>}
          <h3>日历质量检查 · 合成验证</h3><p>报告只核查当前合成 Center 版本和已登记日历，未通过或无法判定的状态会原样显示，不构成真实数据准入。</p>
          {!calendars.length&&<p>无可用日历版本，无法执行检查。</p>}
          {!!calendars.length&&<form onSubmit={event=>{event.preventDefault();void runQuality()}}>
            <label>交易日历<select aria-label="交易日历" value={calendarKey} onChange={event=>setCalendarKey(event.target.value)}>{calendars.map(item=><option key={keyOfCalendar(item)} value={keyOfCalendar(item)}>{item.market} · {item.asset_type} · {item.version} · {item.evidence_status}</option>)}</select></label>
            <label>证券标识<input aria-label="质量检查证券标识" required value={instrumentId} onChange={event=>setInstrumentId(event.target.value)}/></label>
            <label>开始日期<input aria-label="质量检查开始日期" type="date" required value={start} onChange={event=>setStart(event.target.value)}/></label>
            <label>结束日期<input aria-label="质量检查结束日期" type="date" required value={end} onChange={event=>setEnd(event.target.value)}/></label>
            <label>查询时点<input aria-label="质量检查查询时点" required value={asOf} onChange={event=>setAsOf(event.target.value)}/></label>
            <button disabled={loading||!current}>生成质量报告</button>
          </form>}
          {report&&<section aria-label="日历质量报告"><b>{report.classification} · {report.dataset_version} · 日历 {report.calendar_version}</b><p>日历状态 {report.calendar_status} · 覆盖 {report.coverage??'无法判定'} · 预期 {report.expected} / 实际 {report.present}</p><p>缺失 {report.issue_counts?.MISSING_TRADING_DAY||0} · 待更新 {report.not_updated_days} · 无法判定 {report.undetermined_days} · 检查时间 {report.checked_at}</p><details><summary>规则报告详情</summary><pre>{JSON.stringify(report,null,2)}</pre></details></section>}
          {!!history.length&&<section aria-label="质量报告历史"><h4>质量报告历史</h4>{history.map(item=><button key={item.id} onClick={()=>void openReport(item.id)}>{item.checked_at} · {item.id.slice(0,12)}</button>)}</section>}
        </>}
      </>}</section>
    </div>
    {mode === 'data' && <p>版本清单不提供更新时间或完整覆盖范围。导入为同步请求，结果在回执中显示。数据运营、任务队列与 Worker 操作入口由独立运营工作台提供。</p>}
  </section>;
}
