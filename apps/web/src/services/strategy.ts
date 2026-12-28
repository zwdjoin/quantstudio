export type BacktestDefinition = {
  version: string; instrumentId: string; start: string; end: string; asOf: string;
  formula: string; initialCash: string; quantity: number; commissionPerFill: string;
};
export type BacktestResult = {
  version: string; as_of: string; instrument_id: string; formula: string; formula_engine: string;
  price_view: string; initial_cash: string; quantity: number; commission_per_fill: string;
  cash: string; position: number; equity: string | null; status: string; model: string;
  synthetic: true; source: string; license: string; quality_status: string; coverage: string;
  fills: Array<{ side: string; fill_date: string; price: string; quantity: number; commission: string }>;
  orders: unknown[];
  equity_curve: Array<{ trade_date: string; equity: string | null; cash: string; position: number }>;
  limitations: string[];
};
export type BacktestRun = { id: string; name: string; status: string; started_at: string; completed_at: string; replay_of: string | null; definition: Record<string, unknown>; result: BacktestResult };
export type BacktestSummary = Pick<BacktestRun, 'id'|'name'|'status'|'started_at'|'completed_at'|'replay_of'> & { version: string; as_of: string; instrument_id: string; source: string; license: string };
export type LedgerAudit = { run_id:string; model:string; version:string; as_of:string; instrument_id:string; status:'PASS'|'FAIL'|'UNSUPPORTED'; sessions?:number; fills?:number; issues?:Array<{code:string;date?:string|null}>; reason?:string; limitations:string[] };
export interface StrategyService {
  readonly mode: 'API' | 'DEMO';
  list(signal?: AbortSignal): Promise<BacktestSummary[]>;
  get(id: string, signal?: AbortSignal): Promise<BacktestRun>;
  run(name: string, definition: BacktestDefinition, signal?: AbortSignal): Promise<BacktestRun>;
  replay(id: string, signal?: AbortSignal): Promise<{ replay: BacktestRun; matches_original: boolean }>;
  auditLedger(id:string,signal?:AbortSignal):Promise<LedgerAudit>;
}
export function createApiStrategyService(options: { baseUrl?: string; getAuthorization?: () => string | undefined; fetchImpl?: typeof fetch; timeoutMs?: number } = {}): StrategyService {
  const base = options.baseUrl || 'http://127.0.0.1:8785';
  async function request(path: string, method = 'GET', body?: unknown, signal?: AbortSignal): Promise<any> {
    const controller = new AbortController();
    const abort = () => controller.abort();
    if (signal?.aborted) throw Error('请求已取消');
    signal?.addEventListener('abort', abort, { once: true });
    const timer = setTimeout(abort, options.timeoutMs ?? 15000);
    try {
      const authorization = options.getAuthorization?.();
      const response = await (options.fetchImpl || fetch)(base + '/api/v1/backtest-runs' + path, {
        method, credentials: 'include', signal: controller.signal,
        headers: { ...(authorization ? { Authorization: authorization } : {}), ...(body ? { 'Content-Type': 'application/json' } : {}) },
        body: body ? JSON.stringify(body) : undefined,
      });
      const data = await response.json();
      if (!response.ok) throw Error(data.code || 'HTTP ' + response.status);
      return data;
    } catch (error) {
      if (signal?.aborted) throw Error('请求已取消');
      if (controller.signal.aborted) throw Error('回测请求超时，执行结果未知，请查询历史');
      throw error;
    } finally { clearTimeout(timer); signal?.removeEventListener('abort', abort); }
  }
  function validate(run: BacktestRun): BacktestRun {
    const r = run.result;
    if (!run.id || !r || r.synthetic !== true || r.source !== 'synthetic-m11' || r.license !== 'project-test-only' || r.quality_status !== 'VALIDATED_SYNTHETIC' || r.coverage !== 'VERSIONED_SYNTHETIC_DATASET_ONLY' || r.price_view !== 'raw' || r.version !== run.definition.version || r.instrument_id !== run.definition.instrument_id || Date.parse(r.as_of) !== Date.parse(String(run.definition.as_of))) throw Error('回测快照来源或上下文不匹配');
    return run;
  }
  return {
    mode: 'API',
    async list(signal) { return (await request('?limit=50', 'GET', undefined, signal)).runs; },
    async get(id, signal) { return validate(await request('/' + encodeURIComponent(id), 'GET', undefined, signal)); },
    async run(name, d, signal) {
      const definition = { version: d.version, instrument_id: d.instrumentId, start: d.start, end: d.end, as_of: d.asOf, formula: d.formula, initial_cash: d.initialCash, quantity: d.quantity, commission_per_fill: d.commissionPerFill };
      const run = validate(await request('', 'POST', { name, definition }, signal));
      if (run.result.version !== d.version || run.result.instrument_id !== d.instrumentId || run.result.formula !== d.formula) throw Error('回测响应与请求不匹配');
      return run;
    },
    async replay(id, signal) { const body = await request('/' + encodeURIComponent(id) + '/replay', 'POST', undefined, signal); return { replay: validate(body.replay), matches_original: body.matches_original }; },
    async auditLedger(id, signal) { return await request('/' + encodeURIComponent(id) + '/ledger-audit', 'GET', undefined, signal) as LedgerAudit; },
  };
}
