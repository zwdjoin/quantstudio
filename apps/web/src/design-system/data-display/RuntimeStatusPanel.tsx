import type { ComponentTone } from '../primitives';
import { Badge, Button, TextInput } from '../primitives';
import { ErrorState } from './ErrorState';
import styles from './data-display.module.css';

export interface RuntimeHealth {
  service: string;
  status: string;
  center: string;
  version: string;
  data_mode: string;
  local_tdx: string;
  local_worker: string;
}

export interface RuntimeStatusPanelProps {
  mode: string;
  health: RuntimeHealth | null;
  error: string;
  code: string;
  login: string;
  onCodeChange: (value: string) => void;
  onRetry: () => void;
  onEnroll: () => void;
}

function statusTone(value?: string): ComponentTone {
  const normalized = (value || '').trim().toLowerCase();
  if (['online', 'healthy', 'ready', 'running', 'available', 'enabled', 'ok', '在线', '正常', '运行中', '可用'].includes(normalized)) return 'success';
  if (['offline', 'error', 'failed', 'unavailable', 'disabled', '离线', '失败', '不可用'].includes(normalized)) return 'danger';
  if (['degraded', 'warning', 'stale', '降级', '警告', '过期'].includes(normalized)) return 'warning';
  return 'neutral';
}

function RuntimeRow({ label, value, fallback = '未知' }: { label: string; value?: string; fallback?: string }) {
  const display = value || fallback;
  return <div className={styles.runtimeRow}>
    <dt>{label}</dt>
    <dd><Badge tone={statusTone(value)}>{display}</Badge></dd>
  </div>;
}

export function RuntimeStatusPanel({
  mode,
  health,
  error,
  code,
  login,
  onCodeChange,
  onRetry,
  onEnroll,
}: RuntimeStatusPanelProps) {
  return (
    <div className={styles.runtimePanel} data-testid="runtime-status-panel">
      <div className={styles.runtimeHeading}>
        <div><strong>运行环境</strong><small>服务连接与本地能力</small></div>
        <Badge tone={health ? statusTone(health.status || 'online') : error ? 'danger' : 'info'} dot>{health ? health.status || 'API 在线' : error ? 'API 离线' : 'API 检查中'}</Badge>
      </div>
      <dl className={styles.runtimeRows}>
        <RuntimeRow label="Web" value="运行中" />
        <RuntimeRow label="当前模式" value={mode} />
        <RuntimeRow label="API Center" value={health?.center} />
        <RuntimeRow label="API 版本" value={health?.version} />
        <RuntimeRow label="Local TDX" value={health?.local_tdx} />
        <RuntimeRow label="Local Worker" value={health?.local_worker} />
      </dl>
      {error && <ErrorState title="运行状态连接失败" description={error} retryLabel="重试连接" onRetry={onRetry} compact />}
      <div className={styles.enrollment}>
        <TextInput
          label="浏览器一次性配对码"
          inputType="password"
          autoComplete="off"
          value={code}
          onChange={event => onCodeChange(event.currentTarget.value)}
          placeholder="输入本次会话配对码"
        />
        <Button size="sm" variant="primary" disabled={!code} loading={login === '连接中…'} onClick={onEnroll}>建立会话</Button>
      </div>
      {login && <p className={styles.runtimeMessage} role="status">{login}</p>}
    </div>
  );
}
