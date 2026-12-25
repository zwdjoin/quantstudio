import { mockPrototypeAdapter, type DemoSecurity } from './prototype';
import type { SecurityMasterRecord, SecurityMasterService } from './securityMaster';

export type WatchlistItem = SecurityMasterRecord & { masterVersion: string; source: 'API' | 'SYNTHETIC / DEMO'; synthetic: true };
export type WatchlistSnapshot = {
  group: string; items: WatchlistItem[]; groups: Record<string, string[]>; revision: number;
  source: 'API' | 'SYNTHETIC / DEMO'; synthetic: true; masterVersion: string; receivedAt: string;
};
export interface WatchlistService {
  load(group?: string, signal?: AbortSignal): Promise<WatchlistSnapshot>;
  add(instrumentId: string, group?: string, signal?: AbortSignal): Promise<WatchlistSnapshot>;
  remove(instrumentId: string, group?: string, signal?: AbortSignal): Promise<WatchlistSnapshot>;
  move(instrumentId: string, toIndex: number, group?: string, signal?: AbortSignal): Promise<WatchlistSnapshot>;
}
export class WatchlistError extends Error {
  constructor(message: string, readonly status?: number, readonly code?: string) { super(message); this.name = 'WatchlistError'; }
}
export class WatchlistConflictError extends WatchlistError {
  constructor(message = '自选或工作区已被其他窗口修改，请重新读取后重试') { super(message, 409, 'PREFERENCE_CONFLICT'); this.name = 'WatchlistConflictError'; }
}
type Workspace = { instrument_id: string; start: string; end: string; as_of: string; price_view: string; anchor: string; theme: string; fields: string[]; groups: Record<string, string[]>; [key: string]: unknown };
type Preferences = { revision: number; workspace: Workspace | null };
type FetchLike = (input: RequestInfo | URL, init?: RequestInit) => Promise<Response>;
const seed: Workspace = { instrument_id: 'INS_SYN_00000', start: '1980-01-01', end: '2024-01-04', as_of: '2025-01-01T00:00:00Z', price_view: 'raw', anchor: '2024-01-04', theme: 'dark', fields: ['code', 'name', 'close', 'volume', 'history_count'], groups: { '我的自选': [] } };

async function listMaster(service: SecurityMasterService, on: string, signal?: AbortSignal) {
  const first = await service.search({ query: '', on, offset: 0, limit: 1000 }, signal);
  let records = [...first.records];
  while (records.length < first.totalCount) {
    const page = await service.search({ query: '', on, versionId: first.version, offset: records.length, limit: 1000 }, signal);
    if (page.version !== first.version || page.records.length === 0) throw new WatchlistError('证券主数据分页版本变化或未能前进');
    records = records.concat(page.records);
  }
  if (records.length !== first.totalCount) throw new WatchlistError('证券主数据数量与分页元数据不一致');
  return { records, version: first.version, synthetic: first.synthetic };
}
function mapItems(ids: string[], records: SecurityMasterRecord[], version: string, source: WatchlistSnapshot['source']): WatchlistItem[] {
  const byId = new Map(records.map(record => [record.instrumentId, record]));
  return ids.map(id => {
    const record = byId.get(id);
    if (!record) throw new WatchlistError(`自选标的 ${id} 不在当前证券主数据版本 ${version} 中`, undefined, 'MASTER_RECORD_MISSING');
    return { ...record, masterVersion: version, source, synthetic: true };
  });
}

