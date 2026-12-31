import { test as base, expect } from '@playwright/test';
import { writeFile } from 'node:fs/promises';
import { createHash } from 'node:crypto';

const version = 'a'.repeat(32);
const instrumentId = 'INS_SYN_00001';
const asOf = '2025-01-01T07:00:00Z';
const record = { instrument_id: instrumentId, issuer_id: 'ISS_SYN_00001', exchange: 'XSHG', market: 'CN', asset_type: 'equity', timezone: 'Asia/Shanghai', listed_on: '2016-01-01', delisted_on: null, status: 'LISTED', aliases: [{ code: '600519', name: '合成证券一号', valid_from: '2016-01-01', valid_to: null }] };
const bars = ['2024-01-02', '2024-01-03', '2024-01-04'].map((trade_date, index) => ({ instrument_id: instrumentId, period: '1d', trade_date, open: `${10 + index}`, high: `${11 + index}`, low: `${9 + index}`, close: `${10.5 + index}`, volume: '100', turnover: '1000', status: 'TRADING', source: 'synthetic-m11', currency: 'CNY', quality: 'VALID', event_time: `${trade_date}T07:00:00Z`, available_at: asOf, revision: 1 }));

type State = { calls: Array<{ method: string; path: string; body: any; query: Record<string, string> }>; preferences: any; screens: any[]; runs: any[]; factors: any[]; backtests: any[]; reports: any[]; failNextBars: boolean; importVersion: string | null; importRows: any[] };
type BrowserDiagnostics = { console: Array<{ type: string; text: string }>; pageErrors: string[]; failedRequests: Array<{ url: string; error: string | undefined }>; requests: Array<{ method: string; url: string; body: string | null }>; responses: Array<{ status: number; url: string; body: string }>; pendingBodies: Promise<void>[] };
const test = base.extend<{ browserDiagnostics: BrowserDiagnostics }>({
  browserDiagnostics: [async ({ page }, use, testInfo) => {
    const diagnostics: BrowserDiagnostics = { console: [], pageErrors: [], failedRequests: [], requests: [], responses: [], pendingBodies: [] };
    page.on('console', message => diagnostics.console.push({ type: message.type(), text: message.text() }));
    page.on('pageerror', error => diagnostics.pageErrors.push(String(error)));
    page.on('requestfailed', request => diagnostics.failedRequests.push({ url: request.url(), error: request.failure()?.errorText }));
    page.on('request', request => {
      if (new URL(request.url()).pathname.startsWith('/api/v1/')) diagnostics.requests.push({ method: request.method(), url: request.url(), body: request.postData()?.slice(0, 16_384) ?? null });
    });
    page.on('response', response => {
      if (!new URL(response.url()).pathname.startsWith('/api/v1/')) return;
      const entry = { status: response.status(), url: response.url(), body: '' };
      diagnostics.responses.push(entry);
      diagnostics.pendingBodies.push(response.text().then(body => { entry.body = body.slice(0, 16_384); }).catch(error => { entry.body = `unavailable: ${String(error)}`; }));
    });
    await use(diagnostics);
    await Promise.allSettled(diagnostics.pendingBodies);
    const { pendingBodies: _pendingBodies, ...report } = diagnostics;
    const diagnosticsPath = testInfo.outputPath('browser-console-and-api-diagnostics.json');
    await writeFile(diagnosticsPath, JSON.stringify(report, null, 2));
    await testInfo.attach('browser-console-and-api-diagnostics', { path: diagnosticsPath, contentType: 'application/json' });
  }, { auto: true }],
});

