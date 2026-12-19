// Synthetic-only native telemetry; no account, file query or backend privileges.
const api=(window as any).__TAURI__;
if(api){let count=0;const samples:unknown[]=[];const t=setInterval(()=>{const m=(window as any).m03;if(m)samples.push(m);if(++count===20){clearInterval(t);void api.core.invoke('record_metrics',{payload:JSON.stringify({scope:'native WebView; synthetic 1Hz; no interaction automation',samples,canvas_count:document.querySelectorAll('canvas').length,status:samples.length>=10?'LOCAL_OBSERVED':'FAIL'})})}},1000)}
export {};
