import { useEffect, useState } from 'react';
import { ExperimentalMarketView } from './ExperimentalMarketView';
import { LocalTdxSourceView } from './LocalTdxSourceView';

type Request = (path: string, body?: unknown, method?: string, signal?: AbortSignal) => Promise<any>;
type Capabilities = { local_tdx: string; experimental_enabled: boolean };

export function LocalMarketWorkspace({ baseUrl, request, theme }: { baseUrl: string; request: Request; theme: string }) {
  const [capabilities, setCapabilities] = useState<Capabilities | null>(null);
  const [error, setError] = useState('');
  const [attempt, retry] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    setCapabilities(null); setError('');
    fetch(baseUrl + '/runtime/health', { credentials: 'include', signal: AbortSignal.any([controller.signal, AbortSignal.timeout(5000)]) })
      .then(async response => {
        if (!response.ok) throw Error('HTTP ' + response.status);
        const result = await response.json();
        if (result.service !== 'quantstudio-market' || typeof result.experimental_enabled !== 'boolean') throw Error('服务能力信息不可用');
        if (!controller.signal.aborted) setCapabilities(result);
      }).catch(reason => { if (!controller.signal.aborted) setError(String(reason)); });
    return () => controller.abort();
  }, [baseUrl, attempt]);
  if (error) return <section role="alert">本地服务连接失败 · {error} <button onClick={() => retry(n => n + 1)}>重试连接</button></section>;
  if (!capabilities) return <p role="status">正在检查本地服务…</p>;
  return <>
    {capabilities.local_tdx === 'available'
      ? <LocalTdxSourceView request={request} theme={theme} />
      : <p role="status">本地 TDX 源目录{capabilities.local_tdx === 'unavailable' ? '不可访问' : '尚未配置'}</p>}
    {capabilities.experimental_enabled && <ExperimentalMarketView request={request} theme={theme} />}
  </>;
}
