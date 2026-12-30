import {useEffect, useState, useRef} from 'react'

type Api = (path:string,body?:unknown,method?:string)=>Promise<any>
const pageSize=10

export default function DataCenterOverview({api, onQuality}:{api:Api,onQuality:(version:string)=>void}) {
  const [overview,setOverview]=useState<any>()
  const [sources,setSources]=useState<any[]>([])
  const [providers,setProviders]=useState<any[]>([])
  const [calendars,setCalendars]=useState<any[]>([])
  const [calendarIndex,setCalendarIndex]=useState(0)
  const [calendarDays,setCalendarDays]=useState<any[]>()
  const [calendarError,setCalendarError]=useState('')
  const [qualityVersion,setQualityVersion]=useState('')
  const [qualityInstrument,setQualityInstrument]=useState('')
  const [qualityStart,setQualityStart]=useState('')
  const [qualityEnd,setQualityEnd]=useState('')
  const [qualityAsOf,setQualityAsOf]=useState('')
  const [qualityReports,setQualityReports]=useState<any[]>([])
  const [qualityReport,setQualityReport]=useState<any>()
  const [qualityError,setQualityError]=useState('')
  const [providerChecks,setProviderChecks]=useState<Record<string,string>>({})
  const [ingestSource,setIngestSource]=useState<any>()
  const [ingestStart,setIngestStart]=useState('')
  const [ingestEnd,setIngestEnd]=useState('')
  const [ingestInstruments,setIngestInstruments]=useState('')
  const [ingestMode,setIngestMode]=useState('full')
  const [ingestNotice,setIngestNotice]=useState('')
  const [ingestTask,setIngestTask]=useState('')
  const ingestOperation=useRef('')
  const ingestPending=useRef(false)
  const [rawVersions,setRawVersions]=useState<any[]>([])
  const [rawVersionsLoading,setRawVersionsLoading]=useState(true)
  const [rawVersionsError,setRawVersionsError]=useState('')
  const [rawLineage,setRawLineage]=useState<any>()
  const [previewSource,setPreviewSource]=useState<any>()
  const [previewStart,setPreviewStart]=useState('')
  const [previewEnd,setPreviewEnd]=useState('')
  const [previewPage,setPreviewPage]=useState<any>()
  const [previewError,setPreviewError]=useState('')
  const previewRequest=useRef(0)
  const [page,setPage]=useState<any>()
  const [offset,setOffset]=useState(0)
  const [revision,setRevision]=useState(0)
  const [difference,setDifference]=useState<any>()
  const [lineage,setLineage]=useState<any>()
  const lineageRequest=useRef(0)
  const [editing,setEditing]=useState(false)
  const [sourceName,setSourceName]=useState('')
  const [acceptTasks,setAcceptTasks]=useState(false)
  const [backups,setBackups]=useState<any>()
  const [notice,setNotice]=useState('')
  const [storage,setStorage]=useState<any>()
  const [health,setHealth]=useState<any>()
  useEffect(()=>{
    previewRequest.current++;setPreviewSource(undefined);setPreviewPage(undefined);setPreviewError('')
    return ()=>{previewRequest.current++}
  },[api,revision])
  const [monitor,setMonitor]=useState<any>()
  const [monitorError,setMonitorError]=useState('')
  useEffect(()=>{
    let active=true
    let timer:number|undefined
    const refresh=async()=>{
      try {
        const value=await api('/api/v1/data-center/worker')
        if(!active)return
        setMonitor(value);setMonitorError('')
        if(value.configured)timer=window.setTimeout(()=>void refresh(),3000)
      } catch {
        if(active){setMonitor(undefined);setMonitorError('Worker 状态读取失败');timer=window.setTimeout(()=>void refresh(),3000)}
      }
    }
    void refresh()
    return ()=>{active=false;window.clearTimeout(timer)}
  },[api])
  const [error,setError]=useState('')
  const [loading,setLoading]=useState(true)
  useEffect(()=>{
    let active=true
    setLoading(true);setError('')
    setOverview(undefined);setSources([]);setPage(undefined);setBackups(undefined);setProviders([]);setCalendars([])
    Promise.all([api('/api/v1/data-center/overview'),api('/api/v1/data-center/sources'),
      api(`/api/v1/data-center/versions?offset=${offset}&limit=${pageSize}`),api('/api/v1/data-center/backups'),api('/api/v1/data-center/providers'),api('/api/v1/data-center/calendars')])
      .then(([o,s,p,b,c,k])=>{if(active){setOverview(o);setSources(s.items);setPage(p);setBackups(b);setProviders(c.items);setCalendars(k.items)}})
      .catch(()=>{if(active){setOverview(undefined);setSources([]);setPage(undefined);setBackups(undefined);setProviders([]);setCalendars([]);setError('数据中心读取失败，请检查本地服务')}})
      .finally(()=>{if(active)setLoading(false)})
    return ()=>{active=false}
  },[api,offset,revision])
  useEffect(()=>{
    lineageRequest.current++
    setLineage(undefined)
    return ()=>{lineageRequest.current++}
  },[api,offset,revision])
  async function showLineage(version:string){
    const request=++lineageRequest.current
    setLineage(undefined)
    try{const value=await api('/api/v1/data-center/versions/'+version+'/lineage');if(request===lineageRequest.current)setLineage(value)}
    catch{if(request===lineageRequest.current)setError('版本血缘读取失败')}
  }
  async function compare(version:string){
    setDifference(undefined)
    try{setDifference(await api(`/api/v1/data-center/compare?before=${version}&after=${overview.latest.version}`))}
    catch{setError('版本比较失败')}
  }
  const calendarRequest=useRef(0)
  useEffect(()=>{calendarRequest.current++;setCalendarDays(undefined);setCalendarError('')
    return ()=>{calendarRequest.current++}
  },[calendarIndex,api,revision])
  async function loadCalendar(){
    const c=calendars[calendarIndex]
    if(!c)return
    const request=++calendarRequest.current
    setCalendarDays(undefined);setCalendarError('')
    try{const result=await api('/api/v1/data-center/calendars/'+encodeURIComponent(c.calendar_id)+'/'+encodeURIComponent(c.version)+
      '?start='+c.start+'&end='+c.end)
      if(request===calendarRequest.current){setCalendarDays(result.items);setCalendarError('')}}
    catch{if(request===calendarRequest.current)setCalendarError('日历查询失败')}
  }
  async function runQuality(){
    const c=calendars[calendarIndex]
    if(!c)return
    setQualityReport(undefined);setQualityReports([]);setQualityError('')
    let created=false
    try{
      const result=await api('/api/v1/data-center/quality/reports',{version:qualityVersion,instrument_id:qualityInstrument,
        start:qualityStart,end:qualityEnd,as_of:qualityAsOf,calendar_id:c.calendar_id,calendar_version:c.version},'POST')
      setQualityReport(result.report);created=true
    }catch{setQualityError('质量检查失败，请核对合成数据版本、证券和日期范围');return}
    if(!created)return
    try{const history=await api('/api/v1/data-center/quality/reports?version='+qualityVersion);setQualityReports(history.items)}
    catch{setQualityError('质量报告已生成，但历史列表刷新失败')}
  }
  async function openQuality(id:string){
    setQualityReport(undefined);setQualityError('')
    try{setQualityReport(await api('/api/v1/data-center/quality/reports/'+id))}
    catch{setQualityError('质量报告读取失败')}
  }
  useEffect(()=>{
    if (!overview?.enabled) {
      setRawVersions([]);
      setRawVersionsLoading(false);
      setRawVersionsError('');
      return;
    }
    let active=true
    setRawVersionsLoading(true)
    setRawVersionsError('')
    setRawVersions([])
    api('/api/v1/data-center/provider-versions').then(v=>{if(active){setRawVersions(v.items);setRawVersionsError('')}}).catch(error=>{
      if(!active)return
      setRawVersions([])
      const message=error instanceof Error?error.message:String(error)
      setRawVersionsError(message.includes('LOCAL_DAY_DISABLED')?'LOCAL_DAY_DISABLED':message)
    }).finally(()=>{if(active)setRawVersionsLoading(false)})
    return ()=>{active=false}
  },[api,revision,ingestNotice,overview?.enabled])
  useEffect(()=>{
    if(!ingestTask)return
    let active=true
    let timer:number|undefined
    const poll=async()=>{
      try{
        const value=await api('/api/v1/local-day/tasks/'+encodeURIComponent(ingestTask))
        if(!active)return
        setIngestNotice('任务 '+ingestTask+' · '+value.task.state+' · '+JSON.stringify(value.task.progress||{}))
        if(['succeeded','failed','cancelled'].includes(value.task.state)){
          const versions=await api('/api/v1/data-center/provider-versions')
          if(active){setRawVersions(versions.items);setIngestTask('')}
          return
        }
      }catch{if(!active)return}
      if(active)timer=window.setTimeout(()=>void poll(),1000)
    }
    void poll()
    return ()=>{active=false;window.clearTimeout(timer)}
  },[api,ingestTask])
  async function createProviderImport(){
    if(!ingestSource||ingestPending.current||!window.confirm('确认创建本地 Raw 导入任务？未知字段将保持隔离。'))return
    ingestPending.current=true
    try {
      const result=await api('/api/v1/data-center/provider-imports',{
        provider:ingestSource.id,dataset:ingestSource.capability.dataset,frequency:ingestSource.capability.frequency,
        instruments:ingestInstruments.split(',').map(s=>s.trim()).filter(Boolean),
        start:ingestStart,end:ingestEnd,mode:ingestMode,batch_size:1000,operation_id:ingestOperation.current
      },'POST')
      setIngestTask(result.task.task_id)
      setIngestNotice('任务已创建：'+result.task.task_id+'，可在任务列表查看进度')
      setIngestSource(undefined)
    }catch{setIngestNotice('创建失败，请检查授权、范围和 Worker 状态')}finally{ingestPending.current=false}
  }
  async function previewProvider(cursor?:string){
    if(!previewSource)return
    const c=previewSource.capability
    const request=++previewRequest.current
    try{
      const result=await api('/api/v1/data-center/providers/'+encodeURIComponent(previewSource.id)+'/preview',
        {dataset:c.dataset,frequency:c.frequency,start:previewStart,end:previewEnd,cursor:cursor||null},'POST')
      if(request===previewRequest.current){setPreviewPage(result);setPreviewError('')}
    }catch{if(request===previewRequest.current){setPreviewPage(undefined);setPreviewError('预览失败或用途未获授权')}}
  }
  async function toggleProvider(id:string,enabled:boolean){
    if(!window.confirm(enabled?'启用此来源的本地访问？':'暂停此来源的本地访问？'))return
    try{await api('/api/v1/data-center/providers/'+encodeURIComponent(id)+'/settings',{enabled},'PUT')
      previewRequest.current++;setPreviewSource(undefined);setPreviewPage(undefined);setRevision(r=>r+1)}
    catch{setError('数据源状态保存失败')}
  }
  async function checkProvider(id:string){
    try{const result=await api('/api/v1/data-center/providers/'+encodeURIComponent(id)+'/check',{},'POST')
      setProviderChecks(old=>({...old,[id]:result.status}))}
    catch{setProviderChecks(old=>({...old,[id]:'检查失败或未授权'}))}
  }
  async function saveSource(){
    try{await api('/api/v1/data-center/sources/tdx-local',{name:sourceName,accept_new_tasks:acceptTasks},'PUT');setEditing(false);setRevision(r=>r+1)}
    catch{setError('数据源设置保存失败')}
  }
  async function backupTask(backupId?:string){
    if(!window.confirm(backupId?'恢复到独立目录？现有数据不会被覆盖。':'创建本地备份？'))return
    try{const result=await api('/api/v1/local-day/tasks',{kind:backupId?'LOCAL_RESTORE':'LOCAL_BACKUP',
      payload:backupId?{backup_id:backupId}:{},idempotency_key:'ui-'+crypto.randomUUID()},'POST')
      setNotice('任务已创建 · '+result.task.task_id+'，可在后台任务中查看进度')}
    catch{setError('备份恢复任务创建失败')}
  }
  async function inspectHealth(){
    try{setHealth(await api('/api/v1/data-center/storage/health'))}
    catch{setError('存储健康检查失败')}
  }
  async function inspectStorage(){
    try{setStorage(await api('/api/v1/local-day/storage'))}catch{setError('存储盘点失败')}
  }
  async function activate(version:string){
    if(!window.confirm('切换 Raw 数据集读取版本？历史分区会保留。'))return
    try{const result=await api('/api/v1/local-day/tasks',{kind:'LOCAL_ACTIVATE',payload:{version,expected_active_version:page.active_version},
      idempotency_key:'ui-'+crypto.randomUUID()},'POST');setNotice('版本切换任务已创建 · '+result.task.task_id)}
    catch{setError('版本切换任务创建失败')}
  }
  return <section aria-label="数据中心总览" aria-busy={loading}>
    <h2>数据中心</h2>
    <button disabled={loading} onClick={()=>setRevision(r=>r+1)}>刷新数据中心</button>
    {loading&&<p role="status">正在读取数据中心…</p>}
    {error&&<p role="alert">{error}</p>}
    {overview?.enabled===false&&<p>本地 Raw 数据目录尚未启用</p>}
    {overview&&<dl>{([['数据源',overview.source_count],['数据集',overview.dataset_count],
      ['Raw 数据集',overview.raw_dataset_count],['版本',overview.version_count],['近期失败导入',overview.recent_failed_runs]] as const)
      .map(([label,value])=><div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>}
    <h3>Worker 监控</h3>
    {monitorError&&<p role="alert">{monitorError}</p>}
    {monitor&&<div><p>Worker {monitor.running?'运行中':monitor.enabled?'已启用，未运行':'未启用'} · 队列 {monitor.queue.total} 个任务</p>
      <p>状态 {Object.entries(monitor.queue.states).map(([state,count])=>`${state} ${count}`).join(' · ')||'空'} · 过期租约 {monitor.queue.expired_leases}</p>
      {monitor.worker&&<><p>执行任务 {monitor.worker.task_id||'空闲'} · 代次 {monitor.worker.generation??'无'}</p>
        <p>最近轮询 {monitor.worker.last_poll_at||'未知'} · 最近续租 {monitor.worker.last_heartbeat_at||'未知'}</p>
        <p>服务进程峰值内存 {monitor.worker.process_peak_rss_bytes==null?'未知':`${(monitor.worker.process_peak_rss_bytes/1048576).toFixed(1)} MiB`} · {monitor.worker.error_code||'无轮询错误'}</p></>}</div>}
    <h3>数据源</h3>
    {!loading&&!error&&!sources.length&&<p>尚未配置数据源</p>}
    {sources.map(s=><article key={s.id}><p>{s.name} · {s.type} · {s.available?'可访问':'不可访问'} · {s.authorization} · Worker {s.worker_enabled?'启用':'停用'} · {s.accept_new_tasks?'接受新任务':'暂停新任务'}</p>
      {s.configured&&<button onClick={()=>{setSourceName(s.name);setAcceptTasks(s.accept_new_tasks);setEditing(true)}}>设置数据源</button>}
      {editing&&<form onSubmit={e=>{e.preventDefault();void saveSource()}}><label>显示名称 <input required maxLength={60} value={sourceName} onChange={e=>setSourceName(e.target.value)}/></label>
        <label><input type="checkbox" checked={acceptTasks} onChange={e=>setAcceptTasks(e.target.checked)}/> 接受新的导入任务</label>
        <p>暂停后拒绝新导入，已排队和执行中的任务不受影响。</p><button type="submit">保存</button><button type="button" onClick={()=>setEditing(false)}>取消</button></form>}</article>)}
    <h3>其他本地数据源</h3>
    {!loading&&!providers.length&&<p>尚未注册 CSV 或 SQLite 数据源</p>}
    {providers.map(p=><article key={p.id}><p>{p.id} · {p.type} · {p.health}</p>
      {p.capabilities.map((c:any)=><p key={c.dataset+c.frequency}>{c.dataset} · {c.frequency} · {c.stable_cursor?'支持页级续采':'不支持页级续采'} · 本地读取 {c.read_ready?'获准':'未获准'} ·
        {' '}授权 {Object.entries(c.uses).filter(([,v])=>v).map(([k])=>k).join(', ')||'无'}
        {p.enabled&&c.ingest_ready&&<button onClick={()=>{ingestOperation.current=crypto.randomUUID();setIngestSource({id:p.id,capability:c});setIngestNotice('')}}>创建 Raw 导入</button>}
        {p.enabled&&c.read_ready&&c.uses.display_local&&<button onClick={()=>{previewRequest.current++;setPreviewSource({id:p.id,capability:c});setPreviewPage(undefined);setPreviewError('')}}>预览来源</button>}</p>)}
      <button onClick={()=>void toggleProvider(p.id,!p.enabled)}>{p.enabled?'暂停来源':'启用来源'}</button>
      <button disabled={!p.enabled||!p.capabilities.every((c:any)=>c.read_ready)} onClick={()=>void checkProvider(p.id)}>检查连接</button>
      {providerChecks[p.id]&&<span role="status"> {providerChecks[p.id]}</span>}</article>)}
    {ingestSource&&<section aria-label="Raw 导入任务">
      <h4>创建本地 Raw 导入 · {ingestSource.id} · {ingestSource.capability.dataset}</h4>
      <p>仅保存原始字段，授权由服务端再次核验。首次使用全量，后续使用连续范围。</p>
      <form onSubmit={e=>{e.preventDefault();void createProviderImport()}}>
        <label>起始日期 <input type="date" required value={ingestStart} onChange={e=>setIngestStart(e.target.value)}/></label>
        <label>结束日期 <input type="date" required value={ingestEnd} onChange={e=>setIngestEnd(e.target.value)}/></label>
        <label>证券标识（逗号分隔，留空表示全部） <input value={ingestInstruments} onChange={e=>setIngestInstruments(e.target.value)}/></label>
        <label>任务类型 <select value={ingestMode} onChange={e=>setIngestMode(e.target.value)}>
          <option value="full">全量</option><option value="incremental">增量</option><option value="backfill">历史补缺</option>
        </select></label>
        <button type="submit">确认创建导入</button><button type="button" onClick={()=>setIngestSource(undefined)}>取消</button>
      </form>
    </section>}
    {ingestNotice&&<p role="status">{ingestNotice}</p>}
    <h3>Provider Raw 版本</h3>
    {overview?.enabled===false&&<p role="status">Provider Raw 版本不可用：本地 Raw 存储未配置</p>}
    {rawVersionsLoading&&<p role="status">正在读取 Provider Raw 版本…</p>}
    {!rawVersionsLoading&&rawVersionsError&&<div><p role={rawVersionsError==='LOCAL_DAY_DISABLED'?'status':'alert'}>{rawVersionsError==='LOCAL_DAY_DISABLED'?'Provider Raw 版本不可用：本地 Raw 存储未配置':`Provider Raw 版本读取失败：${rawVersionsError}`}</p>
      <button onClick={()=>{setRawVersionsError('');setRevision(r=>r+1)}}>重试 Provider Raw 版本</button></div>}
    {overview?.enabled&& !rawVersionsLoading&&!rawVersionsError&&!rawVersions.length&&<p>暂无 Provider Raw 版本</p>}
    {rawVersions.map(v=><p key={v.version}>{v.provider} · {v.dataset} · {v.records} 条 · 水位 {v.watermark} · <code>{v.version}</code>
      <button onClick={()=>void api('/api/v1/data-center/provider-versions/'+v.version+'/lineage').then(setRawLineage).catch(()=>setIngestNotice('血缘读取失败'))}>查看 Raw 血缘</button></p>)}
    {rawLineage&&<section aria-label="Raw 血缘"><pre style={{maxHeight:240,overflow:'auto'}}>{JSON.stringify(rawLineage,null,2)}</pre></section>}
    {previewSource&&<section aria-label="来源只读预览"><h4>来源只读预览 · {previewSource.id}</h4>
      <form onSubmit={e=>{e.preventDefault();void previewProvider()}}>
        <label>起始日期 <input type="date" required value={previewStart} onChange={e=>{previewRequest.current++;setPreviewStart(e.target.value);setPreviewPage(undefined)}}/></label>
        <label>结束日期 <input type="date" required value={previewEnd} onChange={e=>{previewRequest.current++;setPreviewEnd(e.target.value);setPreviewPage(undefined)}}/></label>
        <button type="submit">读取首批</button>
        <button type="button" onClick={()=>{previewRequest.current++;setPreviewSource(undefined);setPreviewPage(undefined)}}>关闭预览</button>
      </form>
      {previewError&&<p role="alert">{previewError}</p>}
      {previewPage&&<><pre style={{maxHeight:240,overflow:'auto'}}>{JSON.stringify(previewPage.records,null,2)}</pre>
        {previewPage.next_cursor&&<button onClick={()=>void previewProvider(previewPage.next_cursor)}>下一批</button>}</>}
    </section>}
    <h3>交易日历</h3>
    {!calendars.length&&<p>尚无已配置的交易日历证据</p>}
    {!!calendars.length&&<><label>市场与版本 <select value={calendarIndex} onChange={e=>setCalendarIndex(Number(e.target.value))}>
      {calendars.map((c,i)=><option key={c.calendar_id+c.version} value={i}>{c.market} · {c.version} · {c.asset_type}</option>)}</select></label>
      <p>覆盖 {calendars[calendarIndex]?.start} 至 {calendars[calendarIndex]?.end} · 证据 {calendars[calendarIndex]?.evidence_status}</p>
      <button onClick={()=>void loadCalendar()}>查询交易日期</button></>}
    {calendarError&&<p role="alert">{calendarError}</p>}
    {calendarDays&&<details open><summary>交易日期与时段</summary><div style={{maxHeight:240,overflow:'auto'}}>
      {calendarDays.map(d=><p key={d.date}>{d.date} · {d.state} · {d.sessions.map((s:any)=>s.start+' – '+s.end).join(', ')}</p>)}</div></details>}
    <h3>日历质量检查</h3>
    <p>仅支持已验证的合成 Center 版本。Raw 未核验字段不参与正式质量判定。</p>
    {!!calendars.length&&<form onSubmit={e=>{e.preventDefault();void runQuality()}}>
      <label>合成版本 <input required pattern="[a-f0-9]{32}" value={qualityVersion} onChange={e=>setQualityVersion(e.target.value)}/></label>
      <label>证券标识 <input required value={qualityInstrument} onChange={e=>setQualityInstrument(e.target.value)}/></label>
      <label>开始日期 <input required type="date" value={qualityStart} onChange={e=>setQualityStart(e.target.value)}/></label>
      <label>结束日期 <input required type="date" value={qualityEnd} onChange={e=>setQualityEnd(e.target.value)}/></label>
      <label>查询时点 <input required placeholder="2024-01-10T00:00:00Z" value={qualityAsOf} onChange={e=>setQualityAsOf(e.target.value)}/></label>
      <button type="submit">生成质量报告</button></form>}
    {qualityError&&<p role="alert">{qualityError}</p>}
    {qualityReport&&<section aria-label="日历质量报告"><p>{qualityReport.dataset_version} · {qualityReport.calendar_status} · 覆盖 {qualityReport.coverage??'无法判定'}</p>
      <p>缺失 {qualityReport.issue_counts?.MISSING_TRADING_DAY??0} · 待更新 {qualityReport.not_updated_days} · 无法判定 {qualityReport.undetermined_days}</p>
      <p>规则 {qualityReport.rule_version} · {qualityReport.checked_at}</p></section>}
    {qualityReports.map(r=><button key={r.id} onClick={()=>void openQuality(r.id)}>查看报告 {r.checked_at}</button>)}
    <h3>Raw 数据集版本</h3>
    {page&&!page.total&&<p>尚无已提交版本</p>}
    {page?.items.map((v:any)=><article key={v.version}><p><code>{v.version}</code> · {v.records} 条 · {v.partitions} 分区 {v.active&&'· 当前读取版本'}</p>
      <p>导入时间 {v.ingested_at||'未知'} · 关联任务 {v.task_ids.length?v.task_ids.join(', '):'无'}</p>
      <button onClick={()=>onQuality(v.version)}>查看此版本质量</button>
      <button onClick={()=>void showLineage(v.version)}>查看版本血缘</button>
      {!v.active&&backups?.worker_enabled&&<button onClick={()=>void activate(v.version)}>切换读取版本</button>}
      {!!v.events?.length&&<details><summary>版本操作记录</summary>{v.events.map((e:any,i:number)=><p key={i}>{e.action} · {e.at} · {e.task_id||'直接导入'}</p>)}</details>}
      {overview?.latest&&v.version!==overview.latest.version&&<button onClick={()=>void compare(v.version)}>与最新版本比较</button>}</article>)}
    {lineage&&<section aria-label="版本血缘"><h4>版本血缘</h4><p><code>{lineage.version}</code> · {lineage.implementation_version||'解析版本未知'}</p>
      <p>来源指纹 {lineage.source_fingerprint||'未知'} · 单位 {lineage.unit_status} · 严格 PIT 不可用</p>
      <p>质量 {JSON.stringify(lineage.quality)} · 导入记录 {lineage.import_run_count}</p>
      {lineage.import_runs.map((r:any)=><p key={r.run_id}>{r.state} · {r.started_at} · 任务 {r.task_id||'直接导入'} · 代次 {r.generation??'未知'}</p>)}</section>}
    {difference&&<p role="status">分区新增 {difference.added_partitions} · 移除 {difference.removed_partitions} · 复用 {difference.shared_partitions} · 记录变化 {difference.record_delta}</p>}
    {page&&page.total>0&&<div className="raw-controls"><button disabled={loading||offset===0} onClick={()=>setOffset(Math.max(0,offset-pageSize))}>上一页</button>
      <span>{offset+1}–{Math.min(offset+pageSize,page.total)} / {page.total}</span>
      <button disabled={loading||offset+pageSize>=page.total} onClick={()=>setOffset(offset+pageSize)}>下一页</button></div>}
    <h3>存储空间</h3><button onClick={()=>void inspectStorage()}>盘点存储</button>
    <button onClick={()=>void inspectHealth()}>检查存储健康</button>
    {health&&<section aria-label="存储健康报告"><p>{health.status} · {health.reason||'无异常'} · {health.checked_at}</p>
      {health.capacity&&<p>磁盘可用 {health.capacity.free_bytes} 字节 · 总计 {health.capacity.total_bytes} 字节</p>}
      <p>不自动删除分区 · 备份任务范围 {health.history_window||'未知'}</p>
      {health.recent_backup_tasks?.map((t:any)=><p key={t.task_id}>{t.kind} · {t.state} · {t.error_code||'无错误'} · {t.finished_at||'未结束'}</p>)}</section>}
    {storage&&<p role="status">{storage.status} · 引用分区 {storage.referenced_parts} · 引用字节 {storage.referenced_bytes??'未知'} · 孤儿分区 {storage.orphan_parts} · 缺失 {storage.missing_parts} · 损坏 {storage.corrupt_parts} · 不自动删除</p>}
    <h3>备份与恢复</h3>
    {backups&&!backups.backup_enabled&&<p>本地服务尚未配置独立备份目录</p>}
    {backups?.backup_enabled&&<button disabled={!backups.worker_enabled||!overview?.latest} onClick={()=>void backupTask()}>创建备份任务</button>}
    {backups?.items.map((b:any)=><p key={b.id}>备份 <code>{b.id}</code> · {b.verification==='NOT_CHECKED'?'恢复时校验':b.verification} {backups.restore_enabled&&<button disabled={!backups.worker_enabled} onClick={()=>void backupTask(b.id)}>恢复到独立目录</button>}</p>)}
    {notice&&<p role="status">{notice}</p>}
  </section>
}