async function installBusinessApi(page: import('@playwright/test').Page): Promise<State> {
  const state: State = { calls: [], preferences: { revision: 0, workspace: null }, screens: [], runs: [], factors: [], backtests: [], reports: [], failNextBars: false, importVersion: null, importRows: [] };
  await page.route('http://127.0.0.1:8785/**', async route => {
    const request = route.request(); const url = new URL(request.url()); const method = request.method();
    let body: any = undefined; try { body = request.postDataJSON(); } catch { /* requests without JSON have no body */ }
    state.calls.push({ method, path: url.pathname, body, query: Object.fromEntries(url.searchParams.entries()) });
    const json = (value: unknown, status = 200) => route.fulfill({ status, contentType: 'application/json', body: JSON.stringify(value) });
    if (url.pathname === '/api/v1/preferences' && method === 'GET') return json(state.preferences);
    if (url.pathname === '/api/v1/preferences' && method === 'PUT') { state.preferences = { revision: state.preferences.revision + 1, workspace: body.workspace }; return json(state.preferences); }
    if (url.pathname.startsWith('/api/v1/bootstrap')) return json({ version, source: 'synthetic-m11', instruments: [{ ...record, close: '10.5', volume: '100', turnover: '1000', history_count: bars.length }], history_rows: bars.length });
    if (url.pathname === '/api/v1/versions') return json({ versions: [{ version, source: 'synthetic-m11', license: 'project-test-only', quality_status: 'VALIDATED_SYNTHETIC', synthetic: true }], returned_count: 1 });
    if (url.pathname === '/api/v1/master') return json({ version: url.searchParams.get('version_id') || version, rows: [record], offset: 0, limit: 50, total_count: 1, returned_count: 1, has_more: false, completeness: 'COMPLETE' });
    if (url.pathname === '/api/v1/bars' && method === 'POST') {
      if (state.failNextBars) { state.failNextBars = false; return json({ detail: 'synthetic bars outage' }, 503); }
      const datasetRows = body.version === state.importVersion ? state.importRows : bars; const selectedRows = datasetRows.filter(row => row.trade_date >= body.start && row.trade_date <= body.end); return json({ version: body.version, source: 'synthetic-m11', quality: 'VALIDATED_SYNTHETIC', synthetic: true, as_of: body.as_of, price_view: body.price_view, rows: selectedRows, returned_count: selectedRows.length, completeness: 'COMPLETE' });
    }
    if (url.pathname === '/api/v1/preview' && method === 'POST') { const input = request.postDataBuffer() || Buffer.alloc(0); const input_sha256 = createHash('sha256').update(input).digest('hex'); state.importRows = [{ instrument_id: instrumentId, period: '1d', trade_date: '2024-01-05', open: '13', high: '14', low: '12', close: '13.5', volume: '200', turnover: '2700', status: 'TRADING', source: 'synthetic-m11', currency: 'CNY', quality: 'VALID', event_time: '2024-01-05T07:00:00Z', available_at: '2025-01-02T07:00:00Z', revision: 1 }]; return json({ input_sha256, source: 'synthetic-m11', license: 'project-test-only', price_mode: 'raw', rows: state.importRows, quarantined: [], synthetic: true }); }
    if (url.pathname === '/api/v1/imports' && method === 'POST') { const input = request.postDataBuffer() || Buffer.alloc(0); const input_sha256 = createHash('sha256').update(input).digest('hex'); state.importVersion = 'c'.repeat(32); return json({ input_sha256, version: state.importVersion, active_version: state.importVersion, source: 'synthetic-m11', license: 'project-test-only', quality_status: 'VALIDATED_SYNTHETIC', imported_rows: state.importRows.length, idempotent_replay: false, synthetic: true }); }
    if (url.pathname === '/api/v1/calendar') return json({ version, sessions: Object.fromEntries(bars.map(row => [row.trade_date, [['09:30', '15:00']]])), previous: null, next: null });
    if (url.pathname === '/api/v1/indicators/evaluate') return json({ version: body.version, instrument_id: body.instrument_id, as_of: body.as_of, formula: body.formula, dates: bars.map(row => row.trade_date), values: [null, 11, 12], returned_count: 3 });
    if (url.pathname === '/api/v1/query' && method === 'POST') return json({ version: body.version, rows: [], returned_count: 0, completeness: 'COMPLETE' });
    if (url.pathname === '/api/v1/data-operations') return json({ enabled: true, scheduling: { workers: [{ recent: true }], schedules: [] }, tasks: [{ task_id: 'task-fixture-1', kind: 'LOCAL_QUALITY', state: 'completed', attempts: 1 }], assets: { datasets: [{ version, quality: { status: 'VALIDATED_SYNTHETIC' } }], version_page: { items: [], active_version: null } }, source: { display_name: 'Playwright synthetic source', accept_new_tasks: false }, backups: { items: [] }, evidence_gaps: [], notifications: [] });
    if (url.pathname === '/api/v1/data-center/overview') return json({ enabled: true, source_count: 1, dataset_count: 1, raw_dataset_count: 1, version_count: 1, recent_failed_runs: 0, latest: { version } });
    if (url.pathname === '/api/v1/data-center/sources' || url.pathname === '/api/v1/data-center/providers' || url.pathname === '/api/v1/data-center/provider-versions') return json({ items: [] });
    if (url.pathname === '/api/v1/data-center/backups') return json({ items: [], backup_enabled: false, restore_enabled: false, worker_enabled: false });
    if (url.pathname === '/api/v1/data-center/worker') return json({ enabled: false, running: false, configured: false, queue: { total: 0, states: {}, expired_leases: 0 } });
    if (url.pathname === '/api/v1/data-center/versions') return json({ items: [], total: 0, active_version: null });
    if (url.pathname === '/api/v1/data-center/calendars') return json({ items: [{ calendar_id: 'calendar-fixture', version: 'calendar-v1', market: 'XSHG', asset_type: 'equity', start: '2024-01-02', end: '2024-01-04', evidence_status: 'SYNTHETIC' }] });
    if (url.pathname === '/api/v1/local-day' && method === 'GET') return json({ version: 'd'.repeat(64), records: 4, quarantined: 1, files: 1, partitions: 1 });
    if (url.pathname === '/api/v1/local-day/quality' && method === 'GET') return json({ version: 'd'.repeat(64), unit_status: 'UNKNOWN', pit_eligible: false, quality: { input_records: 5, candidate_records: 4, rejected_records: 1, reasons: { UNKNOWN_UNIT: 1 } } });
    if (url.pathname === '/api/v1/local-day/tasks' && method === 'GET') return json({ tasks: [], total: 0 });
    if (url.pathname === '/api/v1/data-center/quality/reports' && method === 'GET') return json({ items: state.reports.map(report => ({ id: report.id, checked_at: report.checked_at })) });
    if (url.pathname === '/api/v1/data-center/quality/reports' && method === 'POST') { const report = { dataset_version: body.version, source: 'synthetic-m11', calendar_version: body.calendar_version, calendar_status: 'SYNTHETIC', coverage: 1, expected: 3, present: 3, undetermined_days: 0, suspended_days: 0, not_updated_days: 0, issue_counts: {}, checked_at: '2026-12-28T00:00:00Z', rule_version: 'fixture-rule-v1', classification: 'SYNTHETIC_CENTER', request_context: body }; const result = { id: 'qc-fixture-1', ...report }; state.reports.unshift(result); return json({ id: result.id, report }); }
    if (url.pathname.startsWith('/api/v1/data-center/quality/reports/')) return json(state.reports.find(item => item.id === decodeURIComponent(url.pathname.split('/').at(-1) || '')) || {}, state.reports.length ? 200 : 404);
    if (url.pathname === '/api/v1/screens' && method === 'GET') return json({ screens: state.screens, count: state.screens.length });
    if (url.pathname === '/api/v1/screen' && method === 'POST') return json({ version: body.version, source: 'synthetic-m11', license: 'project-test-only', quality_status: 'VALIDATED_SYNTHETIC', synthetic: true, coverage: 'VERSIONED_SYNTHETIC_DATASET_ONLY', as_of: body.as_of, effective_on: body.effective_on, price_view: body.price_view, anchor: body.price_view === 'adjusted' ? body.anchor : null, combine: body.combine, conditions: body.conditions, returned_count: 1, completeness: 'COMPLETE', missing_policy: 'No imputation', rows: [{ instrument_id: instrumentId, issuer_id: 'ISS_SYN_00001', exchange: 'XSHG', asset_type: 'equity', code: '600519', name: '合成证券一号', close: '12', sma3: '11', revenue: null, revenue_unit: 'CNY', history_date: body.effective_on, revenue_period: null }] });
    if (url.pathname === '/api/v1/screens' && method === 'POST') { const item = { id: 'screen-fixture-1', name: body.name, definition: body.definition, revision: 1, created_at: '2026-12-28T00:00:00Z', updated_at: '2026-12-28T00:00:00Z' }; state.screens.unshift(item); return json(item); }
    if (url.pathname === '/api/v1/research-runs' && method === 'GET') return json({ runs: state.runs.map(item => ({ id: item.id, name: item.name, status: 'COMPLETED', started_at: item.started_at, completed_at: item.completed_at, replay_of: null, version: item.definition.version, as_of: item.definition.as_of, effective_on: item.definition.effective_on, price_view: item.definition.price_view, source: 'synthetic-m11', license: 'project-test-only', coverage: 'VERSIONED_SYNTHETIC_DATASET_ONLY', synthetic: true })), has_more: false });
    if (url.pathname === '/api/v1/research-runs' && method === 'POST') { const item = { id: 'research-fixture-1', name: body.name, status: 'COMPLETED', started_at: '2026-12-28T00:00:00Z', completed_at: '2026-12-28T00:00:01Z', replay_of: null, definition: body.definition, result: { version: body.definition.version, source: 'synthetic-m11', license: 'project-test-only', quality_status: 'VALIDATED_SYNTHETIC', coverage: 'VERSIONED_SYNTHETIC_DATASET_ONLY', as_of: body.definition.as_of, effective_on: body.definition.effective_on, price_view: body.definition.price_view, anchor: null, combine: body.definition.combine, conditions: body.definition.conditions, returned_count: 1, completeness: 'COMPLETE', missing_policy: 'No imputation', rows: [{ instrument_id: instrumentId, issuer_id: 'ISS_SYN_00001', exchange: 'XSHG', asset_type: 'equity', code: '600519', name: '合成证券一号', close: '12', sma3: '11', revenue: null, revenue_unit: 'CNY', history_date: body.definition.effective_on, revenue_period: null }], synthetic: true } }; state.runs.unshift(item); return json(item); }
    if (url.pathname.startsWith('/api/v1/research-runs/')) return json(state.runs.find(item => item.id === url.pathname.split('/').at(-1)) || {}, state.runs.length ? 200 : 404);
    if (url.pathname === '/api/v1/factor-research/strategies') return json({ strategies: [] });
    if (url.pathname === '/api/v1/factor-research/factors' && method === 'GET') return json({ factors: state.factors });
    if (url.pathname === '/api/v1/factor-research/evaluate' && method === 'POST') { const args = body.arguments; return json({ name: args.name, expression: args.expression, fields: ['close'], engine: 'indicator-v1', research_version: 'factor-research-v1', version: 'b'.repeat(64) }); }
    if (url.pathname === '/api/v1/factor-research/factors' && method === 'POST') { const item = { ...body.definition, created_at: '2026-12-28T00:00:00Z' }; state.factors.unshift(item); return json(item); }
    if (url.pathname === '/api/v1/factor-research/factors/' + state.factors[0]?.version) return json(state.factors[0]);
    if (url.pathname === '/api/v1/backtest-runs' && method === 'GET') return json({ runs: state.backtests });
    if (url.pathname === '/api/v1/backtest-runs' && method === 'POST') { const definition = body.definition; const item = { id: 'backtest-fixture-1', name: body.name, status: 'COMPLETED', started_at: '2026-12-28T00:00:00Z', completed_at: '2026-12-28T00:00:01Z', replay_of: null, definition, result: { version: definition.version, as_of: definition.as_of, instrument_id: definition.instrument_id, formula: definition.formula, formula_engine: 'fixture', price_view: 'raw', initial_cash: definition.initial_cash, quantity: definition.quantity, commission_per_fill: definition.commission_per_fill, cash: '950', position: 10, equity: '1050', status: 'COMPLETED', model: 'SYNTHETIC_DAILY_NEXT_OPEN_FIXED_QUANTITY_FIXED_FEE_V1', synthetic: true, source: 'synthetic-m11', license: 'project-test-only', quality_status: 'VALIDATED_SYNTHETIC', coverage: 'VERSIONED_SYNTHETIC_DATASET_ONLY', fills: [], orders: [], equity_curve: [{ trade_date: definition.end, equity: '1050', cash: '950', position: 10 }], limitations: ['Synthetic fixture'] } }; state.backtests.unshift(item); return json(item); }
    if (url.pathname.endsWith('/ledger-audit')) return json({ run_id: 'backtest-fixture-1', model: 'SYNTHETIC_DAILY_NEXT_OPEN_FIXED_QUANTITY_FIXED_FEE_V1', version, as_of: asOf, instrument_id: instrumentId, status: 'PASS', sessions: 3, fills: 0, issues: [], limitations: ['Synthetic fixture'] });
    return json({ error: `No business fixture for ${method} ${url.pathname}` }, 404);
  });
  return state;
}

