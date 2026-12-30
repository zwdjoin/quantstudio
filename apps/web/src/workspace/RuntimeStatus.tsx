import { useEffect, useState } from 'react';
import { RuntimeStatusPanel, type RuntimeHealth } from '../design-system/data-display/RuntimeStatusPanel';
import styles from '../design-system/data-display/data-display.module.css';

export function RuntimeStatus({ baseUrl, mode, onAuthenticated }: {
  baseUrl: string; mode: string; onAuthenticated: () => void;
}) {
  const [open, setOpen] = useState(false);
  const [health, setHealth] = useState<RuntimeHealth | null>(null);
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
        const response = await fetch(baseUrl + '/runtime/health', {
          signal: AbortSignal.any([controller.signal, AbortSignal.timeout(4000)]),
          credentials: 'include',
        });
        if (!response.ok) throw Error('HTTP ' + response.status);
        const data = await response.json() as RuntimeHealth;
        if (data.service !== 'quantstudio-market') throw Error('服务类型不匹配');
        if (live) { setHealth(data); setError(''); }
      } catch (e) {
        if (live && !controller.signal.aborted) { setHealth(null); setError(String(e)); }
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
        method: 'POST',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ enrollment_code: code }),
        signal: AbortSignal.timeout(12000),
      });
      if (!response.ok) throw Error('HTTP ' + response.status + '；配对码可能已使用，请重启 API 获取新码');
      setCode('');
      setLogin('已建立浏览器会话');
      onAuthenticated();
    } catch (e) {
      setLogin(String(e));
    }
  }

  return (
    <div className="runtime-status">
      <button type="button" onClick={() => setOpen(value => !value)} aria-expanded={open} aria-controls="runtime-status-details">
        运行状态
      </button>
      {open && (
        <section id="runtime-status-details" className={styles.runtimePopover} aria-label="运行状态">
          <RuntimeStatusPanel
            mode={mode}
            health={health}
            error={error}
            code={code}
            login={login}
            onCodeChange={setCode}
            onRetry={() => { setError(''); retry(value => value + 1); }}
            onEnroll={() => void enroll()}
          />
        </section>
      )}
    </div>
  );
}
