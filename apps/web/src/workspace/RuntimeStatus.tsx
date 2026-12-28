import { useEffect, useState } from 'react';

type Health = { service: string; status: string; center: string; version: string; data_mode: string; local_tdx: string; local_worker: string };

export function RuntimeStatus({ baseUrl, mode, onAuthenticated }: {
  baseUrl: string; mode: string; onAuthenticated: () => void;
}) {
  const [open, setOpen] = useState(false);
  const [health, setHealth] = useState<Health | null>(null);
  const [error, setError] = useState('');
  const [code, setCode] = useState('');
  const [attempt, retry] = useState(0);
  const [login, setLogin] = useState('');
  useEffect(() => {
    if (!open) return;
    let live = true;
    const controller = new AbortController();
    async function check() {
      try {
        const response = await fetch(baseUrl + '/runtime/health', { signal: AbortSignal.any([controller.signal, AbortSignal.timeout(4000)]), credentials: 'include' });
        if (!response.ok) throw Error('HTTP ' + response.status);
        const data = await response.json() as Health;
        if (data.service !== 'quantstudio-market') throw Error('服务类型不匹配');
        if (live) { setHealth(data); setError(''); }
      } catch (e) {
        if (live) { setHealth(null); setError(String(e)); }
      }
    }
    void check();
    const timer = setInterval(() => void check(), 5000);
    return () => { live = false; controller.abort(); clearInterval(timer); };
  }, [baseUrl, attempt, open]);
  async function enroll() {
    setLogin('连接中…');
    try {
      const response = await fetch(baseUrl + '/session', {
        method: 'POST', credentials: 'include', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ enrollment_code: code }), signal: AbortSignal.timeout(12000),
      });
      if (!response.ok) throw Error('HTTP ' + response.status + '；配对码可能已使用，请重启 API 获取新码');
      setCode(''); setLogin('已建立浏览器会话'); onAuthenticated();
    } catch (e) { setLogin(String(e)); }
  }
  return <div className="runtime-status">
    <button type="button" onClick={() => setOpen(!open)} aria-expanded={open}>运行状态</button>
    {open && <section aria-label="运行状态" style={{position:'absolute',zIndex:20,top:48,right:12,padding:16,background:'#172331',color:'#e5ecf3',border:'1px solid #526579',maxWidth:440}}>
      <p>Web：运行中 · 当前模式：{mode}</p>
      <p>API：{health ? '在线' : '离线'} · Center：{health?.center || '未知'}</p>
      <p>版本：{health?.version || '未知'}</p>
      <p>Local TDX：{health?.local_tdx || '未知'} · Worker：{health?.local_worker || '未知'}</p>
      {error && <p role="status">连接失败：{error}；每 5 秒重试</p>}
      <button onClick={() => retry(n => n + 1)}>重试连接</button>
      <form onSubmit={e => { e.preventDefault(); void enroll(); }}>
        <label>浏览器一次性配对码 <input type="password" autoComplete="off" value={code} onChange={e => setCode(e.target.value)} /></label>
        <button disabled={!code}>建立会话</button>
      </form>
      {login && <p role="status">{login}</p>}
    </section>}
  </div>;
}
