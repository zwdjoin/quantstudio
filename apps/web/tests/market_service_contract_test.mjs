import { browserExecutable } from './browser_executable.mjs';
import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { chromium } from 'playwright-core';

const cwd = new URL('../', import.meta.url).pathname;
const server = spawn('npm', ['run', 'dev', '--', '--host', '127.0.0.1', '--port', '5184', '--strictPort'], { cwd, stdio: 'ignore' });
const browser = await chromium.launch({ headless: true, executablePath: browserExecutable() });
const page = await browser.newPage();
const version = 'c'.repeat(32);
const query = { instrumentId: 'INS_SYN_00000', start: '2024-01-02', end: '2024-01-04', asOf: '2025-01-01T00:00:00Z', version, priceView: 'raw', anchor: '2024-01-04', period: '1d' };
const row = (date, overrides = {}) => ({ instrument_id: query.instrumentId, period: '1d', trade_date: date, open: '10.00', high: '11.00', low: '9.00', close: '10.50', volume: '0', turnover: '0', status: 'TRADING', source: 'fixture-source', currency: 'CNY', quality: 'VALID', event_time: `${date}T07:00:00Z`, available_at: '2024-01-10T00:00:00Z', revision: 1, ...overrides });

try {
  let ready = false;
  for (let attempt = 0; attempt < 80; attempt++) { try { const response = await fetch('http://127.0.0.1:5184'); if (response.ok) { ready = true; break; } } catch {} await new Promise(resolve => setTimeout(resolve, 250)); }
  assert.ok(ready, 'Vite test server did not start');
  await page.goto('http://127.0.0.1:5184');
  const outcomes = await page.evaluate(async ({ query, version, validRows }) => {
    const { createApiMarketService, createDemoMarketService } = await import('/src/services/market.ts');
    const response = (payload, status = 200) => new Response(JSON.stringify(payload), { status, headers: { 'content-type': 'application/json' } });
    const sessionBody = { version, sessions: { '2024-01-02': [['09:30', '15:00']], '2024-01-03': [['09:30', '15:00']], '2024-01-04': [['09:30', '15:00']] } };
    const makeService = (rows, opts = {}) => createApiMarketService({ timeoutMs: opts.timeoutMs || 1000, fetchImpl: async (input, init) => { const url = String(input); if (url.includes('/calendar?')) return response(sessionBody); if (opts.reject) return response({ code: 'AUTH_REQUIRED' }, 401); const body = JSON.parse(init.body); return response({ version, source: 'synthetic-m11', quality: 'VALIDATED_SYNTHETIC', synthetic: true, as_of: body.as_of, price_view: body.price_view, rows, returned_count: rows.length, completeness: 'COMPLETE' }); } });
    const normal = await makeService(validRows).getBars(query);
    const duplicate = await makeService([validRows[0], { ...validRows[0] }]).getBars(query).then(() => false, error => String(error).includes('重复交易日'));
    const invalidOhlc = await makeService([ { ...validRows[0], low: '10.25' } ]).getBars(query).then(() => false, error => String(error).includes('OHLC'));
    const reversed = await makeService([validRows[1], validRows[0]]).getBars(query).then(() => false, error => String(error).includes('排序'));
    const empty = await makeService([]).getBars(query);
    const suspended = await makeService([{ ...validRows[0], open: null, high: null, low: null, close: null, status: 'SUSPENDED', volume: '0', turnover: '0' }]).getBars(query);
    const adjustedQuery = { ...query, priceView: 'adjusted' }; const adjusted = await makeService([{ ...validRows[0], close: '10.25', price_view: 'adjusted_research_only' }]).getBars(adjustedQuery);
    const weekly=await makeService(validRows).getBars({...query,period:'1w'}),monthly=await makeService(validRows).getBars({...query,period:'1M'});
    const unsupported = await makeService(validRows).getBars({ ...query, period: 'intraday' }).then(() => false, error => error.code === 'PERIOD_UNSUPPORTED');
    const failed = await makeService(validRows, { reject: true }).getBars(query).then(() => false, error => error.status === 401 && error.code === 'AUTH_REQUIRED');
    const timeoutService = createApiMarketService({ timeoutMs: 5, fetchImpl: (_input, init) => new Promise((_resolve, reject) => init.signal.addEventListener('abort', () => reject(init.signal.reason), { once: true })) });
    const timeout = await timeoutService.getBars(query).then(() => false, error => String(error).includes('超时'));
    const abortController = new AbortController(); const abortService = createApiMarketService({ fetchImpl: (_input, init) => new Promise((_resolve, reject) => init.signal.addEventListener('abort', () => reject(init.signal.reason), { once: true })) });
    const abortPromise = abortService.getBars(query, abortController.signal).then(() => false, error => String(error).includes('取消')); setTimeout(() => abortController.abort(), 5); const cancelled = await abortPromise;
    const demo = await createDemoMarketService({ getCandles: async () => [{ time: '2024-01-02', open: 10, high: 11, low: 9, close: 10.5, volume: 0 }] }).getBars({ ...query, version: 'DEMO-2026.12' });
    return { normal: { count: normal.bars.length, version: normal.version, source: normal.source, missing: normal.missingTradingDates, zero: normal.zeroVolumeCount, warning: normal.warnings[0] }, weekly:weekly.bars[0], weeklyWarning:weekly.warnings[0],monthly:monthly.bars[0], duplicate, invalidOhlc, reversed, emptyCount: empty.bars.length, suspendedStatus: suspended.bars[0].status, suspendedClose: suspended.bars[0].close, adjustedPriceView: adjusted.priceView, adjustedClose: adjusted.bars[0].close, unsupported, failed, timeout, cancelled, demoSource: demo.source, demoCount: demo.bars.length, demoZero: demo.zeroVolumeCount };
  }, { query, version, validRows: [row('2024-01-02'), row('2024-01-04', { volume: '10', turnover: '100' })] });
  assert.equal(outcomes.normal.count, 2); assert.equal(outcomes.normal.version, version); assert.equal(outcomes.normal.source, 'synthetic-m11'); assert.deepEqual(outcomes.normal.missing, ['2024-01-03']); assert.equal(outcomes.normal.zero, 1); assert.match(outcomes.normal.warning, /缺少 1 个交易日/);
  assert.equal(outcomes.duplicate, true); assert.equal(outcomes.invalidOhlc, true); assert.equal(outcomes.reversed, true); assert.equal(outcomes.emptyCount, 0);
  assert.equal(outcomes.weekly.period,'1w');assert.equal(outcomes.weekly.open,10);assert.equal(outcomes.weekly.close,10.5);assert.equal(outcomes.weekly.volume,10);assert.match(outcomes.weeklyWarning,/由所选版本的 1d API 日线聚合/);
  assert.equal(outcomes.monthly.period,'1M');assert.equal(outcomes.monthly.open,10);assert.equal(outcomes.monthly.close,10.5);
  assert.equal(outcomes.suspendedStatus, 'SUSPENDED'); assert.equal(outcomes.suspendedClose, null); assert.equal(outcomes.adjustedPriceView, 'adjusted'); assert.equal(outcomes.adjustedClose, 10.25);
  assert.equal(outcomes.unsupported, true); assert.equal(outcomes.failed, true); assert.equal(outcomes.timeout, true); assert.equal(outcomes.cancelled, true);
  assert.equal(outcomes.demoSource, 'SYNTHETIC / DEMO'); assert.equal(outcomes.demoCount, 1); assert.equal(outcomes.demoZero, 1);
  console.log('Market Service contract, daily/derived weekly/monthly bars, calendar gaps, duplicate/order/OHLC validation, zero volume, suspended rows, empty, adjusted, timeout/cancel, API failure isolation, and DEMO adapter: PASS (synthetic contract fixture)');
} finally { await browser.close(); server.kill('SIGTERM'); }
