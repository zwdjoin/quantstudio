import React, {useEffect, useRef, useState} from 'react';

type Request=(path:string,body?:unknown,method?:string,signal?:AbortSignal)=>Promise<any>;
const base='/api/v1/data-operations';

export function DataOperationsView({request,onOpenResearch,onTask}:{request:Request,onOpenResearch:()=>void,onTask?:(taskId:string)=>void}) {
  const [data,D]=useState<any>(null),[error,E]=useState(''),[busy,B]=useState(false),[loading,Loading]=useState(true),[reload,Reload]=useState(0);
  const loadGeneration=useRef(0);
  const [time,T]=useState('16:30'),[zone,Z]=useState('Asia/Shanghai'),[backup,I]=useState('');
  const [expanded,X]=useState('');
  const [detail,Detail]=useState<any>(null),[previous,Previous]=useState(''),[manifest,Manifest]=useState<any>(null);
  const [schema,Schema]=useState<any>(null),[schemaKind,SchemaKind]=useState('compare-raw');
  async function refresh(){const generation=++loadGeneration.current;Loading(true);E('');try{const value=await request(base);if(generation===loadGeneration.current)D(value);}catch(e){if(generation===loadGeneration.current){D(null);E(String(e));}}finally{if(generation===loadGeneration.current)Loading(false)}}
  useEffect(()=>{
    let live=true;
    const load=()=>{const generation=++loadGeneration.current;Loading(true);void request(base).then(v=>{if(live&&generation===loadGeneration.current){D(v);E('')}}).catch(e=>{if(live&&generation===loadGeneration.current){D(null);E(String(e))}}).finally(()=>{if(live&&generation===loadGeneration.current)Loading(false)})};
    void load();const timer=setInterval(load,15000);
    return ()=>{live=false;loadGeneration.current++;clearInterval(timer)};
  },[request,reload]);
  async function post(path:string,body:unknown){
    B(true);E('');
    try{const result=await request(base+path,body,'POST');const id=result?.task_id||result?.id||result?.task?.task_id;if(typeof id==='string')onTask?.(id);await refresh()}catch(e){E(String(e))}finally{B(false)}
  }
  function submit(kind:string,payload:object={}){
    void post('/tasks',{kind,payload,key:crypto.randomUUID()});
  }
  async function inspect(path:string){
    try{Detail(await request(base+path));E('')}catch(e){E(String(e))}
  }
  async function inspectManifest(version:string){
    B(true);E('');Manifest(null);
    try{Manifest(await request(base+'/versions/'+encodeURIComponent(version)+'/lineage'))}catch(e){E(String(e))}finally{B(false)}
  }
  if(!data?.enabled)return <section aria-label="数据运营" data-testid="data-operations"><h2>数据运营</h2>
    {loading&&!data&&<p role="status">正在读取数据运营状态…</p>}
    {error&&!loading&&<div><p role="alert">数据运营状态读取失败：{error}</p><button onClick={()=>void refresh()}>重试数据运营状态</button></div>}
    {data&&!data.enabled&&<><p>运营服务未配置。请在本机启动已授权的运营程序。</p><button disabled={loading} onClick={()=>Reload(value=>value+1)}>重新检查配置</button></>}
  </section>;
  const asset=data.assets.datasets[0], schedule=data.scheduling.schedules[0];
  return <section aria-label="数据运营" data-testid="data-operations" className="experimental-market">
    <h2>数据运营</h2><p>本地任务由独立 Worker 执行 · {data.scheduling.workers.some((w:any)=>w.recent)?'Worker 在线':'Worker 未连接'}</p>
    {error&&<p role="alert">{error}</p>}
    {!!data.notifications?.length&&<section aria-label="运营失败通知"><h3>失败通知</h3>
      {data.notifications.map((n:any)=><p key={n.event_id}>{n.at} · {n.code} · {n.task_id}
        <button disabled={busy} onClick={()=>void post('/notifications/'+n.event_id+'/ack',{})}>确认</button></p>)}
    </section>}
    <h3>数据资产</h3>{asset?<dl>
      <dt>来源 / 数据集</dt><dd>{asset.source} · {asset.dataset}</dd>
      <dt>版本</dt><dd>{asset.version}</dd><dt>文件 / 记录 / 分区</dt><dd>{asset.files} / {asset.records} / {asset.partitions}</dd>
      <dt>存储字节</dt><dd>{asset.storage_bytes}</dd><dt>质量</dt><dd>{JSON.stringify(asset.quality)}</dd>
      <dt>单位 / 授权 / 研究</dt><dd>{asset.units} / {asset.authorization} / {asset.research}</dd>
    </dl>:<p>尚无已提交的 Raw 数据</p>}
    <h3>数据源与接入</h3><p>{data.source.display_name} · {data.source.accept_new_tasks?'接受新任务':'已暂停接入'}</p>
    <button disabled={busy} onClick={()=>void post('/source',{name:data.source.display_name,accept_new_tasks:!data.source.accept_new_tasks})}>
      {data.source.accept_new_tasks?'暂停数据源':'启用数据源'}</button>
    <button disabled={busy||!data.source.accept_new_tasks} onClick={()=>submit('OPS_SYNC')}>增量更新</button>
    <button disabled={busy||!asset} onClick={()=>submit('LOCAL_QUALITY')}>质量检查</button>
    <h3>自动调度</h3><p>{schedule?JSON.stringify(schedule):'未配置'}</p>
    <label>时间 <input type="time" value={time} onChange={e=>T(e.target.value)}/></label>
    <label>时区 <input value={zone} onChange={e=>Z(e.target.value)}/></label>
    <button disabled={busy} onClick={()=>void post('/schedule',{time,zone,enabled:true})}>启用每日增量</button>
    <button disabled={busy||!schedule} onClick={()=>void post('/schedule',{time,zone,enabled:false})}>停用调度</button>
    <h3>任务与日志</h3>{data.tasks.map((task:any)=><article key={task.task_id}>
      <b>{task.kind} · {task.state}</b> <small>{task.task_id} · 尝试 {task.attempts}</small>
      <p>{task.error_code||''} {task.progress&&JSON.stringify(task.progress)}</p>
      {task.state==='queued'&&<button disabled={busy} onClick={()=>void post('/tasks/'+task.task_id+'/pause',{})}>暂停</button>}
      {task.state==='paused'&&<button disabled={busy} onClick={()=>void post('/tasks/'+task.task_id+'/resume',{})}>恢复</button>}
      {['queued','running','paused'].includes(task.state)&&<button disabled={busy} onClick={()=>void post('/tasks/'+task.task_id+'/cancel',{})}>取消</button>}
      {task.state==='failed'&&<button disabled={busy} onClick={()=>void post('/tasks/'+task.task_id+'/retry',{})}>重试</button>}
      <button onClick={()=>{X(expanded===task.task_id?'':task.task_id);if(expanded!==task.task_id)void inspect('/tasks/'+task.task_id+'/events')}}>结果详情</button>
      {expanded===task.task_id&&<pre>{JSON.stringify({result:task.result,events:detail?.events},null,2)}</pre>}
    </article>)}
    <h3>版本与备份</h3>{data.assets.version_page?.items.map((v:any)=><p key={v.version}>
      {v.version.slice(0,16)} · {v.active?'活动版本':'历史版本'} <button disabled={busy} onClick={()=>void inspectManifest(v.version)}>查看 Manifest 与导入血缘</button> {!v.active&&<>
      <button disabled={busy} onClick={()=>void inspect('/versions/compare?'+new URLSearchParams({before:v.version,after:data.assets.version_page.active_version}))}>比较当前版本</button>
      <button disabled={busy} onClick={()=>{if(window.confirm('切换 Raw 活动版本？历史版本将保留。'))submit('LOCAL_ACTIVATE',{version:v.version,expected_active_version:data.assets.version_page.active_version})}}>切换版本</button></>}</p>)}
    {manifest&&<section aria-label="版本 Manifest 与导入血缘"><h4>版本 Manifest 与导入血缘</h4><pre>{JSON.stringify(manifest,null,2)}</pre></section>}
    {detail?.before&&<pre>{JSON.stringify(detail,null,2)}</pre>}
    <button disabled={busy||!data.backup_enabled} onClick={()=>submit('LOCAL_BACKUP')}>创建独立备份</button>
    <label>备份 <select value={backup} onChange={e=>I(e.target.value)}><option value="">选择备份</option>
      {data.backups.items.map((v:any)=><option key={v.id} value={v.id}>{v.id}</option>)}</select></label>
    <button disabled={busy||!backup||!data.restore_enabled} onClick={()=>submit('LOCAL_RESTORE',{backup_id:backup})}>恢复到新目录</button>
    <h3>证据缺口</h3>
    <button disabled={busy||!asset} onClick={()=>void post('/evidence-gaps/refresh',{})}>生成并重新检查补证任务</button>
    {data.evidence_gaps.map((g:any)=><p key={g.dependency}>{g.dependency} · {g.status} · {g.requirement}</p>)}
    <button onClick={onOpenResearch}>打开研究范围工作台</button>
    <h3>数据库结构</h3>
    <label>结构视图 <select value={schemaKind} onChange={e=>{SchemaKind(e.target.value);Schema(null)}}>
      <option value="compare-raw">Raw 与源码比较</option><option value="compare-queue">运营队列与源码比较</option>
      <option value="raw-catalog">Raw Catalog</option><option value="raw-parquet">Parquet 分区结构</option>
      <option value="queue">运营队列</option><option value="source">源码定义</option>
    </select></label>
    <button disabled={busy} onClick={async()=>{B(true);E('');try{Schema(await request(base+'/schema/'+schemaKind))}
      catch(e){E(String(e))}finally{B(false)}}}>查看脱敏结构</button>
    {schema&&<pre>{JSON.stringify(schema,null,2)}</pre>}
  </section>;
}
