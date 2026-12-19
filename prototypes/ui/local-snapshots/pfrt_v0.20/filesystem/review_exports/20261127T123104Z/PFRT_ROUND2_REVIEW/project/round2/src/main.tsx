import React,{useEffect,useState} from 'react';
import {createRoot} from 'react-dom/client';
function App(){
 const [status,S]=useState('连接中');
 useEffect(()=>{
  let stopped=false,timer:ReturnType<typeof setTimeout>|undefined,ws:WebSocket|undefined,attempt=0,generation=0;
  const clientId=crypto.randomUUID(),base='http://127.0.0.1:8765',headers={Authorization:'Bearer <REDACTED_TOKEN>'};
  let pending:Record<string,unknown>[]=[],flushing=false;
  async function flush(){if(flushing)return;flushing=true;try{while(!stopped&&pending.length){try{const r=await fetch(base+'/api/v1/client-event',{method:'POST',headers:{...headers,'Content-Type':'application/json'},body:JSON.stringify(pending[0]),signal:AbortSignal.timeout(1500)});if(!r.ok)return;pending.shift()}catch{return}}}finally{flushing=false}}
  function emit(data:Record<string,unknown>){pending.push({client_id:clientId,native:!!(window as any).__TAURI_INTERNALS__,user_agent:navigator.userAgent,...data});void flush()}
  function retry(){if(stopped||timer!==undefined)return;const delay=Math.min(2000,200*2**Math.min(attempt++,4));emit({kind:'retry',attempt,delay_ms:delay});S('连接中断，自动重试 '+attempt);timer=setTimeout(()=>{timer=undefined;void connect()},delay)}
  async function connect(){
   const gen=++generation;
   try{
    const r=await fetch(base+'/api/v1/health',{headers,signal:AbortSignal.timeout(1500)});if(!r.ok)throw Error(String(r.status));const health=await r.json();
    // Every connection, including a new backend epoch, must acquire a fresh snapshot.
    const sr=await fetch(base+'/api/v1/snapshot',{headers,signal:AbortSignal.timeout(1500)});if(!sr.ok)throw Error(String(sr.status));const snapshot=await sr.json();if(stopped||gen!==generation)return;
    const epoch=snapshot.epoch;let sequence=snapshot.sequence;
    emit({kind:'snapshot',epoch,sequence,backend_pid:health.pid});
    ws=new WebSocket('ws://127.0.0.1:8765/api/v1/ws',['pfrt','synthetic-only']);
    ws.onmessage=ev=>{if(stopped||gen!==generation)return;const data=JSON.parse(ev.data);if(data.epoch!==epoch||data.sequence!==sequence+1){emit({kind:'gap',epoch,expected:sequence+1,actual:data.sequence});ws?.close();return}sequence=data.sequence;attempt=0;emit({kind:'connected',epoch,sequence,backend_pid:health.pid,rest:true,ws:true});S('REST / WebSocket 已连接 · 原生自动恢复正常')};
    ws.onclose=()=>{if(gen===generation)retry()};ws.onerror=()=>ws?.close();
   }catch{if(gen===generation)retry()}
  }
  void connect();return()=>{stopped=true;generation++;if(timer!==undefined)clearTimeout(timer);ws?.close();pending=[]};
 },[]);
 return <main style={{fontFamily:'sans-serif',padding:40}}><h1>PFRT M0.2 原生技术验证</h1><p>仅合成数据，无真实金融账户</p><pre>{status}</pre><p>连接中断后有界退避重试；重新连接先获取快照。</p></main>
}
createRoot(document.getElementById('root')!).render(<App/>);
