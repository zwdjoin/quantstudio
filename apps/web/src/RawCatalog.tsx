import {useEffect, useState} from 'react'
import './raw-catalog.css'

type Summary = {
  version: string
  records: number
  quarantined: number
  files: number
  partitions: number
}
type Sample = {
  trade_date: number
  open_raw: number
  high_raw: number
  low_raw: number
  close_raw: number
  volume_raw: number
}

export default function RawCatalog({api}: {api:(path:string,body?:unknown,method?:string)=>Promise<any>}) {
  const [summary,setSummary] = useState<Summary>()
  const [symbol,setSymbol] = useState('')
  const [rows,setRows] = useState<Sample[]>()
  const [busy,setBusy] = useState(false)
  const [error,setError] = useState('')
  const [quality,setQuality] = useState<any>()
  const [tasks,setTasks] = useState<any[]>([])
  const [taskLogs,setTaskLogs] = useState<Record<string,any[]>>({})
  const [workerStatus,setWorkerStatus] = useState<any>()
  const [taskKey,setTaskKey] = useState('')
  function clear() {
    setSummary(undefined)
    setRows(undefined)
    setSymbol('')
    setError('')
    setQuality(undefined)
    setTasks([])
  }
  useEffect(()=>{
    window.addEventListener('pagehide',clear)
    return ()=>window.removeEventListener('pagehide',clear)
  },[])
  const valid = /^(sh|sz|bj)[0-9]{6}$/.test(symbol)
  async function load(sample:boolean) {
    if(busy || (sample && (!summary || !valid))) return
    setBusy(true)
    setRows(undefined)
    setError('')
    try {
      if(sample && summary) {
        const query = new URLSearchParams({symbol,version:summary.version})
        const result = await api('/api/v1/local-day/sample?'+query)
        setRows(result.rows)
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
  async function loadQuality(){if(!summary)return;setError('');try{setQuality(await api('/api/v1/local-day/quality?version='+summary.version))}catch{setError('质量读取失败')}}
  async function loadTasks(){setError('');try{const value=await api('/api/v1/local-day/tasks');setTasks(value.tasks)}catch{setError('任务列表读取失败')}}
  async function loadWorker(){try{setWorkerStatus(await api('/api/v1/local-day/worker'))}catch{setError('Worker 状态读取失败')}}
  async function queueRefresh(){if(!/^[A-Za-z0-9_-]{8,96}$/.test(taskKey))return;setError('');try{await api('/api/v1/local-day/tasks',{kind:'LOCAL_INCREMENTAL',payload:{scope:'authorized-source-directory'},idempotency_key:taskKey});await loadTasks()}catch{setError('任务加入失败')}}
  async function cancelTask(id:string){try{await api('/api/v1/local-day/tasks/'+encodeURIComponent(id)+'/cancel',{},'POST');await loadTasks()}catch{setError('任务取消失败')}}
  async function retryTask(id:string){try{await api('/api/v1/local-day/tasks/'+encodeURIComponent(id)+'/retry',{},'POST');await loadTasks()}catch{setError('任务重试失败')}}
  async function loadTaskEvents(id:string){try{const value=await api('/api/v1/local-day/tasks/'+encodeURIComponent(id)+'/events');setTaskLogs(current=>({...current,[id]:value.events}))}catch{setError('任务日志读取失败')}}
  return <section className="raw-catalog" aria-label="本机原始日线" aria-busy={busy}>
    <h2>通达信原始日线</h2>
    <p>本机只读 · 价格与成交量单位未核验 · 非 PIT，不用于历史时点研究。与合成库分开显示。</p>
    <div className="raw-controls">
      <button disabled={busy} onClick={()=>void load(false)}>{summary?'刷新原始目录':'读取原始目录'}</button>
      {summary && <><button disabled={busy} onClick={clear}>清除显示</button><button disabled={busy} onClick={()=>void loadQuality()}>质量报告</button><button disabled={busy} onClick={()=>{void loadTasks();void loadWorker()}}>后台任务</button></>}
    </div>
    {busy && <p role="status">正在读取…</p>}
    {error && <p role="alert">{error}</p>}
    {summary && <>
      <p>版本 <code>{summary.version}</code></p>
      <dl>{([['文件',summary.files],['分区',summary.partitions],['记录',summary.records],['隔离',summary.quarantined]] as const)
        .map(([label,value])=><div key={label}><dt>{label}</dt><dd>{value.toLocaleString('zh-CN')}</dd></div>)}</dl>
      {quality&&<details open><summary>质量分类 · {quality.unit_status} · PIT {quality.pit_eligible?'允许':'禁止'}</summary><pre>{JSON.stringify(quality.quality,null,2)}</pre></details>}
      {workerStatus&&<p>Worker：{workerStatus.enabled?(workerStatus.worker.loop_running?'运行中':'已停止'):'未启用'} · 当前任务 {workerStatus.worker?.active_task?.task_id??'无'} · 峰值 RSS {workerStatus.worker?.process?.rss_peak_bytes?`${(workerStatus.worker.process.rss_peak_bytes/1048576).toFixed(1)} MiB`:'—'}</p>}
      <div className="raw-controls"><label>更新任务幂等键<input value={taskKey} onChange={e=>setTaskKey(e.target.value)} placeholder="输入至少8位唯一键"/></label><button disabled={!taskKey} onClick={()=>void queueRefresh()}>加入更新队列</button></div>
      {tasks.map(task=><details key={task.task_id} className="task-monitor"><summary>{task.kind} · {task.state} · 第 {task.generation} 代 · {task.duration_seconds==null?'未开始':`${task.duration_seconds.toFixed(1)} 秒`} · 租约 {task.lease_state}</summary>
        <p>进度：{JSON.stringify(task.progress??{})} · 失败码：{task.error_code??'无'} · 发布版本：{task.result?.version??'无'}</p>
        {task.state==='running'&&<button onClick={()=>void cancelTask(task.task_id)}>取消</button>}
        {['failed','cancelled'].includes(task.state)&&<button onClick={()=>void retryTask(task.task_id)}>重试</button>}
        <button onClick={()=>void loadTaskEvents(task.task_id)}>查看日志</button>
        {taskLogs[task.task_id]&&<pre>{JSON.stringify(taskLogs[task.task_id],null,2)}</pre>}
      </details>)}
      <div className="raw-controls">
        <label>市场与代码 <input autoComplete="off" spellCheck={false} disabled={busy}
          placeholder="如 sh600000" value={symbol} onChange={event=>{
            setRows(undefined)
            setError('')
            setSymbol(event.target.value.trim().toLowerCase())
          }}/></label>
        <button disabled={busy||!valid} onClick={()=>void load(true)}>查询当前版本样本</button>
      </div>
      {rows && (rows.length===0?<p>当前版本没有可显示的样本</p>:
        <div className="raw-scroll"><table>
          <caption>{symbol} · 原始值</caption>
          <thead><tr><th>交易日</th><th>开</th><th>高</th><th>低</th><th>收</th><th>成交量</th></tr></thead>
          <tbody>{rows.map((row,index)=><tr key={index}>
            <td>{row.trade_date}</td><td>{row.open_raw}</td><td>{row.high_raw}</td>
            <td>{row.low_raw}</td><td>{row.close_raw}</td><td>{row.volume_raw}</td>
          </tr>)}</tbody>
        </table></div>)}
    </>}
  </section>
}