async function useApiMode(page: import('@playwright/test').Page) {
  await page.goto('/');
  await page.getByTestId('data-mode-select').selectOption('api');
  await expect(page.getByTestId('workspace-shell')).toHaveAttribute('data-data-mode', 'api');
}

async function selectFixtureSecurity(page: import('@playwright/test').Page) {
  await page.getByTestId('nav-dashboard').click();
  await page.getByLabel('Dashboard 证券搜索').fill('600519');
  await page.getByRole('option').filter({ hasText: '600519 · 合成证券一号' }).getByRole('button', { name: '查看行情' }).click();
  await expect(page.getByTestId('workspace-shell')).toHaveAttribute('data-instrument-id', instrumentId);
}

test('DEMO research page uses the shared research header and keeps synthetic scope', async ({ page }) => {
  await page.goto('/');
  await page.getByTestId('nav-research').click();
  const header = page.getByTestId('research-page-header');
  await expect(header).toHaveAttribute('data-research-mode', 'demo');
  await expect(header).toHaveAttribute('data-version', 'DEMO-2026.12');
  await expect(page.getByRole('heading', { name: '研究中心 · 条件选股' })).toBeVisible();
});

test('Dashboard search, watchlist persistence request, and Market PIT bars use selected version', async ({ page }) => {
  const state = await installBusinessApi(page);
  await useApiMode(page);
  await page.getByLabel('Dashboard 证券搜索').fill('600519');
  const result = page.getByRole('option').filter({ hasText: '600519 · 合成证券一号' });
  await expect(result).toBeVisible();
  await result.getByRole('button', { name: '加入自选' }).click();
  await expect.poll(() => state.preferences.workspace?.groups?.['我的自选']).toEqual([instrumentId]);
  await result.getByRole('button', { name: '查看行情' }).click();
  await expect(page.getByTestId('workspace-shell')).toHaveAttribute('data-instrument-id', instrumentId);
  await expect(page.getByTestId('workspace-shell')).toHaveAttribute('data-market', 'XSHG');
  await expect(page.getByTestId('workspace-shell')).toHaveAttribute('data-data-version', version);
  await expect(page.getByTestId('workspace-shell')).toHaveAttribute('data-as-of', asOf);
  await expect.poll(() => state.calls.some(call => call.path === '/api/v1/bars' && call.body.version === version && call.body.instrument_id === instrumentId)).toBeTruthy();
});