export function createApiWatchlistService(options: { baseUrl?: string; fetchImpl?: FetchLike; getAuthorization?: () => string | undefined; securityMaster: SecurityMasterService; seedWorkspace?: Workspace; timeoutMs?: number } ): WatchlistService {
  const baseUrl = (options.baseUrl || 'http://127.0.0.1:8785').replace(/\/$/, '');
  const fetchImpl = options.fetchImpl || fetch;
  const seedWorkspace = options.seedWorkspace || seed;
  async function request<T>(path: string, init: RequestInit = {}, signal?: AbortSignal): Promise<T> {
    if (signal?.aborted) throw new WatchlistError('自选请求已取消');
    const controller = new AbortController(); const timer = setTimeout(() => controller.abort(), options.timeoutMs ?? 12000);
    const cancel = () => controller.abort(signal?.reason); signal?.addEventListener('abort', cancel, { once: true });
    try {
      const authorization = options.getAuthorization?.();
      const response = await fetchImpl(`${baseUrl}${path}`, { ...init, credentials: 'include', signal: controller.signal, headers: { ...(authorization ? { Authorization: authorization } : {}), ...(init.headers || {}) } });
      if (!response.ok) {
        const body = await response.json().catch(() => ({})) as { code?: string; detail?: string };
        if (response.status === 409 || body.code === 'PREFERENCE_CONFLICT') throw new WatchlistConflictError(body.code || body.detail);
        throw new WatchlistError(body.code || body.detail || `HTTP ${response.status}`, response.status, body.code);
      }
      return await response.json() as T;
    } catch (error) {
      if (error instanceof WatchlistError) throw error;
      if (signal?.aborted) throw new WatchlistError('自选请求已取消');
      if (controller.signal.aborted) throw new WatchlistError('自选 API 请求超时');
      throw new WatchlistError(error instanceof Error ? error.message : '自选 API 请求失败');
    } finally { clearTimeout(timer); signal?.removeEventListener('abort', cancel); }
  }
  async function read(signal?: AbortSignal) {
    const prefs = await request<Preferences>('/api/v1/preferences', {}, signal);
    if (!Number.isInteger(prefs.revision) || prefs.revision < 0) throw new WatchlistError('Preferences revision 无效');
    const workspace = prefs.workspace || structuredClone(seedWorkspace);
    if (!workspace.groups || typeof workspace.groups !== 'object' || Array.isArray(workspace.groups)) throw new WatchlistError('Preferences workspace.groups 结构无效');
    return { prefs: { revision: prefs.revision, workspace }, directory: await listMaster(options.securityMaster, workspace.as_of.slice(0, 10), signal) };
  }
  async function snapshot(group: string, signal?: AbortSignal): Promise<WatchlistSnapshot> {
    const { prefs, directory } = await read(signal);
    const ids = prefs.workspace.groups[group] || [];
    if (!Array.isArray(ids) || ids.some(id => typeof id !== 'string') || new Set(ids).size !== ids.length) throw new WatchlistError('Preferences 自选列表含重复或无效标识');
    return { group, items: mapItems(ids, directory.records, directory.version, 'API'), groups: prefs.workspace.groups, revision: prefs.revision, source: 'API', synthetic: true, masterVersion: directory.version, receivedAt: new Date().toISOString() };
  }
  async function mutate(group: string, change: (ids: string[]) => string[], signal?: AbortSignal) {
    for (let attempt = 0; attempt < 2; attempt++) {
      const { prefs, directory } = await read(signal);
      const current = prefs.workspace.groups[group] || [];
      const next = change([...current]);
      if (next.length > 1000 || new Set(next).size !== next.length) throw new WatchlistError('自选列表超过后端限制或包含重复证券', 422, 'GROUP_LIMIT_OR_DUPLICATE');
      if (next.some(id => !directory.records.some(record => record.instrumentId === id))) throw new WatchlistError('自选证券不在当前主数据版本中', 422, 'UNKNOWN_INSTRUMENT');
      if (next.length === current.length && next.every((id, index) => id === current[index])) return { group, items: mapItems(current, directory.records, directory.version, 'API'), groups: prefs.workspace.groups, revision: prefs.revision, source: 'API' as const, synthetic: true as const, masterVersion: directory.version, receivedAt: new Date().toISOString() };
      const workspace = { ...prefs.workspace, groups: { ...prefs.workspace.groups, [group]: next } };
      try {
        const saved = await request<Preferences>('/api/v1/preferences', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ expected_revision: prefs.revision, workspace }) }, signal);
        if (!Number.isInteger(saved.revision) || saved.revision <= prefs.revision || !saved.workspace) throw new WatchlistError('Preferences 写入回执 revision/workspace 无效');
        return { group, items: mapItems(next, directory.records, directory.version, 'API'), groups: saved.workspace.groups, revision: saved.revision, source: 'API' as const, synthetic: true as const, masterVersion: directory.version, receivedAt: new Date().toISOString() };
      } catch (error) { if (!(error instanceof WatchlistConflictError) || attempt === 1) throw error; }
    }
    throw new WatchlistConflictError();
  }
  return {
    async load(group = '我的自选', signal) { return snapshot(group, signal); },
    async add(instrumentId, group = '我的自选', signal) { return mutate(group, ids => ids.includes(instrumentId) ? ids : [...ids, instrumentId], signal); },
    async remove(instrumentId, group = '我的自选', signal) { return mutate(group, ids => ids.filter(id => id !== instrumentId), signal); },
    async move(instrumentId, toIndex, group = '我的自选', signal) { return mutate(group, ids => { const from = ids.indexOf(instrumentId); if (from < 0) return ids; const [id] = ids.splice(from, 1); ids.splice(Math.max(0, Math.min(toIndex, ids.length)), 0, id); return ids; }, signal); },
  };
}

function demoRecord(item: DemoSecurity): SecurityMasterRecord {
  return { instrumentId: item.id, issuerId: `DEMO-ISSUER-${item.id}`, exchange: item.market === '沪市' ? 'XSHG' : item.market === '深市' ? 'XSHE' : item.market, market: item.market, assetType: 'equity', timezone: 'Asia/Shanghai', listedOn: '2000-01-01', delistedOn: null, status: 'LISTED', code: item.code, name: item.name, aliases: [{ code: item.code, name: item.name, valid_from: '2000-01-01', valid_to: null }] };
}
export function createDemoWatchlistService(): WatchlistService {
  return {
    async load(group = '我的自选', signal) { if (signal?.aborted) throw new WatchlistError('自选请求已取消'); const [ids, securities] = await Promise.all([mockPrototypeAdapter.getWatchlist(), mockPrototypeAdapter.getSecurities()]); const records = securities.map(demoRecord); return { group, items: mapItems(ids, records, 'DEMO-2026.12', 'SYNTHETIC / DEMO'), groups: { [group]: ids }, revision: 0, source: 'SYNTHETIC / DEMO', synthetic: true, masterVersion: 'DEMO-2026.12', receivedAt: new Date().toISOString() }; },
    async add(instrumentId, group) { const ids = await mockPrototypeAdapter.getWatchlist(); await mockPrototypeAdapter.setWatchlist(ids.includes(instrumentId) ? ids : [...ids, instrumentId]); return this.load(group); },
    async remove(instrumentId, group) { const ids = await mockPrototypeAdapter.getWatchlist(); await mockPrototypeAdapter.setWatchlist(ids.filter(id => id !== instrumentId)); return this.load(group); },
    async move(instrumentId, toIndex, group) { const ids = await mockPrototypeAdapter.getWatchlist(); const from = ids.indexOf(instrumentId); if (from >= 0) { const [id] = ids.splice(from, 1); ids.splice(Math.max(0, Math.min(toIndex, ids.length)), 0, id); } await mockPrototypeAdapter.setWatchlist(ids); return this.load(group); },
  };
}
