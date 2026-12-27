import type { DataManagementService, DataVersion } from './dataManagement';
export type QualityEvidence = { version: DataVersion; kind: 'version-metadata'; checkedAt: string };
export type QualityReport = { id?: string; dataset_version: string; source: string; calendar_version: string | null; calendar_status: string; coverage: number | null; expected: number; present: number; undetermined_days: number; suspended_days: number; not_updated_days: number; issue_counts: Record<string, number>; checked_at: string; rule_version: string; classification: string; [key: string]: unknown };
export type QualityReportRequest = { version: string; calendar_id: string; calendar_version: string; instrument_id: string; start: string; end: string; as_of: string };
export interface QCService {
  inspect(version: string, signal?: AbortSignal): Promise<QualityEvidence>;
  run(input: QualityReportRequest, signal?: AbortSignal): Promise<QualityReport>;
  list(version: string, signal?: AbortSignal): Promise<Array<{ id: string; checked_at: string }>>;
  get(id: string, signal?: AbortSignal): Promise<QualityReport>;
}
export function createApiQCService(data: DataManagementService, options: { baseUrl?: string; getAuthorization?: () => string | undefined; fetchImpl?: typeof fetch } = {}): QCService {
  const base = (options.baseUrl || 'http://127.0.0.1:8785').replace(/\/$/, '');
  async function request(path: string, init: RequestInit = {}, signal?: AbortSignal) {
    const authorization = options.getAuthorization?.();
    const response = await (options.fetchImpl || fetch)(base + '/api/v1/' + path, {
      ...init, credentials: 'include', signal: signal ? AbortSignal.any([signal, AbortSignal.timeout(15000)]) : AbortSignal.timeout(15000),
      headers: { ...(authorization ? { Authorization: authorization } : {}), ...init.headers },
    });
    if (!response.ok) { const body = await response.json().catch(() => ({})) as { code?: string; detail?: string }; throw Error(body.code || body.detail || `HTTP ${response.status}`); }
    return response.json();
  }
  return {
    async inspect(version, signal) {
      const found = (await data.versions(signal)).find(item => item.version === version);
      if (!found) throw Error('指定版本不在当前版本列表中');
      return { version: found, kind: 'version-metadata', checkedAt: new Date().toISOString() };
    },
    async run(input, signal) {
      const body = await request('data-center/quality/reports', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(input) }, signal);
      if (!body.report || body.report.dataset_version !== input.version || body.report.classification !== 'SYNTHETIC_CENTER') throw Error('质量报告响应来源或版本不匹配');
      return { id: body.id, ...body.report };
    },
    async list(version, signal) {
      const body = await request('data-center/quality/reports?' + new URLSearchParams({ version }), {}, signal);
      if (!Array.isArray(body.items) || body.items.some((item: any) => typeof item.id !== 'string' || typeof item.checked_at !== 'string')) throw Error('质量报告历史响应结构无效');
      return body.items;
    },
    async get(id, signal) {
      const report = await request('data-center/quality/reports/' + encodeURIComponent(id), {}, signal);
      if (!report || typeof report.dataset_version !== 'string' || report.classification !== 'SYNTHETIC_CENTER') throw Error('质量报告详情来源无效');
      return report;
    },
  };
}