test('Market date-range update sends selected instrument, version and PIT to API', async ({ page, browserDiagnostics }) => {
  const state = await installBusinessApi(page);
  await useApiMode(page);
  await page.getByLabel('Dashboard 证券搜索').fill('600519');
  await page.getByRole('option').filter({ hasText: '600519 · 合成证券一号' }).getByRole('button', { name: '查看行情' }).click();
  await expect(page.getByTestId('page-header')).toContainText('行情分析');
  const quote = page.getByTestId('quote-header');
  await expect(quote).toContainText('600519');
  await expect(quote).toContainText('合成证券一号');
  await expect(page.getByRole('toolbar', { name: '行情图表工具栏' })).toBeVisible();
  await expect(page.getByLabel('API 图表指标')).toBeVisible();
  await expect.poll(() => state.calls.some(call => call.path === '/api/v1/query'
    && call.body.dataset === 'facts'
    && call.body.version === version
    && call.body.as_of === asOf
    && call.body.instruments?.includes(instrumentId))).toBeTruthy();
  const start = page.getByLabel('行情起始日期');
  await start.fill('2024-01-03');
  await expect.poll(() => state.calls.some(call => call.path === '/api/v1/bars' && call.body.start === '2024-01-03' && call.body.instrument_id === instrumentId && call.body.version === version && call.body.as_of === asOf)).toBeTruthy();
  expect(browserDiagnostics.pageErrors).toEqual([]);
  expect(browserDiagnostics.console.filter(item => item.type === 'error')).toEqual([]);
  // A superseded security-master GET may be canceled while the selected date context is replaced.
  // Keep every other transport failure fatal and require the replacement request to succeed.
  expect(browserDiagnostics.failedRequests.filter(item => !(item.error === 'net::ERR_ABORTED' && new URL(item.url).pathname === '/api/v1/master'))).toEqual([]);
  expect(browserDiagnostics.responses.some(item => new URL(item.url).pathname === '/api/v1/master' && item.status === 200)).toBeTruthy();
});

