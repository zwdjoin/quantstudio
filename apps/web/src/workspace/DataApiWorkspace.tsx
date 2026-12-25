import React, { useEffect, useState } from 'react';
import type { DataManagementService, DataVersion } from '../services/dataManagement';
import type { QCService, QualityEvidence } from '../services/qc';

export function DataApiWorkspace({ data, qc, mode, onImport }: { data: DataManagementService; qc: QCService; mode: 'data'|'qc'; onImport: () => void }) {
  const [versions, setVersions] = useState<DataVersion[]>([]);
  const [selected, select] = useState('');
  const [evidence, setEvidence] = useState<QualityEvidence|null>(null);
  const [error, fail] = useState('');
  const [loading, load] = useState(true);
  const [attempt, retry] = useState(0);
  useEffect(() => {
    const controller = new AbortController(); load(true); fail('');
    data.versions(controller.signal).then(items => { if (!controller.signal.aborted) { setVersions(items); select(items[0]?.version || ''); setEvidence(null); } })
      .catch(e => { if (!controller.signal.aborted) fail(String(e)); })
      .finally(() => { if (!controller.signal.aborted) load(false); });
    return () => controller.abort();
  }, [data, attempt]);
  const current = versions.find(v => v.version === selected);
  async function inspect() {
    load(true); fail(''); setEvidence(null);
    try { setEvidence(await qc.inspect(selected)); } catch (e) { fail(String(e)); } finally { load(false); }
  }
  return <section className={mode === 'qc' ? 'prototype-qc' : 'prototype-data'}>
    <header><div><h2>{mode === 'qc' ? 'QC 验证中心' : '数据中心'}</h2><small>API · 合成验证数据</small></div>
      <button onClick={onImport}>{mode === 'data' ? '导入预览' : '文件质量校验'}</button>
      <button disabled={loading} onClick={() => retry(n => n + 1)}>刷新版本</button>
    </header>
    {loading && <p role="status">加载中…</p>}
    {error && <p role="alert">{error} <button onClick={() => retry(n => n + 1)}>重试</button></p>}
    {!loading && !error && !versions.length && <p>暂无可用版本</p>}
    <div className="qc-layout"><aside><h3>数据版本</h3>{versions.map(v => <button key={v.version} className={selected === v.version ? 'selected' : ''} onClick={() => { select(v.version); setEvidence(null); }}>{v.version}<small>{v.quality_status}</small></button>)}</aside>
      <section className="qc-detail"><h3>版本详情</h3>{current && <><p>{current.version}</p><p>来源 {current.source} · 许可 {current.license}</p><p>质量 {current.quality_status} · SYNTHETIC</p>
        {mode === 'qc' && <><button disabled={loading} onClick={() => void inspect()}>读取质量证据</button><p>独立 QC 执行、规则报告及历史验收接口尚未提供。</p>{evidence && <details open><summary>版本元数据证据</summary><pre>{JSON.stringify(evidence, null, 2)}</pre></details>}</>}
      </>}</section>
    </div>
    {mode === 'data' && <p>版本清单不提供更新时间或完整覆盖范围。导入为同步请求，结果在回执中显示。</p>}
  </section>;
}
