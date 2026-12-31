import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { chromium } from 'playwright-core';
import { browserExecutable } from './browser_executable.mjs';

const cwd = new URL('../', import.meta.url).pathname;
const server = spawn(process.execPath, ['node_modules/vite/bin/vite.js', '--host', '127.0.0.1', '--port', '5184', '--strictPort'], { cwd, stdio: 'ignore' });
const browser = await chromium.launch({ headless: true, executablePath: browserExecutable() });
const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
const errors = [];
page.on('pageerror', error => errors.push(error.message));
const version = 'a'.repeat(32);
const record = (instrumentId, code, name) => ({ instrument_id: instrumentId, issuer_id: 'ISS_SYN_00001', exchange: 'XSHG', market: 'CN', asset_type: 'equity', timezone: 'Asia/Shanghai', listed_on: '2016-01-01', delisted_on: null, status: 'LISTED', aliases: [{ code, name, valid_from: '2016-01-01', valid_to: null }] });
const barDates = Array.from({ length: 90 }, (_, index) => new Date(Date.UTC(2023, 0, 2 + index)).toISOString().slice(0, 10));
const barRows = barDates.map((trade_date, index) => ({ instrument_id: 'INS_SYN_00001', period: '1d', trade_date, open: String(50 + index / 10), high: String(51 + index / 10), low: String(49 + index / 10), close: String(50.5 + index / 10), volume: '0', turnover: '0', status: 'TRADING', source: 'fixture-source', currency: 'CNY', quality: 'VALID', event_time: `${trade_date}T07:00:00Z`, available_at: '2024-12-31T00:00:00Z', revision: 1 }));
let failOnce = true;
let sessionAuthorized = false;
let preferences = { revision: 0, workspace: null };
const queryCounts = new Map(); const barRequests = [];
await page.route('http://127.0.0.1:8785/session', async route => { sessionAuthorized = true; await route.fulfill({ status: 200, contentType: 'application/json', headers: { 'access-control-allow-origin': 'http://127.0.0.1:5184', 'access-control-allow-credentials': 'true' }, body: JSON.stringify({ authenticated: true, expires_seconds: 3600 }) }); });
await page.route('http://127.0.0.1:8785/api/v1/bars', async route => {
  const headers = { 'access-control-allow-origin': 'http://127.0.0.1:5184', 'access-control-allow-credentials': 'true', 'access-control-allow-methods': 'GET,POST,OPTIONS', 'access-control-allow-headers': 'Content-Type,Authorization' };
  if (route.request().method() === 'OPTIONS') { await route.fulfill({ status: 200, headers }); return; }
  const request = JSON.parse(route.request().postData() || '{}'); barRequests.push(request);
  await route.fulfill({ status: 200, contentType: 'application/json', headers, body: JSON.stringify({ version: request.version, source: 'synthetic-m11', quality: 'VALIDATED_SYNTHETIC', synthetic: true, as_of: request.as_of, price_view: request.price_view, rows: barRows, returned_count: barRows.length, completeness: 'COMPLETE' }) });
});
await page.route('http://127.0.0.1:8785/api/v1/calendar?**', async route => {
  await route.fulfill({ status: 200, contentType: 'application/json', headers: { 'access-control-allow-origin': 'http://127.0.0.1:5184', 'access-control-allow-credentials': 'true' }, body: JSON.stringify({ version, sessions: Object.fromEntries(barDates.map(date => [date, [['09:30', '15:00']]])), previous: null, next: null }) });
});
await page.route('http://127.0.0.1:8785/api/v1/preferences', async route => {
  const headers = { 'access-control-allow-origin': 'http://127.0.0.1:5184', 'access-control-allow-credentials': 'true' };
  if (route.request().method() === 'OPTIONS') { await route.fulfill({ status: 200, headers }); return; }
  if (route.request().method() === 'PUT') { const body = JSON.parse(route.request().postData() || '{}'); preferences = { revision: preferences.revision + 1, workspace: body.workspace }; await route.fulfill({ status: 200, contentType: 'application/json', headers, body: JSON.stringify(preferences) }); return; }
  await route.fulfill({ status: 200, contentType: 'application/json', headers, body: JSON.stringify(preferences) });
});
await page.route('http://127.0.0.1:8785/api/v1/screens**', async route => route.fulfill({status:200,contentType:'application/json',headers:{'access-control-allow-origin':'http://127.0.0.1:5184','access-control-allow-credentials':'true'},body:JSON.stringify({screens:[]})}));
await page.route('http://127.0.0.1:8785/api/v1/research-runs**', async route => route.fulfill({status:200,contentType:'application/json',headers:{'access-control-allow-origin':'http://127.0.0.1:5184','access-control-allow-credentials':'true'},body:JSON.stringify({runs:[],has_more:false})}));
await page.route('http://127.0.0.1:8785/api/v1/backtest-runs**', async route => {
  const headers={'access-control-allow-origin':'http://127.0.0.1:5184','access-control-allow-credentials':'true'};
  if(route.request().url().endsWith('/ledger-audit')){await route.fulfill({status:200,contentType:'application/json',headers,body:JSON.stringify({run_id:'fixture-run',model:'SYNTHETIC_DAILY_NEXT_OPEN_FIXED_QUANTITY_FIXED_FEE_V1',version,as_of:'2025-01-01T07:00:00Z',instrument_id:'INS_SYN_00001',status:'PASS',sessions:3,fills:0,issues:[],limitations:['Arithmetic only']})});return;}
  if(route.request().method()==='POST'){
    const {name,definition}=JSON.parse(route.request().postData()||'{}');
    await route.fulfill({status:200,contentType:'application/json',headers,body:JSON.stringify({id:'fixture-run',name,status:'COMPLETED',started_at:'2026-12-27T00:00:00Z',completed_at:'2026-12-27T00:00:01Z',replay_of:null,definition,result:{version:definition.version,as_of:definition.as_of,instrument_id:definition.instrument_id,formula:definition.formula,price_view:'raw',initial_cash:'1000',quantity:10,commission_per_fill:'1',cash:'1000',position:0,equity:'900',status:'COMPLETED',model:'SYNTHETIC_DAILY_NEXT_OPEN_FIXED_QUANTITY_FIXED_FEE_V1',synthetic:true,source:'synthetic-m11',license:'project-test-only',quality_status:'VALIDATED_SYNTHETIC',coverage:'VERSIONED_SYNTHETIC_DATASET_ONLY',fills:[],orders:[],equity_curve:[{trade_date:'2025-01-02',equity:'1000',cash:'1000',position:0},{trade_date:'2025-01-03',equity:'1050',cash:'1050',position:0},{trade_date:'2025-01-04',equity:'900',cash:'900',position:0}],limitations:['synthetic-only']}})});return;
  }
  await route.fulfill({status:200,contentType:'application/json',headers,body:JSON.stringify({runs:[]})});
});
await page.route('http://127.0.0.1:8785/api/v1/versions?**', async route => route.fulfill({status:200,contentType:'application/json',headers:{'access-control-allow-origin':'http://127.0.0.1:5184','access-control-allow-credentials':'true'},body:JSON.stringify({versions:[{version,source:'synthetic-m11',license:'project-test-only',quality_status:'VALIDATED_SYNTHETIC',synthetic:true}],returned_count:1})}));
await page.route('http://127.0.0.1:8785/api/v1/data-center/calendars', async route => route.fulfill({status:200,contentType:'application/json',headers:{'access-control-allow-origin':'http://127.0.0.1:5184','access-control-allow-credentials':'true'},body:JSON.stringify({items:[{calendar_id:'fixture-cal',version:'calendar-v1',market:'XSHG',asset_type:'equity',start:'2024-01-01',end:'2024-01-05',evidence_status:'SYNTHETIC'}]})}));
await page.route('http://127.0.0.1:8785/api/v1/data-center/quality/reports?**', async route => route.fulfill({status:200,contentType:'application/json',headers:{'access-control-allow-origin':'http://127.0.0.1:5184','access-control-allow-credentials':'true'},body:JSON.stringify({items:[]})}));
await page.route('http://127.0.0.1:8785/api/v1/query', async route => {
  const request = JSON.parse(route.request().postData() || '{}');
  await route.fulfill({ status: 200, contentType: 'application/json', headers: { 'access-control-allow-origin': 'http://127.0.0.1:5184', 'access-control-allow-credentials': 'true' }, body: JSON.stringify({ version: request.version, rows: [], returned_count: 0, completeness: 'COMPLETE' }) });
});
await page.route('http://127.0.0.1:8785/api/v1/master?**', async route => {
  const query = new URL(route.request().url()).searchParams.get('search');
  queryCounts.set(query, (queryCounts.get(query) || 0) + 1);
  if (query === 'failure' && failOnce) { failOnce = false; await route.fulfill({ status: 401, contentType: 'application/json', headers: { 'access-control-allow-origin': 'http://127.0.0.1:5184', 'access-control-allow-credentials': 'true' }, body: JSON.stringify({ code: 'AUTH_REQUIRED' }) }); return; }
  if (query === 'auth' && !sessionAuthorized) { await route.fulfill({ status: 401, contentType: 'application/json', headers: { 'access-control-allow-origin': 'http://127.0.0.1:5184', 'access-control-allow-credentials': 'true' }, body: JSON.stringify({ code: 'AUTH_REQUIRED' }) }); return; }
  const rows = query === 'none' ? [] : query === 'multiple' ? [record('INS_SYN_00001', '600519', '贵州茅台'), record('INS_SYN_00002', '600520', '另一证券')] : [record('INS_SYN_00001', '600519', '贵州茅台')];
  await route.fulfill({ status: 200, contentType: 'application/json', headers: { 'access-control-allow-origin': 'http://127.0.0.1:5184', 'access-control-allow-credentials': 'true' }, body: JSON.stringify({ version, rows, offset: 0, limit: 50, total_count: rows.length, returned_count: rows.length, has_more: false, completeness: 'COMPLETE' }) });
});
try {
  let ready = false;
  for (let attempt = 0; attempt < 80; attempt++) { try { const response = await fetch('http://127.0.0.1:5184'); if (response.ok) { ready = true; break; } } catch {} await new Promise(resolve => setTimeout(resolve, 250)); }
  assert.ok(ready, 'Vite test server did not start');
  await page.goto('http://127.0.0.1:5184', { waitUntil: 'domcontentloaded' });
  await page.getByRole('navigation', { name: '业务导航' }).waitFor();
  const search = page.getByLabel('Dashboard 证券搜索');
  await search.fill('600519');
  await page.getByRole('option', { name: /600519.*贵州茅台/ }).waitFor();
  await page.getByText('沪市 · DEMO', { exact: true }).waitFor();
  await page.getByLabel('业务数据模式').selectOption('api');
  assert.equal(await page.locator('header .test').innerText(), 'API · SYNTHETIC VALIDATION');
  const shell=page.locator('.workspace-shell');
  assert.equal(await shell.getAttribute('data-data-mode'),'api');
  await search.fill(''); queryCounts.clear();
  await search.fill('6'); await search.fill('60'); await search.fill('600519');
  const apiResult=page.locator('.dashboard').locator('article').filter({hasText:'600519'});
  await apiResult.waitFor();
  // The 220ms window intentionally exceeds the search debounce so superseded queries can be proven not to dispatch.
  await new Promise(resolve => setTimeout(resolve, 220));
  assert.equal(queryCounts.get('600519'), 1, 'debounced API search should make one request for the settled query');
  assert.equal(queryCounts.has('6') || queryCounts.has('60'), false, 'superseded query requests should be cancelled before dispatch');
  const savedDashboardPreferences=page.waitForResponse(response=>response.url()==='http://127.0.0.1:8785/api/v1/preferences'&&response.request().method()==='PUT');
  await apiResult.getByRole('button', { name: '加入自选' }).click();
  assert.equal((await savedDashboardPreferences).status(),200);
  await page.waitForFunction(() => [...document.querySelectorAll('[role=option]')].some(option => [...option.querySelectorAll('button')].some(button => button.textContent === '加入自选' && button.disabled)));
  assert.deepEqual(preferences.workspace.groups['我的自选'], ['INS_SYN_00001'], 'Dashboard add must persist via Preferences workspace groups');
  await apiResult.waitFor();
  await apiResult.getByRole('button', { name: '查看行情' }).click();
  await page.getByRole('heading', { level: 2, name: '贵州茅台' }).waitFor();
  await page.getByTestId('quote-header').getByText(/600519/).waitFor();
  await page.getByText('INS_SYN_00001', { exact: true }).waitFor();
  await page.getByText(version, { exact: true }).waitFor();
  assert.equal(await shell.getAttribute('data-instrument-id'),'INS_SYN_00001');assert.equal(await shell.getAttribute('data-market'),'XSHG');assert.equal(await shell.getAttribute('data-data-version'),version);assert.equal(await shell.getAttribute('data-as-of'),'2025-01-01T07:00:00Z');
  await page.waitForFunction(() => document.querySelectorAll('.prototype-market-chart .market-subchart').length === 4 || Boolean(document.querySelector('.prototype-market-chart .data-status.state-error')), null, { timeout: 10000 });
  assert.equal(await page.locator('.prototype-market-chart .data-status.state-error').count(), 0, await page.locator('.prototype-market-chart').innerText());
  await page.getByText('API 主数据 · synthetic validation dataset').waitFor();
  await page.getByLabel('API 图表指标').waitFor();
  assert.equal(await page.getByLabel('Demo 图表指标').count(),0,'API market controls must not be labeled as Demo');
  assert.equal(await page.locator('.prototype-market-chart .market-subchart').count(), 4, 'API bars should populate the existing four-chart workspace');
  await page.getByRole('button',{name:'周K',exact:true}).click();
  await page.getByText(/周K由所选版本的 1d API 日线聚合/).waitFor();
  assert.ok(await page.locator('.prototype-market-chart .market-subchart').count()===4,'derived weekly bars should continue rendering through the API chart');
  await page.getByRole('button',{name:'日K',exact:true}).click();
  await page.getByText(/根 API 日K K 线/).waitFor();
  await page.getByLabel('行情起始日期').fill('2023-01-10'); const rangeResponse=page.waitForResponse(response=>{if(response.url()!=='http://127.0.0.1:8785/api/v1/bars'||response.request().method()!=='POST')return false;const body=response.request().postDataJSON();return body?.start==='2023-01-10'&&body?.end==='2023-02-10';}); await page.getByLabel('行情结束日期').fill('2023-02-10'); await rangeResponse;
  const rangedBars=barRequests.find(request=>request.start==='2023-01-10'&&request.end==='2023-02-10'); assert.ok(rangedBars,'the requested date range must produce a matching bars request'); assert.equal(rangedBars.version,version); assert.ok(rangedBars.as_of,'selected PIT timestamp must remain on range queries');await page.waitForFunction(()=>document.querySelector('.workspace-shell')?.getAttribute('data-date-start')==='2023-01-10'&&document.querySelector('.workspace-shell')?.getAttribute('data-date-end')==='2023-02-10');
  await page.getByRole('button',{name:'在研究中心使用此证券'}).click();
  await page.getByLabel('研究证券范围').waitFor();
  await page.getByRole('region',{name:'因子研究'}).waitFor();
  assert.equal(await page.getByLabel('研究证券范围').inputValue(),'INS_SYN_00001','market security identity must pass to API research');
  assert.equal(await page.getByLabel('研究数据版本').inputValue(),version,'market data version must pass to API research');
  await page.getByRole('button',{name:'用当前证券打开策略工作台'}).click();
  const apiStrategy=page.locator('.prototype-strategy');
  await apiStrategy.getByLabel('回测标的').waitFor();
  await page.getByText('尚无回测结果。编辑当前参数后可提交到现有 API 回测引擎；已保存的回测快照列在左侧历史中。').waitFor();
  assert.equal(await apiStrategy.getByLabel('回测标的').inputValue(),'INS_SYN_00001','Research instrument must pass to existing API backtest engine');
  assert.equal(await apiStrategy.getByLabel('数据版本').inputValue(),version,'Research data version must pass to backtest');
  const backtest=page.waitForResponse(response=>response.url().endsWith('/api/v1/backtest-runs')&&response.request().method()==='POST');
  await apiStrategy.getByRole('button',{name:'运行日线回测'}).click();
  assert.equal((await backtest).status(),200);await page.waitForFunction(()=>Boolean(document.querySelector('.workspace-shell')?.getAttribute('data-backtest-run-id')));assert.equal(await shell.getAttribute('data-instrument-id'),'INS_SYN_00001');assert.equal(await shell.getAttribute('data-data-version'),version);assert.equal(await shell.getAttribute('data-as-of'),'2025-01-01T07:00:00Z');assert.equal(await shell.getAttribute('data-date-start'),'2023-01-10');assert.equal(await shell.getAttribute('data-date-end'),'2023-02-10');
  await page.getByText('区间收益').waitFor();
  const metricValues=await page.getByTestId('backtest-summary').locator('[data-value]').evaluateAll(nodes=>nodes.map(node=>Number(node.dataset.value)));
  assert.ok(metricValues.some(value=>Math.abs(value+10)<0.001)&&metricValues.some(value=>Math.abs(value+14.285714)<0.001),'API strategy should show total return and peak-to-trough drawdown from the engine equity curve');
  const auditResponse=page.waitForResponse(response=>response.url().endsWith('/backtest-runs/fixture-run/ledger-audit')); await apiStrategy.getByRole('button',{name:'独立核对账本'}).click(); assert.equal((await auditResponse).status(),200); await page.locator('details[aria-label="独立账本核对"]').getByText(/PASS/).waitFor();
  await apiStrategy.getByRole('button',{name:'在 QC 查看此证券版本'}).click();
  await page.getByLabel('质量检查证券标识').waitFor();
  assert.equal(await page.getByLabel('质量检查证券标识').inputValue(),'INS_SYN_00001','Strategy security identity must pass to QC');
  assert.equal(await page.getByLabel('质量检查查询时点').inputValue(),'2025-01-01T07:00:00Z','selected PIT timestamp must pass from Dashboard through Market, Research and Strategy into QC');
  assert.equal(await page.getByLabel('质量检查结束日期').inputValue(),'2025-01-01','QC default range must end at the selected security context date');
  await page.getByText(version,{exact:true}).first().waitFor();
  await page.getByRole('navigation',{name:'业务导航'}).getByTestId('nav-market').click();
  await page.getByRole('button',{name:'★ 已加入自选'}).waitFor();
  await page.getByRole('button', { name: '★ 已加入自选' }).click();
  await page.getByRole('button', { name: '☆ 加入自选' }).waitFor();
  await page.reload();await page.getByLabel('业务数据模式').waitFor();await page.getByLabel('API 图表指标').waitFor();assert.equal(await shell.getAttribute('data-data-mode'),'api');assert.equal(await shell.getAttribute('data-instrument-id'),'INS_SYN_00001');assert.equal(await shell.getAttribute('data-market'),'XSHG');assert.equal(await shell.getAttribute('data-data-version'),version);assert.equal(await shell.getAttribute('data-as-of'),'2025-01-01T07:00:00Z');assert.equal(await shell.getAttribute('data-date-start'),'2023-01-10');assert.equal(await shell.getAttribute('data-date-end'),'2023-02-10');assert.ok(await shell.getAttribute('data-backtest-run-id'));
  await page.getByLabel('业务数据模式').selectOption('local');await page.waitForFunction(()=>document.querySelector('.workspace-shell')?.dataset.dataMode==='local'&&document.querySelector('.workspace-shell')?.dataset.instrumentId==='');assert.equal(await shell.getAttribute('data-data-version'),'');
  await page.getByLabel('业务数据模式').selectOption('demo');await page.getByLabel('Demo 图表指标').waitFor();assert.equal(await shell.getAttribute('data-data-mode'),'demo');assert.notEqual(await shell.getAttribute('data-instrument-id'),'INS_SYN_00001');assert.equal(await shell.getAttribute('data-data-version'),'');
  await page.getByLabel('业务数据模式').selectOption('api');await page.getByText('API 主数据 · synthetic validation dataset').waitFor();assert.equal(await shell.getAttribute('data-data-mode'),'api');assert.equal(await shell.getAttribute('data-instrument-id'),'INS_SYN_00001');assert.equal(await shell.getAttribute('data-data-version'),version);
  assert.deepEqual(preferences.workspace.groups['我的自选'], [], 'Market remove must update the same Preferences watchlist');
  assert.equal(await page.locator('.prototype-market-head').getByText('SYNTHETIC / DEMO · 非真实行情').count(), 0, 'API chart must not use the DEMO market label');
  await page.getByRole('navigation', { name: '业务导航' }).getByRole('button', { name: /工作台/ }).click();
  await page.getByRole('navigation', { name: '业务导航' }).getByTestId('nav-market').click();
  await page.getByText('API 主数据 · synthetic validation dataset').waitFor();
  assert.equal(await page.locator('.prototype-market-head .demo-pill').count(), 0, 'API mode must not route global market navigation into the Demo adapter');
  await page.getByRole('navigation', { name: '业务导航' }).getByRole('button', { name: /工作台/ }).click();
  await search.fill('none');
  await page.getByRole('status').filter({ hasText: '没有匹配证券 · API 主数据' }).waitFor();
  await search.fill('failure');
  await page.getByText(/API 搜索失败：AUTH_REQUIRED/).waitFor();
  await page.getByRole('button', { name: '重试', exact: true }).click();
  await page.getByRole('option', { name: /600519.*贵州茅台/ }).waitFor();
  await search.fill('multiple');
  await page.locator('[aria-label="证券搜索结果"] [role=option]').nth(1).waitFor();
  assert.equal(await page.locator('[aria-label="证券搜索结果"] [role=option]').count(), 2);
  await search.fill('auth');
  await page.getByLabel('API enrollment code').fill('test-only-not-a-real-credential-x');
  await page.getByRole('button', { name: '授权并重试' }).click();
  await page.getByRole('option', { name: /600519.*贵州茅台/ }).waitFor();
  assert.equal(await page.evaluate(() => JSON.stringify(localStorage).includes('test-only-not-a-real-credential')), false, 'enrollment code must not be persisted');
  const contract = await page.evaluate(async () => {
    const { createApiSecurityMasterService, createDemoSecurityMasterService } = await import('/src/services/securityMaster.ts');
    let requested = '';
    const api = createApiSecurityMasterService({ baseUrl: 'http://contract.test', fetchImpl: async input => { requested = String(input); return new Response(JSON.stringify({ version: 'b'.repeat(32), rows: [{ instrument_id: 'INS_SYN_1', issuer_id: 'ISS_SYN_1', exchange: 'XSHG', market: 'CN', asset_type: 'equity', timezone: 'Asia/Shanghai', listed_on: '2016-01-01', delisted_on: null, status: 'LISTED', aliases: [{ code: '600519', name: '贵州茅台', valid_from: '2016-01-01', valid_to: null }] }], total_count: 1, has_more: false, completeness: 'COMPLETE' }), { status: 200, headers: { 'content-type': 'application/json' } }); } });
    const result = await api.search({ query: '贵州茅台', on: '2026-12-21', versionId: 'b'.repeat(32), limit: 30 });
    const cancellation = new AbortController();
    const cancellable = createApiSecurityMasterService({ fetchImpl: (_input, init) => new Promise((_resolve, reject) => init.signal.addEventListener('abort', () => reject(init.signal.reason), { once: true })) });
    let cancelled = false; const pending = cancellable.search({ query: 'x', on: '2026-12-21' }, cancellation.signal).catch(error => { cancelled = String(error).includes('取消'); }); setTimeout(() => cancellation.abort(), 5); await pending;
    const slow = createApiSecurityMasterService({ timeoutMs: 5, fetchImpl: (_input, init) => new Promise((_resolve, reject) => init.signal.addEventListener('abort', () => reject(init.signal.reason), { once: true })) });
    let timedOut = false; try { await slow.search({ query: 'x', on: '2026-12-21' }); } catch (error) { timedOut = String(error).includes('超时'); }
    const demo = await createDemoSecurityMasterService().search({ query: '600519', on: '2026-12-21' });
    return { requested, version: result.version, code: result.records[0].code, synthetic: result.synthetic, source: result.source, cancelled, timedOut, demoSource: demo.source, demoCount: demo.records.length };
  });
  assert.match(contract.requested, /on=2026-12-21/);
  assert.match(contract.requested, /search=%E8%B4%B5%E5%B7%9E%E8%8C%85%E5%8F%B0/);
  assert.match(contract.requested, /version_id=/);
  assert.equal(contract.code, '600519'); assert.equal(contract.version, 'b'.repeat(32)); assert.equal(contract.synthetic, true); assert.equal(contract.source, 'API');
  assert.equal(contract.cancelled, true); assert.equal(contract.timedOut, true); assert.equal(contract.demoSource, 'SYNTHETIC / DEMO'); assert.equal(contract.demoCount, 1);
  assert.deepEqual(errors, []);
  console.log('API security master and Dashboard → Market → Research → Strategy → QC context handoff, API failure isolation, and watchlist persistence: PASS (synthetic contract fixture; not live backend integration)');
} finally {
  await browser.close();
  server.kill('SIGTERM');
}