test('Research screen configuration and run history round-trip through API responses', async ({ page }) => {
  const state = await installBusinessApi(page);
  await useApiMode(page);
  await selectFixtureSecurity(page);
  await page.getByTestId('nav-research').click();
  await expect(page.getByRole('heading', { name: '研究中心 · 版本化条件筛选' })).toBeVisible();
  const researchHeader = page.getByTestId('research-page-header').first();
  await expect(researchHeader).toHaveAttribute('data-research-mode', 'api');
  await expect(researchHeader).toHaveAttribute('data-version', version);
  await expect(researchHeader).toHaveAttribute('data-as-of', asOf);
  await expect(researchHeader).toHaveAttribute('data-instrument-id', instrumentId);
  await page.getByLabel('研究证券范围').fill(instrumentId);
  await page.getByLabel('配置/快照名称').fill('Playwright synthetic screen');
  await page.getByRole('button', { name: '执行筛选' }).first().click();
  await expect(page.getByRole('heading', { name: /筛选结果\s*（1）/ })).toBeVisible();
  await page.getByRole('button', { name: '保存筛选配置' }).click();
  await expect.poll(() => state.screens.length).toBe(1);
  await page.getByRole('button', { name: '创建研究运行快照' }).click();
  await expect(page.getByText(/运行 research-fixture-1 · COMPLETED/)).toBeVisible();
  await expect(page.getByTestId('workspace-shell')).toHaveAttribute('data-research-run-id', 'research-fixture-1');
  expect(state.runs[0].definition.version).toBe(version);
  expect(state.runs[0].definition.as_of).toBe(asOf);
});

test('Factor definition is validated, saved, and loaded from the API catalog', async ({ page }) => {
  const state = await installBusinessApi(page);
  await useApiMode(page);
  await selectFixtureSecurity(page);
  await page.getByTestId('nav-research').click();
  const factorHeader = page.getByTestId('research-page-header').nth(1);
  await expect(factorHeader).toHaveAttribute('data-research-mode', 'api');
  await expect(factorHeader).toHaveAttribute('data-version', version);
  const editor = page.getByLabel('研究请求 JSON');
  await editor.fill(JSON.stringify({ operation: 'define', arguments: { name: 'pw-factor', expression: 'close / MA(close,3)' } }));
  await page.getByRole('button', { name: '计算或验证定义' }).click();
  await expect(page.getByRole('button', { name: '保存因子版本' })).toBeVisible();
  await page.getByRole('button', { name: '保存因子版本' }).click();
  await expect.poll(() => state.factors.length).toBe(1);
  await expect(page.getByText(/pw-factor ·/)).toBeVisible();
  await page.getByRole('button', { name: '加载因子版本' }).click();
  await expect(page.locator('pre').filter({ hasText: 'pw-factor' })).toBeVisible();
});

