from pathlib import Path
r=Path('/Users/zwd/work/project/qc/qc技术验证/pfrt_v0.30')
p=r/'.gitignore';p.write_text(p.read_text()+'\n# M1.2 independent native builds, runtime credentials and persisted synthetic data\n.m12/\n')
p=r/'backend/src/pfrt/market/configuration.py';s=p.read_text().replace(' def save(self,workspace,expected):',' def save(self,workspace,expected):\n  from pfrt.datasets.model import day,utc\n  day(workspace.start);day(workspace.end);utc(workspace.as_of)\n  if workspace.start>workspace.end:raise ValueError("DATE_RANGE")\n  if workspace.price_view=="adjusted":day(workspace.anchor)\n  allowed={"code","name","close","volume","turnover","history_count","status","exchange"}\n  if not workspace.fields or len(workspace.fields)!=len(set(workspace.fields)) or not set(workspace.fields)<=allowed:raise ValueError("FIELD_SELECTION")\n  if not workspace.groups or any(not name.strip() or len(name)>40 for name in workspace.groups):raise ValueError("GROUP_NAME")');p.write_text(s)
p=r/'backend/src/pfrt/market/api.py';s=p.read_text().replace(' instrument_id:str\n',' instrument_id:str=Field(min_length=1,max_length=80)\n').replace(' start:str\n',' start:str=Field(min_length=10,max_length=10)\n').replace(' end:str\n',' end:str=Field(min_length=10,max_length=10)\n').replace(' as_of:str\n',' as_of:str=Field(min_length=20,max_length=40)\n')
s=s.replace('  async with semaphore:\n   return await asyncio.get_running_loop().run_in_executor(pool,fn)','  try:await asyncio.wait_for(semaphore.acquire(),timeout=.2)\n  except asyncio.TimeoutError:raise HTTPException(503,"CAPACITY_LIMIT")\n  try:return await asyncio.get_running_loop().run_in_executor(pool,fn)\n  finally:semaphore.release()')
s=s.replace("q=quotes.get(x['instrument_id']);a=x['aliases'][-1];directory.append", "q=quotes.get(x['instrument_id']);on=__import__('datetime').datetime.fromisoformat(utc(as_of)).astimezone(__import__('zoneinfo').ZoneInfo(x['timezone'])).date().isoformat();a=next((a for a in x['aliases'] if a['valid_from']<=on and (a['valid_to'] is None or on<a['valid_to'])),{'code':'未上市/无历史代码','name':x['instrument_id']});directory.append")
p.write_text(s)
p=r/'apps/web/src/main.tsx';s=p.read_text().replace("const timeout=setTimeout(()=>abort.abort(),15000)","let timedOut=false;const timeout=setTimeout(()=>{timedOut=true;abort.abort()},15000)").replace("if(g===generation.current&&!abort.signal.aborted)E(String(e));else probe.aborted++", "if(g===generation.current&&(timedOut||!abort.signal.aborted))E(timedOut?'后台请求超时，请重试':String(e));else probe.aborted++")
s=s.replace("fields:x.fields.includes(k)?x.fields.filter(a=>a!==k):[...x.fields,k]", "fields:x.fields.includes(k)?(x.fields.length>1?x.fields.filter(a=>a!==k):x.fields):[...x.fields,k]")
s=s.replace('＋组</button></div>','＋组</button><button onClick={()=>{if(Object.keys(cfg.groups).length>1){const groups={...cfg.groups};delete groups[group];C(x=>({...x,groups}));Group(Object.keys(groups)[0])}}}>删除组</button></div>')
s=s.replace('<a href="https://www.tradingview.com/">','<a href="https://www.tradingview.com/" onClick={e=>e.preventDefault()}>')
p.write_text(s)
p=r/'apps/desktop/tauri.conf.json';import json;d=json.loads(p.read_text());d['app']['withGlobalTauri']=True;d['app']['windows'][0].update(width=1440,height=920,title='PFRT 专业行情 · 合成数据评审');d['app']['security']['csp']="default-src 'self'; style-src 'self' 'unsafe-inline'; connect-src 'self' ipc: http://ipc.localhost http://127.0.0.1:8785";p.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n')
p=r/'apps/desktop/src/main.rs';p.write_text('''// Session IPC is limited to the bundled main WebView; no filesystem/shell commands.
#[tauri::command]
fn market_session(webview: tauri::WebviewWindow) -> Result<String,String> {
    if webview.label() != "main" || !webview.url().map_err(|_| "url")?.as_str().starts_with("tauri://localhost/") { return Err("untrusted origin".into()); }
    let token = std::env::var("PFRT_NATIVE_TOKEN").map_err(|_| "session unavailable")?;
    if token.len() < 32 { return Err("invalid session".into()); }
    Ok(token)
}
fn main() {
    tauri::Builder::default()
        .invoke_handler(tauri::generate_handler![market_session])
        .run(tauri::generate_context!())
        .expect("PFRT shell failed");
}
''')
