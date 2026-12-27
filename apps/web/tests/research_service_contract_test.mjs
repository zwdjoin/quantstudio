import { browserExecutable } from './browser_executable.mjs';
import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { chromium } from 'playwright-core';

const cwd = new URL('../', import.meta.url).pathname;
const server = spawn('npm', ['run', 'dev', '--', '--host', '127.0.0.1', '--port', '5187', '--strictPort'], { cwd, stdio: 'ignore' });
const browser = await chromium.launch({ headless: true, executablePath: browserExecutable() });
try {
  const page = await browser.newPage();
  let ready = false;
  for (let i = 0; i < 80; i++) { try { if ((await fetch('http://127.0.0.1:5187')).ok) { ready = true; break; } } catch {} await new Promise(resolve => setTimeout(resolve, 250)); }
  assert.ok(ready, 'Vite test server must start');
  await page.goto('http://127.0.0.1:5187');
  const result = await page.evaluate(async () => {
    const { createApiResearchService, createDemoResearchService } = await import('/src/services/research.ts');
    const version = 'a'.repeat(32); const requests = []; let fail = false;
    const row = { instrument_id: 'INS_SYN_00000', issuer_id: 'ISS_SYN_1', exchange: 'XSHG', asset_type: 'equity', code: '600519', name: '贵州茅台', close: '10', sma3: null, revenue: null, revenue_unit: 'CNY', history_date: '2026-12-21', revenue_period: null };
    const responseResult = body => ({ version: body.version, source: 'synthetic-m11', license: 'project-test-only', quality_status: 'VALIDATED_SYNTHETIC', synthetic: true, coverage: 'VERSIONED_SYNTHETIC_DATASET_ONLY', as_of: body.as_of, effective_on: body.effective_on, price_view: body.price_view, anchor: body.anchor, combine: body.combine, conditions: body.conditions, returned_count: 1, completeness: 'COMPLETE', missing_policy: 'UNKNOWN_DOES_NOT_MATCH', rows: [row] });
    const fetchImpl = async (input, init = {}) => {
      const url = new URL(String(input)); const method = init.method || 'GET'; requests.push({ path: url.pathname, method, body: init.body ? JSON.parse(init.body) : null, credentials: init.credentials, authorization: new Headers(init.headers).get('Authorization') });
      if (fail) return new Response(JSON.stringify({ code: 'AUTH_REQUIRED' }), { status: 401, headers: { 'content-type': 'application/json' } });
      const body = init.body ? JSON.parse(init.body) : null;
      if (url.pathname === '/api/v1/screen') return new Response(JSON.stringify(responseResult(body)), { headers: { 'content-type': 'application/json' } });
      if (url.pathname === '/api/v1/screens' && method === 'GET') return new Response(JSON.stringify({ screens: [], count: 0 }), { headers: { 'content-type': 'application/json' } });
      if (url.pathname === '/api/v1/screens' && method === 'POST') return new Response(JSON.stringify({ id: 'screen-1', name: body.name, definition: body.definition, revision: 1, created_at: '2026-12-21T00:00:00Z', updated_at: '2026-12-21T00:00:00Z' }), { headers: { 'content-type': 'application/json' } });
      if (url.pathname === '/api/v1/screens/screen-1' && method === 'PUT') return new Response(JSON.stringify({ id: 'screen-1', name: body.name, definition: body.definition, revision: 2, created_at: '2026-12-21T00:00:00Z', updated_at: '2026-12-22T00:00:00Z' }), { headers: { 'content-type': 'application/json' } });
      return new Response(JSON.stringify({ code: 'NOT_FOUND' }), { status: 404, headers: { 'content-type': 'application/json' } });
    };
    const service = createApiResearchService({ baseUrl: 'https://research.test', fetchImpl, getAuthorization: () => 'Bearer test-token' });
    const definition = { version, asOf: '2026-12-21T12:00:00Z', effectiveOn: '2026-12-21', priceView: 'adjusted', anchor: '2026-12-21', instrumentIds: ['INS_SYN_00000'], combine: 'AND', conditions: [{ field: 'close', operator: 'gt', value: '9' }], sortBy: 'close', descending: true };
    const screened = await service.screen(definition); const first = await service.saveScreen('first', definition); const updated = await service.saveScreen('updated', definition, { ...first, revision: 1 });
    fail = true; let error; try { await service.screen(definition); } catch (e) { error = { status: e.status, code: e.code }; }
    const timeoutService = createApiResearchService({ timeoutMs: 5, fetchImpl: (_input, init) => new Promise((_resolve, reject) => init.signal.addEventListener('abort', () => reject(new DOMException('Aborted', 'AbortError')), { once: true })) });
    let timeout; try { await timeoutService.screen(definition); } catch (e) { timeout = e.message; }
    const demo = createDemoResearchService(); const demoSaved = await demo.saveScreen('demo', definition); const demoRun = await demo.createRun('demo run', definition); const demoReloaded = createDemoResearchService(); const restored = await demoReloaded.listScreens(); const history = await demoReloaded.listRuns();
    const missing = await demoReloaded.screen({ ...definition, conditions: [{ field: 'revenue', operator: 'gt', value: '1' }] });
    return { mode: service.mode, screened, first, updated, error, timeout, requests, demoSaved, demoRun, restored, history, missing };
  });
  assert.equal(result.mode, 'API');
  assert.equal(result.screened.rows[0].instrumentId, 'INS_SYN_00000');
  assert.equal(result.screened.asOf, '2026-12-21T12:00:00Z');
  assert.equal(result.requests[0].body.version, 'a'.repeat(32));
  assert.equal(result.requests[0].body.as_of, '2026-12-21T12:00:00Z');
  assert.equal(result.requests[0].body.instrument_ids[0], 'INS_SYN_00000');
  assert.equal(result.requests[0].body.anchor, '2026-12-21');
  assert.equal(result.requests[0].credentials, 'include');
  assert.equal(result.requests[0].authorization, 'Bearer test-token');
  assert.equal(result.updated.revision, 2);
  assert.equal(result.requests.find(x => x.method === 'PUT').body.expected_revision, 1);
  assert.deepEqual(result.error, { status: 401, code: 'AUTH_REQUIRED' });
  assert.match(result.timeout, /超时/);
  assert.equal(result.restored.length, 1, 'DEMO config must survive adapter recreation in this browser workspace');
  assert.equal(result.history.runs.length, 1, 'DEMO run snapshots must survive adapter recreation in this browser workspace');
  assert.equal(result.missing.rows.length, 0, 'unsupported synthetic fields remain unknown instead of derived/fabricated');
  console.log('ResearchService contract: API fields/auth/version/PIT, optimistic config revision, failure isolation, DEMO persistence and unknown-field semantics: PASS (synthetic responses)');
} finally { await browser.close(); server.kill('SIGTERM'); }