test('Strategy backtest result and ledger audit preserve data and instrument context', async ({ page }) => {
  const state = await installBusinessApi(page);
  await useApiMode(page);
  await selectFixtureSecurity(page);
  await page.getByTestId('nav-strategy').click();
  await page.getByLabel('数据版本').first().fill(version);
  await page.getByLabel('回测标的').first().fill(instrumentId);
  await page.getByLabel('运行名称').fill('Playwright synthetic backtest');
  await page.getByRole('button', { name: '运行日线回测' }).first().click();
  await expect(page.getByText('期末权益 1050 CNY')).toBeVisible();
  await page.getByRole('button', { name: '独立核对账本' }).click();
  await expect(page.locator('details[aria-label="独立账本核对"]')).toContainText('PASS');
  expect(state.backtests).toHaveLength(1);
  expect(state.backtests[0].definition.version).toBe(version);
  expect(state.backtests[0].definition.instrument_id).toBe(instrumentId);
});

test('QC report run appears in history and opens the persisted detail response', async ({ page }) => {
  const state = await installBusinessApi(page);
  await useApiMode(page);
  await selectFixtureSecurity(page);
  await page.getByTestId('nav-qc').click();
  await expect(page.getByRole('heading', { name: 'QC 验证中心' })).toBeVisible();
  await page.getByRole('button', { name: '生成质量报告' }).click();
  await expect(page.getByRole('region', { name: '日历质量报告' })).toContainText('SYNTHETIC_CENTER');
  await expect.poll(() => state.reports.length).toBe(1);
  await page.getByRole('region', { name: '质量报告历史' }).getByRole('button').click();
  await expect(page.getByRole('region', { name: '日历质量报告' })).toContainText(version);
  expect(state.reports[0].request_context.instrument_id).toBe(instrumentId);
  expect(state.reports[0].request_context.as_of).toBe(await page.getByTestId('workspace-shell').getAttribute('data-as-of'));
});

test('Data Center loads version and calendar directory through its API service', async ({ page }) => {
  const state = await installBusinessApi(page);
  await useApiMode(page);
  await page.getByTestId('nav-data').click();
  await expect(page.getByRole('heading', { name: '数据中心', exact: true })).toBeVisible();
  await expect(page.getByRole('button', { name: new RegExp(`${version} VALIDATED_SYNTHETIC`) })).toBeVisible();
  expect(state.calls.some(call => call.path === '/api/v1/versions')).toBeTruthy();
  expect(state.calls.some(call => call.path === '/api/v1/data-center/calendars')).toBeTruthy();
});

test('DEMO QC and data center pages use shared workspace headers', async ({ page }) => {
  await page.goto('/');
  await page.getByTestId('nav-qc').click();
  const qcHeader = page.getByTestId('workspace-page-header');
  await expect(qcHeader).toHaveAttribute('data-workspace-mode', 'demo');
  await expect(qcHeader).toHaveAttribute('data-source', '模拟 QC 适配器');
  await expect(qcHeader).toContainText('QC 验证中心');

  await page.getByTestId('nav-data').click();
  const dataHeader = page.getByTestId('workspace-page-header');
  await expect(dataHeader).toHaveAttribute('data-workspace-mode', 'demo');
  await expect(dataHeader).toHaveAttribute('data-source', '本机文件预览');
  await expect(dataHeader).toContainText('数据中心 · 数据导入与版本');
});

test('API QC and data center headers expose the selected version and PIT context', async ({ page }) => {
  await installBusinessApi(page);
  await useApiMode(page);
  await selectFixtureSecurity(page);

  await page.getByTestId('nav-qc').click();
  const qcHeader = page.getByTestId('workspace-page-header');
  await expect(qcHeader).toHaveAttribute('data-workspace-mode', 'api');
  await expect(qcHeader).toHaveAttribute('data-version', version);
  await expect(qcHeader).toHaveAttribute('data-as-of', asOf);
  await expect(qcHeader).toHaveAttribute('data-instrument-id', instrumentId);

  await page.getByTestId('nav-data').click();
  const dataHeader = page.getByTestId('workspace-page-header');
  await expect(dataHeader).toHaveAttribute('data-workspace-mode', 'api');
  await expect(dataHeader).toHaveAttribute('data-version', version);
  await expect(dataHeader).toHaveAttribute('data-as-of', asOf);
  await expect(dataHeader).toHaveAttribute('data-instrument-id', instrumentId);
});

