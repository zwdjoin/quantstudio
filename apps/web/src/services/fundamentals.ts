import { mockPrototypeAdapter } from './prototype';

export type FundamentalFact = {
  instrumentId: string; issuerId: string; periodEnd: string; periodType: 'annual' | 'quarterly' | 'semiannual';
  accounting: string; statement: 'income' | 'balance' | 'cashflow'; scope: 'consolidated' | 'parent'; field: string;
  value: string | null; currency: string; unit: string; source: string; eventTime: string;
  publishedAt: string; availableAt: string; revision: number;
};
export type FundamentalsQuery = { instrumentId: string; version: string; asOf: string; start?: string; end?: string };
export type FundamentalsResult = { instrumentId: string; version: string; asOf: string; rows: FundamentalFact[]; source: 'API' | 'SYNTHETIC / DEMO'; license: string; quality: string; synthetic: true; receivedAt: string };
export interface FundamentalsService { query(input: FundamentalsQuery, signal?: AbortSignal): Promise<FundamentalsResult> }
export class FundamentalsError extends Error {
  constructor(message: string, readonly status?: number, readonly code?: string) { super(message); this.name = 'FundamentalsError'; }
}
type ApiFact = { instrument_id: string; issuer_id: string; period_end: string; period_type: string; accounting: string; statement: string; scope: string; field: string; value: string | null; currency: string; unit: string; source: string; event_time: string; published_at: string; available_at: string; revision: number };
type QueryEnvelope = { version: string; rows: ApiFact[]; returned_count: number; completeness: 'COMPLETE' };
type FetchLike = (input: RequestInfo | URL, init?: RequestInit) => Promise<Response>;
const fields: Record<string, string[]> = { income: ['revenue', 'net_income'], balance: ['assets', 'liabilities'], cashflow: ['operating_cashflow'] };
function parseTime(value: string, field: string) { const time = Date.parse(value); if (!Number.isFinite(time)) throw new FundamentalsError(`财务事实 ${field} 时间无效`); return time; }
function mapFact(row: ApiFact, input: FundamentalsQuery): FundamentalFact {
  if (row.instrument_id !== input.instrumentId || !/^\d{4}-\d{2}-\d{2}$/.test(row.period_end) || !['annual', 'quarterly', 'semiannual'].includes(row.period_type) || !['income', 'balance', 'cashflow'].includes(row.statement) || !['consolidated', 'parent'].includes(row.scope) || row.accounting !== 'CAS' || !fields[row.statement]?.includes(row.field)) throw new FundamentalsError('财务事实标识、报告期或字段契约无效');
  if (row.currency !== 'CNY' || !['CNY', 'CNY_1000'].includes(row.unit) || !row.source || typeof row.revision !== 'number' || !Number.isInteger(row.revision) || row.revision < 1) throw new FundamentalsError('财务事实单位、来源或修订字段无效');
  if (row.value !== null && (typeof row.value !== 'string' || !/^-?\d+(?:\.\d+)?$/.test(row.value))) throw new FundamentalsError('财务数值必须是规范十进制字符串或缺失');
  const published = parseTime(row.published_at, 'published_at'), available = parseTime(row.available_at, 'available_at'), event = parseTime(row.event_time, 'event_time'), cutoff = parseTime(input.asOf, 'as_of');
  if (published > available || available > cutoff || event > published) throw new FundamentalsError('返回财务事实违反披露/可用时间及 PIT 时点约束', undefined, 'PIT_VIOLATION');
  if (input.start && row.period_end < input.start || input.end && row.period_end > input.end) throw new FundamentalsError('财务事实报告期超出请求范围');
  return { instrumentId: row.instrument_id, issuerId: row.issuer_id, periodEnd: row.period_end, periodType: row.period_type as FundamentalFact['periodType'], accounting: row.accounting, statement: row.statement as FundamentalFact['statement'], scope: row.scope as FundamentalFact['scope'], field: row.field, value: row.value, currency: row.currency, unit: row.unit, source: row.source, eventTime: row.event_time, publishedAt: row.published_at, availableAt: row.available_at, revision: row.revision };
}
export function createApiFundamentalsService(options: { baseUrl?: string; fetchImpl?: FetchLike; getAuthorization?: () => string | undefined; timeoutMs?: number } = {}): FundamentalsService {
  const baseUrl = (options.baseUrl || 'http://127.0.0.1:8785').replace(/\/$/, ''); const fetchImpl = options.fetchImpl || fetch;
  return { async query(input, signal) {
    if (signal?.aborted) throw new FundamentalsError('基本面请求已取消');
    if (!/^[a-f0-9]{32}$/.test(input.version)) throw new FundamentalsError('基本面请求需要明确的数据版本');
    const controller = new AbortController(); const timer = setTimeout(() => controller.abort(), options.timeoutMs ?? 15000); const abort = () => controller.abort(signal?.reason); signal?.addEventListener('abort', abort, { once: true });
    try {
      const authorization = options.getAuthorization?.();
      const response = await fetchImpl(`${baseUrl}/api/v1/query`, { method: 'POST', credentials: 'include', signal: controller.signal, headers: { ...(authorization ? { Authorization: authorization } : {}), 'Content-Type': 'application/json' }, body: JSON.stringify({ version: input.version, dataset: 'facts', as_of: input.asOf, instruments: [input.instrumentId], ...(input.start ? { start: input.start } : {}), ...(input.end ? { end: input.end } : {}), limit: 10000 }) });
      if (!response.ok) { const body = await response.json().catch(() => ({})) as { code?: string; detail?: string }; throw new FundamentalsError(body.code || body.detail || `HTTP ${response.status}`, response.status, body.code); }
      const body = await response.json() as QueryEnvelope;
      if (!body || body.version !== input.version || !Array.isArray(body.rows) || body.returned_count !== body.rows.length || body.completeness !== 'COMPLETE') throw new FundamentalsError('基本面响应版本或完整性与请求不一致');
      const rows = body.rows.map(row => mapFact(row, input));
      return { instrumentId: input.instrumentId, version: body.version, asOf: input.asOf, rows, source: 'API', license: 'project-test-only', quality: 'VALIDATED_SYNTHETIC', synthetic: true, receivedAt: new Date().toISOString() };
    } catch (error) {
      if (error instanceof FundamentalsError) throw error;
      if (signal?.aborted) throw new FundamentalsError('基本面请求已取消');
      if (controller.signal.aborted) throw new FundamentalsError('基本面 API 请求超时');
      throw new FundamentalsError(error instanceof Error ? error.message : '基本面 API 请求失败');
    } finally { clearTimeout(timer); signal?.removeEventListener('abort', abort); }
  } };
}
function amountInCny(value: string) { const number = Number(value.replaceAll(',', '').match(/-?\d+(?:\.\d+)?/)?.[0]); if (!Number.isFinite(number)) return null; return String(Math.round(number * 100_000_000)); }
export function createDemoFundamentalsService(): FundamentalsService {
  return { async query(input, signal) {
    if (signal?.aborted) throw new FundamentalsError('基本面请求已取消');
    const records = await mockPrototypeAdapter.getSecurities(); const security = records.find(item => item.id === input.instrumentId);
    if (!security) return { instrumentId: input.instrumentId, version: 'DEMO-2026.12', asOf: input.asOf, rows: [], source: 'SYNTHETIC / DEMO', license: 'DEMO', quality: '演示数据', synthetic: true, receivedAt: new Date().toISOString() };
    const facts = await mockPrototypeAdapter.getFundamentals(input.instrumentId); const publishedAt = '2025-10-30T08:00:00Z', availableAt = '2025-10-30T08:05:00Z';
    const values: Array<[FundamentalFact['statement'], string, string | null]> = [['income', 'revenue', amountInCny(facts.revenue)], ['income', 'net_income', amountInCny(facts.netProfit)], ['cashflow', 'operating_cashflow', amountInCny(facts.cashFlow)]];
    const rows = Date.parse(availableAt) <= Date.parse(input.asOf) ? values.map(([statement, field, value]) => ({ instrumentId: input.instrumentId, issuerId: `DEMO-ISSUER-${security.id}`, periodEnd: '2025-09-30', periodType: 'quarterly' as const, accounting: 'DEMO', statement, scope: 'consolidated' as const, field, value, currency: 'CNY', unit: 'CNY', source: 'SYNTHETIC / DEMO', eventTime: publishedAt, publishedAt, availableAt, revision: 1 })) : [];
    return { instrumentId: input.instrumentId, version: 'DEMO-2026.12', asOf: input.asOf, rows: input.start || input.end ? rows.filter(row => (!input.start || row.periodEnd >= input.start) && (!input.end || row.periodEnd <= input.end)) : rows, source: 'SYNTHETIC / DEMO', license: 'DEMO', quality: '演示数据', synthetic: true, receivedAt: new Date().toISOString() };
  } };
}
