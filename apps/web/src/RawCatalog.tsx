import {useEffect, useState, useRef} from 'react'
import './raw-catalog.css'
import DataCenterOverview from './DataCenterOverview'

type Summary = {
  version: string
  records: number
  quarantined: number
  files: number
  partitions: number
}
type Sample = {
  source_row: number
  trade_date: number
  open_raw: number
  high_raw: number
  low_raw: number
  close_raw: number
  amount_raw: number
  volume_raw: number
  tail_raw: number
  quality: string
}

export default function RawCatalog({api}: {api:(path:string,body?:unknown,method?:string)=>Promise<any>}) {
  const [summary,setSummary] = useState<Summary>()
  const [symbol,setSymbol] = useState('')
  const [rows,setRows] = useState<Sample[]>()
  const [historyTotal,setHistoryTotal] = useState(0)
  const [historyOffset,setHistoryOffset] = useState(0)
  const [historyStart,setHistoryStart] = useState('')
  const [historyEnd,setHistoryEnd] = useState('')
  const [historyFileHash,setHistoryFileHash] = useState('')
  const [busy,setBusy] = useState(false)
  const [error,setError] = useState('')
  const [quality,setQuality] = useState<any>()
  const [qualityVersion,setQualityVersion] = useState('')
  const [tasks,setTasks] = useState<any[]>([])
  const [taskOffset,setTaskOffset]=useState(0)
  const [taskTotal,setTaskTotal]=useState(0)
  const taskRequest=useRef(0)
  const taskOffsetRef=useRef(0)
  const [imports,setImports] = useState<any[]>([])
  const [storage,setStorage] = useState<any>()
  const [worker,setWorker] = useState<any>()
  const [taskEvents,setTaskEvents] = useState<Record<string,any[]>>({})
  const [taskKind,setTaskKind] = useState('LOCAL_INCREMENTAL')
  function clear() {
    setSummary(undefined)
    setRows(undefined)
    setHistoryTotal(0);setHistoryOffset(0);setHistoryFileHash('')
    setSymbol('')
    setError('')
    setQuality(undefined)
    setTasks([])
    taskRequest.current++;taskOffsetRef.current=0
    setTaskOffset(0);setTaskTotal(0)
    setImports([])
    setStorage(undefined)
    setWorker(undefined)
    setTaskEvents({})
  }
  useEffect(()=>{
    window.addEventListener('pagehide',clear)
    return ()=>window.removeEventListener('pagehide',clear)
  },[])
  useEffect(()=>{
    if(!worker?.enabled) return
    const timer=window.setInterval(()=>void loadTasks(),2000)
    return ()=>window.clearInterval(timer)
  },[worker?.enabled,taskOffset])
  const valid = /^(sh|sz|bj)[0-9]{6}$/.test(symbol)
  async function load(sample:boolean, offset=0) {
    if(busy || (sample && (!summary || !valid))) return
    setBusy(true)
    setRows(undefined)
    setError('')
    try {
      if(sample && summary) {
        const query = new URLSearchParams({symbol,version:summary.version,limit:'500',offset:String(offset)})
        if(historyStart)query.set('start',historyStart)
        if(historyEnd)query.set('end',historyEnd)
        const result = await api('/api/v1/local-day/history?'+query)
        setRows(result.rows)
        setHistoryTotal(result.total);setHistoryOffset(offset);setHistoryFileHash(result.source_file_hash)
      } else {
        setSummary(undefined)
        setSummary(await api('/api/v1/local-day'))
      }
    } catch(e) {
      const message = e instanceof Error ? e.message : ''
      setError(/^HTTP 404/.test(message)
        ? (sample?'未找到该标的或版本':'本机原始日线服务未开启或无可用版本')
        : /^HTTP (401|403)/.test(message)?'无权读取本机原始日线':'读取失败，请检查本机服务后重试')
    } finally {
      setBusy(false)
    }
  }
  async function loadQuality(){if(!summary)return;setError('');try{setQuality(await api('/api/v1/local-day/quality?version='+summary.version));setQualityVersion('')}catch{setError('质量读取失败')}}
  async function loadVersionQuality(version:string){setError('');try{setQuality(await api('/api/v1/local-day/quality?version='+version));setQualityVersion(version)}catch{setError('质量读取失败')}}
  async function loadTasks(offset=taskOffsetRef.current){
    const request=++taskRequest.current
    taskOffsetRef.current=offset;setTaskOffset(offset);setError('')
    try {
      const [value,monitor]=await Promise.all([api(`/api/v1/local-day/tasks?limit=20&offset=${offset}`),api('/api/v1/data-center/worker')])
      if(request!==taskRequest.current)return
      setTasks(value.tasks);setWorker(value.worker);setTaskTotal(monitor.queue.total)
    } catch {if(request===taskRequest.current)setError('任务列表读取失败')}
  }
  async function loadImports(){setError('');try{const value=await api('/api/v1/local-day/imports');setImports(value.runs)}catch{setError('导入历史读取失败')}}
  async function loadStorage(){setError('');try{setStorage(await api('/api/v1/local-day/storage'))}catch{setError('存储盘点读取失败')}}
  async function cancelTask(id:string){try{await api('/api/v1/local-day/tasks/'+encodeURIComponent(id)+'/cancel',{},'POST');await loadTasks()}catch{setError('任务取消失败')}}
  async function createTask(){try{const payload=taskKind==='LOCAL_QUALITY'?{}:{mode:taskKind==='LOCAL_FULL'?'full':'incremental'};await api('/api/v1/local-day/tasks',{kind:taskKind,payload,idempotency_key:'ui-'+crypto.randomUUID()},'POST');await loadTasks(0)}catch{setError('任务创建失败')}}
  async function retryTask(id:string){try{await api('/api/v1/local-day/tasks/'+encodeURIComponent(id)+'/retry',{},'POST');await loadTasks()}catch{setError('任务重试失败')}}
  async function taskAction(id:string,action:string){try{await api('/api/v1/local-day/tasks/'+encodeURIComponent(id)+'/'+action,{},'POST');await loadTasks()}catch{setError('任务操作失败')}}
  async function loadCheckpoint(operation:string,id:string){try{const value=await api('/api/v1/data-center/provider-checkpoints/'+encodeURIComponent(operation));setTaskEvents(old=>({...old,[id]:value}))}catch{setError('检查点读取失败')}}
  async function loadTaskEvents(id:string){try{const value=await api('/api/v1/local-day/tasks/'+encodeURIComponent(id));setTaskEvents(old=>({...old,[id]:[...value.events,...(value.dataset_events||[])]}))}catch{setError('任务日志读取失败')}}
  function elapsed(task:any){if(!task.started_at)return '未开始';const start=Date.parse(task.started_at),end=Date.parse(task.finished_at||task.updated_at);return Number.isFinite(start)&&Number.isFinite(end)?`${Math.max(0,Math.round((end-start)/1000))} 秒`:'未知'}
  return <section className="raw-catalog" aria-label="本机原始日线" aria-busy={busy}>
    <DataCenterOverview api={api} onQuality={version=>void loadVersionQuality(version)}/>
    {qualityVersion&&quality&&<details open><summary>版本 {qualityVersion} · 质量报告</summary><pre>{JSON.stringify(quality,null,2)}</pre></details>}
    <h2>通达信原始日线</h2>
    <p>本机只读 · 价格与成交量单位未核验 · 非 PIT，不用于历史时点研究。与合成库分开显示。</p>
    <div className="raw-controls">
      <button disabled={busy} onClick={()=>void load(false)}>{summary?'刷新原始目录':'读取原始目录'}</button>
      {summary && <><button disabled={busy} onClick={clear}>清除显示</button><button disabled={busy} onClick={()=>void loadQuality()}>质量报告</button><button disabled={busy} onClick={()=>void loadImports()}>导入历史</button><button disabled={busy} onClick={()=>void loadStorage()}>存储盘点</button><button disabled={busy} onClick={()=>void loadTasks()}>后台任务</button></>}
    </div>
    {busy && <p role="status">正在读取…</p>}
    {error && <p role="alert">{error}</p>}
    {summary && <>
      <p>版本 <code>{summary.version}</code></p>
      <dl>{([['文件',summary.files],['分区',summary.partitions],['记录',summary.records],['隔离',summary.quarantined]] as const)
        .map(([label,value])=><div key={label}><dt>{label}</dt><dd>{value.toLocaleString('zh-CN')}</dd></div>)}</dl>
      {quality&&<details open><summary>质量分类 · {quality.unit_status} · PIT {quality.pit_eligible?'允许':'禁止'}</summary><pre>{JSON.stringify(quality.quality,null,2)}</pre></details>}
      {storage&&<details open><summary>本地存储 · {storage.status} · 只读盘点</summary><pre>{JSON.stringify(storage,null,2)}</pre></details>}
      {imports.map(run=><details key={run.run_id}><summary>导入 {run.state} · {run.run_id}</summary><pre>{JSON.stringify(run.events,null,2)}</pre></details>)}
      <p role="note">Worker：{worker?.enabled?(worker.running?'运行中':'已启用，未运行'):'未启用'} · 当前版本仅写入隔离 Raw Dataset，不发布 Standard Dataset。</p>
      {worker?.enabled&&<div className="raw-controls"><label>任务类型 <select value={taskKind} onChange={event=>setTaskKind(event.target.value)}><option value="LOCAL_INCREMENTAL">增量扫描</option><option value="LOCAL_FULL">全量扫描</option><option value="LOCAL_QUALITY">质量检查</option></select></label><button onClick={()=>void createTask()} disabled={!worker.running}>创建任务</button></div>}
      {tasks.map(task=><article key={task.task_id}><p>{task.kind} · {task.state} · 第 {task.attempts} 代 · 耗时 {elapsed(task)} · {task.error_code||'无错误'}{task.retry_of&&` · 重试自 ${task.retry_of}`}</p><p>开始 {task.started_at||'未开始'} · 结束 {task.finished_at||'执行中'}</p><p>进度：{JSON.stringify(task.progress??{})}</p>{task.result?.version&&<p>关联数据版本：<code>{task.result.version}</code></p>}{task.kind==='PROVIDER_INGEST'&&<><p>采集页 {task.progress?.pages_done??0} · 记录 {task.progress?.records_done??0} · 检查点 {task.progress?.checkpoint_state||'等待'} · 最近提交 {task.progress?.last_commit_at||'无'} · {task.progress?.records_per_second??'未知'} 条/秒</p>
        <button onClick={()=>void loadCheckpoint(task.payload.operation_id,task.task_id)}>查看检查点与批次</button>
        {task.state==='queued'&&<button onClick={()=>void taskAction(task.task_id,'pause')}>暂停排队</button>}
        {task.state==='paused'&&<button onClick={()=>void taskAction(task.task_id,'resume')}>继续排队</button>}
        {task.state==='cancelled'&&<button onClick={()=>void retryTask(task.task_id)}>续采已取消任务</button>}</>}
        {['queued','running','paused'].includes(task.state)&&<button onClick={()=>void cancelTask(task.task_id)}>取消</button>}{task.state==='failed'&&worker?.enabled&&<button onClick={()=>void retryTask(task.task_id)}>重试</button>}<button onClick={()=>void loadTaskEvents(task.task_id)}>查看执行日志</button>{taskEvents[task.task_id]&&<pre>{JSON.stringify(taskEvents[task.task_id],null,2)}</pre>}</article>)}
      {worker&&taskTotal>0&&<div className="raw-controls"><button disabled={!taskOffset} onClick={()=>void loadTasks(Math.max(0,taskOffset-20))}>上一页任务</button><span>{taskOffset+1}–{Math.min(taskOffset+20,taskTotal)} / {taskTotal}</span><button disabled={taskOffset+20>=taskTotal} onClick={()=>void loadTasks(taskOffset+20)}>下一页任务</button></div>}
      <div className="raw-controls">
        <label>市场与代码 <input autoComplete="off" spellCheck={false} disabled={busy}
          placeholder="如 sh600000" value={symbol} onChange={event=>{
            setRows(undefined)
            setError('')
            setSymbol(event.target.value.trim().toLowerCase())
          }}/></label>
        <label>起始日期 <input aria-label="Raw 查询起始日期" type="date" value={historyStart} onChange={event=>setHistoryStart(event.target.value)}/></label>
        <label>结束日期 <input aria-label="Raw 查询结束日期" type="date" value={historyEnd} onChange={event=>setHistoryEnd(event.target.value)}/></label>
        <button disabled={busy||!valid} onClick={()=>void load(true,0)}>查询 Raw 版本</button>
      </div>
      {rows && (rows.length===0?<p>当前版本没有可显示的样本</p>:
        <><p>版本 {summary?.version} · 文件 SHA-256 {historyFileHash} · {historyTotal} 条符合范围的 Raw 记录 · 单位与复权状态 UNKNOWN</p>
        <div className="raw-scroll"><table>
          <caption>{symbol} · Raw 原始字段</caption>
          <thead><tr><th>交易日</th><th>源记录序号</th><th>开</th><th>高</th><th>低</th><th>收</th><th>成交额 Raw</th><th>成交量 Raw</th><th>末字段 Raw</th><th>质量</th></tr></thead>
          <tbody>{rows.map((row,index)=><tr key={index}>
            <td>{row.trade_date}</td><td>{row.source_row}</td><td>{row.open_raw}</td><td>{row.high_raw}</td>
            <td>{row.low_raw}</td><td>{row.close_raw}</td><td>{row.amount_raw}</td><td>{row.volume_raw}</td><td>{row.tail_raw}</td><td>{row.quality}</td>
          </tr>)}</tbody>
        </table></div><div className="raw-controls"><button disabled={!historyOffset||busy} onClick={()=>void load(true,Math.max(0,historyOffset-500))}>上一页 Raw</button><span>{historyOffset+1}–{Math.min(historyOffset+rows.length,historyTotal)} / {historyTotal}</span><button disabled={historyOffset+rows.length>=historyTotal||busy} onClick={()=>void load(true,historyOffset+500)}>下一页 Raw</button></div></>)}
    </>}
  </section>
}