test('independent screening and indicator pages use shared research context headers', async ({ page }) => {
  await installBusinessApi(page);
  await useApiMode(page);
  await selectFixtureSecurity(page);
  await page.getByTestId('nav-research').click();

  await page.getByTestId('subnav-security-screening').click();
  const screeningHeader = page.getByTestId('workspace-page-header');
  await expect(screeningHeader).toHaveAttribute('data-workspace-mode', 'api');
  await expect(screeningHeader).toHaveAttribute('data-version', version);
  await expect(screeningHeader).toHaveAttribute('data-as-of', asOf);
  await expect(screeningHeader).toContainText('版本化标的池与条件筛选');

  await page.getByTestId('subnav-indicator-research').click();
  const indicatorHeader = page.getByTestId('workspace-page-header');
  await expect(indicatorHeader).toHaveAttribute('data-workspace-mode', 'api');
  await expect(indicatorHeader).toHaveAttribute('data-version', version);
  await expect(indicatorHeader).toHaveAttribute('data-as-of', asOf);
  await expect(indicatorHeader).toHaveAttribute('data-instrument-id', instrumentId);
  await expect(indicatorHeader).toContainText('技术指标与公式资产');
});

test('Dashboard operational summary exposes Worker and task state from API', async ({ page }) => {
  const state = await installBusinessApi(page);
  await useApiMode(page);
  await expect(page.getByTestId('workspace-shell')).toHaveAttribute('data-data-mode', 'api');
  await expect(page.getByRole('heading', { name: '数据健康与任务' })).toBeVisible();
  await expect(page.getByText('Worker 在线')).toBeVisible();
  await expect(page.getByText('任务 1 · 活动 0 · 失败 0')).toBeVisible();
  expect(state.calls.some(call => call.path === '/api/v1/data-operations')).toBeTruthy();
});

test('Dashboard → Market → Research → Strategy → QC keeps the selected PIT context', async ({ page }) => {
  const state = await installBusinessApi(page);
  await useApiMode(page);
  await selectFixtureSecurity(page);
  await expect(page.getByTestId('workspace-shell')).toHaveAttribute('data-data-mode', 'api');
  await page.getByTestId('nav-market').click();
  await expect.poll(() => state.calls.some(call => call.path === '/api/v1/bars' && call.body.instrument_id === instrumentId && call.body.version === version && call.body.as_of === asOf)).toBeTruthy();
  await expect(page.getByTestId('workspace-shell')).toHaveAttribute('data-market', 'XSHG');
  await expect(page.getByTestId('workspace-shell')).toHaveAttribute('data-as-of', asOf);
  await page.getByTestId('nav-research').click();
  const researchPit = '2025-01-02T07:00:00Z';
  const researchEffectiveOn = '2024-01-03';
  await page.getByLabel('研究证券范围').fill(instrumentId);
  await page.getByLabel('研究 PIT').fill(researchPit);
  await page.getByLabel('研究有效日期').fill(researchEffectiveOn);
  await page.getByLabel('配置/快照名称').fill('Cross-workspace synthetic run');
  await page.getByRole('button', { name: '执行筛选' }).first().click();
  await expect(page.getByRole('heading', { name: /筛选结果\s*（1）/ })).toBeVisible();
  await page.getByRole('button', { name: '创建研究运行快照' }).click();
  await expect(page.getByTestId('workspace-shell')).toHaveAttribute('data-research-run-id', 'research-fixture-1');

  const openStrategy = page.getByRole('button', { name: '用当前证券打开策略工作台' });
  await expect(openStrategy).toBeEnabled();
  await openStrategy.click();
  await expect(page.getByLabel('数据版本').first()).toHaveValue(version);
  await expect(page.getByLabel('回测标的').first()).toHaveValue(instrumentId);
  await expect(page.getByLabel('PIT 时点')).toHaveValue(researchPit);
  await expect(page.getByTestId('workspace-shell')).toHaveAttribute('data-as-of', researchPit);
  const strategyMasterLookup = state.calls.filter(call => call.path === '/api/v1/master').at(-1);
  expect(strategyMasterLookup?.query.on).toBe(researchEffectiveOn);
  expect(strategyMasterLookup?.query.version_id).toBe(version);
  await page.getByRole('button', { name: '运行日线回测' }).first().click();
  await expect(page.getByTestId('workspace-shell')).toHaveAttribute('data-backtest-run-id', 'backtest-fixture-1');
  await expect(page.getByTestId('workspace-shell')).toHaveAttribute('data-instrument-id', instrumentId);
  await expect(page.getByTestId('workspace-shell')).toHaveAttribute('data-data-version', version);

  const openQc = page.getByRole('button', { name: '在 QC 查看此证券版本' });
  await expect(openQc).toBeEnabled();
  await openQc.click();
  const qcHeader = page.getByTestId('workspace-page-header');
  await expect(qcHeader).toHaveAttribute('data-workspace-mode', 'api');
  await expect(qcHeader).toHaveAttribute('data-version', version);
  await expect(qcHeader).toHaveAttribute('data-as-of', researchPit);
  await expect(qcHeader).toHaveAttribute('data-instrument-id', instrumentId);
  await expect(page.getByLabel('质量检查证券标识')).toHaveValue(instrumentId);
  await expect(page.getByLabel('查询时点')).toHaveValue(researchPit);
  await page.getByRole('button', { name: '生成质量报告' }).click();
  await expect(page.getByRole('region', { name: '日历质量报告' })).toContainText(version);
  expect(state.reports[0].request_context.instrument_id).toBe(instrumentId);
  expect(state.reports[0].request_context.version).toBe(version);
  expect(state.reports[0].request_context.as_of).toBe(researchPit);
  expect(state.backtests[0].definition.instrument_id).toBe(instrumentId);
  expect(state.backtests[0].definition.as_of).toBe(researchPit);
  expect(state.runs[0].definition.instrument_ids).toEqual([instrumentId]);
  expect(state.runs[0].definition.as_of).toBe(researchPit);
  expect(state.runs[0].definition.version).toBe(state.backtests[0].definition.version);
});

