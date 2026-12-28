export type DataVersion = { version: string; source: string; license: string; quality_status: string; synthetic: boolean };
export type UploadReceipt = { input_sha256: string; version: string; active_version: string; source: string; license: string; quality_status: string; imported_rows: number; idempotent_replay: boolean; synthetic: boolean };
export type DataCalendar = { calendar_id: string; version: string; market: string; asset_type: string; start: string; end: string; evidence_status: string };
export interface DataManagementService {
  readonly mode: 'API';
  versions(signal?: AbortSignal): Promise<DataVersion[]>;
  calendars(signal?: AbortSignal): Promise<DataCalendar[]>;
  upload(kind: 'preview' | 'imports', bytes: ArrayBuffer, asOf: string, signal?: AbortSignal): Promise<Response>;
}
export function createDataManagementService(options: { baseUrl?: string; getAuthorization?: () => string | undefined; fetchImpl?: typeof fetch } = {}): DataManagementService {
  const base = options.baseUrl || 'http://127.0.0.1:8785';
  async function request(path: string, init: RequestInit, signal?: AbortSignal) {
    const authorization = options.getAuthorization?.();
    const timeout = AbortSignal.timeout(15000);
    return (options.fetchImpl || fetch)(base + '/api/v1/' + path, {
      ...init, credentials: 'include', signal: signal ? AbortSignal.any([signal, timeout]) : timeout,
      headers: { ...(authorization ? { Authorization: authorization } : {}), ...init.headers },
    });
  }
  return {
    mode: 'API',
    async versions(signal) {
      const response = await request('versions?limit=100', {}, signal);
      if (!response.ok) throw Error('版本查询失败 HTTP ' + response.status);
      const body = await response.json();
      if (!Array.isArray(body.versions) || body.returned_count !== body.versions.length ||
          body.versions.some((v: DataVersion) => !v.version || v.synthetic !== true || v.source !== 'synthetic-m11' || v.license !== 'project-test-only' || v.quality_status !== 'VALIDATED_SYNTHETIC')) throw Error('版本来源或质量范围不匹配');
      return body.versions;
    },
    async calendars(signal) {
      const response = await request('data-center/calendars', {}, signal);
      if (!response.ok) throw Error('交易日历查询失败 HTTP ' + response.status);
      const body = await response.json();
      if (!Array.isArray(body.items) || body.items.some((item: DataCalendar) => !item.calendar_id || !item.version || !item.market || !item.asset_type || !item.start || !item.end || !item.evidence_status)) throw Error('交易日历响应结构无效');
      return body.items;
    },
    async upload(kind, bytes, asOf, signal) {
      return request(kind, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-As-Of': asOf }, body: bytes }, signal);
    },
  };
}
