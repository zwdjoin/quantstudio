import { mockPrototypeAdapter, type DemoSecurity } from './prototype';

export type SecurityMasterAlias = { code: string; name: string; valid_from: string; valid_to: string | null };
export type SecurityMasterRecord = {
  instrumentId: string; issuerId: string; exchange: string; market: string; assetType: string;
  timezone: string; listedOn: string; delistedOn: string | null; status: string;
  code: string; name: string; aliases: SecurityMasterAlias[];
};
export type SecurityMasterResult = {
  records: SecurityMasterRecord[]; version: string; asOf: string; source: 'API' | 'SYNTHETIC / DEMO';
  quality: string; synthetic: boolean; totalCount: number; hasMore: boolean; receivedAt: string;
};
export type SecurityMasterQuery = { query: string; on: string; versionId?: string; offset?: number; limit?: number };
export interface SecurityMasterService { search(input: SecurityMasterQuery, signal?: AbortSignal): Promise<SecurityMasterResult>; authenticate?(enrollmentCode: string, signal?: AbortSignal): Promise<void> }

export class SecurityMasterError extends Error {
  constructor(message: string, readonly status?: number, readonly code?: string) { super(message); this.name = 'SecurityMasterError'; }
}

type MasterRow = { instrument_id: string; issuer_id: string; exchange: string; market: string; asset_type: string; timezone: string; listed_on: string; delisted_on: string | null; status: string; aliases: SecurityMasterAlias[] };
type MasterEnvelope = { version: string; rows: MasterRow[]; total_count: number; has_more: boolean; completeness: 'COMPLETE' | 'PARTIAL' };
type FetchLike = (input: RequestInfo | URL, init?: RequestInit) => Promise<Response>;

export function createApiSecurityMasterService(options: { baseUrl?: string; fetchImpl?: FetchLike; getAuthorization?: () => string | undefined; timeoutMs?: number; allowWebEnrollment?: boolean } = {}): SecurityMasterService {
  const baseUrl = (options.baseUrl || 'http://127.0.0.1:8785').replace(/\/$/, '');
  const fetchImpl = options.fetchImpl || fetch;
  const service: SecurityMasterService = {
    ...(options.allowWebEnrollment === false ? {} : { authenticate: async (enrollmentCode: string, signal?: AbortSignal) => {
      if (signal?.aborted) throw new SecurityMasterError('请求已取消');
      const response = await fetchImpl(`${baseUrl}/session`, { method: 'POST', credentials: 'include', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ enrollment_code: enrollmentCode }), signal: signal || AbortSignal.timeout(options.timeoutMs ?? 12000) });
      if (!response.ok) { const payload = await response.json().catch(() => ({})) as { code?: string; detail?: string }; throw new SecurityMasterError(payload.code || payload.detail || `HTTP ${response.status}`, response.status, payload.code); }
      const payload = await response.json() as { authenticated?: boolean; expires_seconds?: number };
      if (payload.authenticated !== true || typeof payload.expires_seconds !== 'number') throw new SecurityMasterError('会话响应结构不符合契约');
    } }),
    async search(input, signal) {
      if (signal?.aborted) throw new SecurityMasterError('请求已取消');
      const params = new URLSearchParams({ on: input.on, search: input.query, offset: String(input.offset ?? 0), limit: String(input.limit ?? 50) });
      if (input.versionId) params.set('version_id', input.versionId);
      const controller = new AbortController();
      const timeout = setTimeout(() => controller.abort(new DOMException('Request timed out', 'TimeoutError')), options.timeoutMs ?? 12000);
      const abort = () => controller.abort(signal?.reason);
      signal?.addEventListener('abort', abort, { once: true });
      try {
        const authorization = options.getAuthorization?.();
        const response = await fetchImpl(`${baseUrl}/api/v1/master?${params}`, { credentials: 'include', signal: controller.signal, headers: authorization ? { Authorization: authorization } : undefined });
        if (!response.ok) {
          const payload = await response.json().catch(() => ({})) as { code?: string; detail?: string };
          throw new SecurityMasterError(payload.code || payload.detail || `HTTP ${response.status}`, response.status, payload.code);
        }
        const body = await response.json() as MasterEnvelope;
        if (!body || !/^[a-f0-9]{32}$/.test(body.version) || !Array.isArray(body.rows) || !Number.isInteger(body.total_count) || typeof body.has_more !== 'boolean' || !['COMPLETE', 'PARTIAL'].includes(body.completeness) || body.rows.some(row => !row || typeof row.instrument_id !== 'string' || typeof row.issuer_id !== 'string' || !Array.isArray(row.aliases))) throw new SecurityMasterError('主数据响应结构不符合契约');
        const on = input.on;
        const records = body.rows.map(row => {
          const activeAlias = row.aliases.find(alias => alias.valid_from <= on && (alias.valid_to === null || on < alias.valid_to));
          return { instrumentId: row.instrument_id, issuerId: row.issuer_id, exchange: row.exchange, market: row.market, assetType: row.asset_type, timezone: row.timezone, listedOn: row.listed_on, delistedOn: row.delisted_on, status: row.status, aliases: row.aliases, code: activeAlias?.code || '—', name: activeAlias?.name || row.instrument_id };
        });
        return { records, version: body.version, asOf: on, source: 'API', quality: 'VALIDATED_SYNTHETIC（后端路由限制）', synthetic: true, totalCount: body.total_count, hasMore: body.has_more, receivedAt: new Date().toISOString() };
      } catch (error) {
        if (error instanceof SecurityMasterError) throw error;
        if (controller.signal.aborted) throw new SecurityMasterError(signal?.aborted ? '请求已取消' : '证券主数据请求超时或中断');
        throw new SecurityMasterError(error instanceof Error ? error.message : '证券主数据请求失败');
      } finally {
        clearTimeout(timeout); signal?.removeEventListener('abort', abort);
      }
    },
  };
  return service;
}

function marketToExchange(market: string) { return market === '沪市' ? 'XSHG' : market === '深市' ? 'XSHE' : market; }
export function createDemoSecurityMasterService(adapter = mockPrototypeAdapter): SecurityMasterService {
  return {
    async search(input, signal) {
      if (signal?.aborted) throw new SecurityMasterError('请求已取消');
      const found: DemoSecurity[] = await adapter.searchSecurities(input.query);
      const records = found.slice(input.offset ?? 0, (input.offset ?? 0) + (input.limit ?? 50)).map(item => ({
        instrumentId: item.id, issuerId: `DEMO-ISSUER-${item.id}`, exchange: marketToExchange(item.market), market: item.market,
        assetType: 'equity', timezone: 'Asia/Shanghai', listedOn: input.on, delistedOn: null, status: 'LISTED',
        code: item.code, name: item.name, aliases: [{ code: item.code, name: item.name, valid_from: input.on, valid_to: null }],
      }));
      return { records, version: 'DEMO-2026.12', asOf: input.on, source: 'SYNTHETIC / DEMO', quality: '演示数据', synthetic: true, totalCount: found.length, hasMore: (input.offset ?? 0) + records.length < found.length, receivedAt: new Date().toISOString() };
    },
  };
}