test('API data center import publishes a version and opens the imported security in Market', async ({ page }) => {
  const state = await installBusinessApi(page);
  await useApiMode(page);
  await selectFixtureSecurity(page);
  await page.getByTestId('nav-data').click();
  await page.getByRole('button', { name: '导入预览' }).click();

  const importAsOf = '2025-01-02T07:00:00Z';
  const fixtureBytes = Buffer.from(JSON.stringify({ synthetic: true, rows: [{ instrument_id: instrumentId, trade_date: '2024-01-05', close: '13.5' }] }));
  await page.getByLabel('选择 JSON 文件、CSV 或合成 .day 文件').setInputFiles({
    name: 'cross-workspace-import.json',
    mimeType: 'application/json',
    buffer: fixtureBytes,
  });
  await page.getByLabel('预览时点').fill(importAsOf);
  await expect(page.getByText(/预览阶段不会写入数据中心/)).toBeVisible();
  await expect(page.getByRole('button', { name: '校验并预览' })).toBeEnabled();
  await expect(page.getByTestId('workspace-shell')).toHaveAttribute('data-data-mode', 'api');
  await page.getByRole('button', { name: '校验并预览' }).click();
  await expect(page.locator('.preview-table')).toContainText(instrumentId);
  await expect(page.getByRole('button', { name: '确认并发布导入' })).toBeEnabled();
  expect(state.calls.some(call => call.path === '/api/v1/imports' && call.method === 'POST')).toBe(false);
  await page.getByRole('button', { name: '确认并发布导入' }).click();

  await expect(page.getByTestId('workspace-shell')).toHaveAttribute('data-instrument-id', instrumentId);
  await expect(page.getByTestId('workspace-shell')).toHaveAttribute('data-data-version', 'c'.repeat(32));
  await expect(page.getByTestId('workspace-shell')).toHaveAttribute('data-as-of', importAsOf);
  await expect.poll(() => state.calls.some(call => call.path === '/api/v1/bars' && call.body?.version === state.importVersion && call.body?.instrument_id === instrumentId)).toBeTruthy();

  const masterLookup = state.calls.find(call => call.path === '/api/v1/master' && call.query.version_id === state.importVersion);
  expect(masterLookup?.query.version_id).toBe(state.importVersion);
  expect(masterLookup?.query.on).toBe('2024-01-05');
  expect(state.calls.some(call => call.path === '/api/v1/preview' && call.method === 'POST')).toBe(true);
  expect(state.calls.some(call => call.path === '/api/v1/imports' && call.method === 'POST')).toBe(true);
  expect(state.calls.find(call => call.path === '/api/v1/bars' && call.body?.version === state.importVersion)?.body.as_of).toBe(importAsOf);
});


test('Local mode exposes the TDX Data Center and Raw quality without switching to API', async ({ page }) => {
  const state = await installBusinessApi(page);
  await page.goto('/');
  await page.getByTestId('data-mode-select').selectOption('local');
  await expect(page.getByTestId('workspace-shell')).toHaveAttribute('data-data-mode', 'local');
  await page.getByTestId('nav-data').click();

  await expect(page.getByRole('heading', { name: '数据中心', exact: true })).toBeVisible();
  await expect(page.getByRole('heading', { name: '通达信原始日线' })).toBeVisible();
  await page.getByRole('button', { name: '读取原始目录' }).click();
  await expect(page.locator('.raw-catalog')).toContainText('d'.repeat(64));
  await expect(page.locator('.raw-catalog')).toContainText('记录');
  await page.getByRole('button', { name: '质量报告', exact: true }).click();
  await expect(page.locator('.raw-catalog')).toContainText('PIT 禁止');

  expect(state.calls.some(call => call.path === '/api/v1/data-center/overview')).toBe(true);
  expect(state.calls.some(call => call.path === '/api/v1/data-center/sources')).toBe(true);
  expect(state.calls.some(call => call.path === '/api/v1/local-day')).toBe(true);
  expect(state.calls.some(call => call.path === '/api/v1/local-day/quality' && call.query.version === 'd'.repeat(64))).toBe(true);
  await expect(page.getByTestId('workspace-shell')).toHaveAttribute('data-data-mode', 'local');
  await expect(page.locator('footer')).toContainText('LOCAL RAW · NON-PIT · TDX_LOCAL');
});
