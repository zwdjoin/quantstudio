import { browserExecutable } from './browser_executable.mjs';
import assert from 'node:assert/strict';
import { createHash, randomBytes } from 'node:crypto';
import { existsSync } from 'node:fs';
import { mkdir, mkdtemp, readFile, rm } from 'node:fs/promises';
import { join, resolve } from 'node:path';
import { tmpdir } from 'node:os';
import { setTimeout as delay } from 'node:timers/promises';
import { createRequire } from 'node:module';
import { spawn } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const require = createRequire(import.meta.url);
const { chromium } = require('playwright-core');
const webRoot = resolve(fileURLToPath(new URL('..', import.meta.url)));
const projectRoot = resolve(webRoot, '../..');
const apiPort = Number(process.env.IMPORT_API_PORT || 8785);
const base = `http://127.0.0.1:${apiPort}`;
const webPort = Number(process.env.IMPORT_WEB_PORT || 5184);
const webUrl = `http://127.0.0.1:${webPort}/`;
const webOrigin = new URL(webUrl).origin;
const python = process.env.PFRT_PYTHON || 'python3';
const chromiumPath = browserExecutable();
const nativeToken = randomBytes(32).toString('hex');
const enrollmentCode = randomBytes(32).toString('hex');
await mkdir(join(projectRoot, 'work'), { recursive: true });
const temp = await mkdtemp(join(projectRoot, 'work', 'import-http-'));
const fixture = join(temp, 'selected.json');
const syntheticWorkerE2E = process.env.PFRT_TEST_LOCAL_WORKER === '1';
const workerDataRoot = syntheticWorkerE2E ? await mkdtemp(join(tmpdir(), 'pfrt-worker-http-')) : null;
const localRoot = syntheticWorkerE2E ? join(workerDataRoot, 'store') : process.env.PFRT_TEST_LOCAL_DAY_ROOT;
const localSource = syntheticWorkerE2E ? join(workerDataRoot, 'source') : process.env.PFRT_TEST_LOCAL_DAY_SOURCE;
delete process.env.PFRT_TEST_LOCAL_DAY_ROOT;
delete process.env.PFRT_TEST_LOCAL_DAY_SOURCE;
delete process.env.PFRT_TEST_LOCAL_WORKER;
let browser;
let web;
let server;

function spawnGroup(command, args, options) {
  return spawn(command, args, { ...options, detached: process.platform !== 'win32', stdio: ['ignore', 'pipe', 'pipe'] });
}

async function stop(proc) {
  if (!proc) return;
  if (process.platform === 'win32') { if (proc.exitCode === null) proc.kill('SIGTERM'); }
  else { try { process.kill(-proc.pid, 'SIGTERM'); } catch {} }
  if (proc.exitCode === null) await Promise.race([new Promise(resolve => proc.once('close', resolve)), delay(3000)]);
  if (process.platform === 'win32') { if (proc.exitCode === null) proc.kill('SIGKILL'); }
  else { try { process.kill(-proc.pid, 'SIGKILL'); } catch {} }
}

async function waitFor(url, expectedStatus, proc, label) {
  let lastStatus = 'no response';
  for (let i = 0; i < 160; i += 1) {
    if (proc?.exitCode !== null && proc?.exitCode !== undefined) { await delay(50); throw new Error(`${label} exited: ${proc.exitCode}; output=${proc?.startupOutput || ''}`); }
    try {
      const response = await fetch(url, { headers: { Origin: webOrigin } });
      lastStatus = response.status;
      if (response.status === expectedStatus) return;
    } catch (error) { lastStatus = String(error); }
    await delay(75);
  }
  throw new Error(`${label} did not become ready; last=${lastStatus}; output=${proc?.startupOutput || ''}`);
}

async function startServer() {
  const launcher=syntheticWorkerE2E?[resolve(projectRoot,'backend/tests/market/serve_worker_fixture.py')]:['-m','pfrt.market.serve'];
  const child = spawnGroup(python, [...launcher, '--root', temp, '--port', String(apiPort),'--web-port',String(webPort), ...(localRoot ? ['--local-day-root',localRoot] : []), ...(syntheticWorkerE2E ? ['--local-day-source',localSource,'--local-backup-root',join(workerDataRoot,'backups'),'--local-restore-root',join(workerDataRoot,'restores')] : [])], {
    cwd: projectRoot,
    env: { ...process.env, PYTHONPATH: resolve(projectRoot, 'backend/src'),
      PFRT_NATIVE_TOKEN: nativeToken, PFRT_WEB_ENROLLMENT: enrollmentCode },
  });
  child.startupOutput = '';
  child.stdout.on('data', data => { child.startupOutput += data.toString(); });
  child.stderr.on('data', data => { child.startupOutput += data.toString(); });
  server = child;
  await waitFor(`${base}/api/v1/preferences`, 401, child, 'M1.2 API');
  return child;
}

async function startWeb() {
  const occupied = await fetch(webUrl).then(() => true).catch(() => false);
  assert.equal(occupied, false, `port ${webPort} must be free for the isolated Vite app`);
  const child = spawnGroup(resolve(webRoot, 'node_modules/.bin/vite'), ['--mode', 'review', '--host', '127.0.0.1', '--port', String(webPort), '--strictPort'], {
    cwd: webRoot,
    env: { ...process.env, VITE_PFRT_API_PORT:String(apiPort) },
  });
  child.startupOutput = '';
  child.stdout.on('data', data => { child.startupOutput += data.toString(); });
  child.stderr.on('data', data => { child.startupOutput += data.toString(); });
  web = child;
  await waitFor(webUrl, 200, child, 'Vite Web');
  return child;
}

async function pair(page) {
  await page.getByLabel('本地配对码').fill(enrollmentCode);
  await page.getByRole('button', { name: '本地授权' }).click();
  await page.getByText('● 已连接', { exact: false }).waitFor();
}

try {
  const free = await fetch(`${base}/api/v1/preferences`).then(() => true).catch(() => false);
  assert.equal(free, false, `port ${apiPort} must be free for the isolated HTTP backend`);
  const seed = spawn(python, [resolve(projectRoot, 'backend/tests/market/prepare_import_http_fixture.py'), temp, fixture, '--day-gap'], {
    cwd: projectRoot,
    env: { ...process.env, PYTHONPATH: resolve(projectRoot, 'backend/src') },
    stdio: 'inherit',
  });
  const seedCode = await new Promise((resolve, reject) => {
    seed.once('error', reject);
    seed.once('close', resolve);
  });
  assert.equal(seedCode, 0, 'synthetic seed setup failed');
  if (syntheticWorkerE2E) {
    const daySeed=spawn(python,[resolve(projectRoot,'backend/tests/market/prepare_worker_http_fixture.py'),workerDataRoot],{
      cwd:projectRoot,env:{...process.env,PYTHONPATH:resolve(projectRoot,'backend/src')},stdio:'inherit'});
    const dayCode=await new Promise((resolve,reject)=>{daySeed.once('error',reject);daySeed.once('close',resolve)});
    assert.equal(dayCode,0,'synthetic local DayStore fixture setup failed');
  }
  await startServer();
  await startWeb();
  browser = await chromium.launch({ headless: true, executablePath: chromiumPath, args: ['--no-sandbox'] });
  let context = await browser.newContext();
  let page = await context.newPage();
  const browserDiagnostics = { console: [], pageErrors: [], failedRequests: [], badResponses: [], apiResponses: [] };
  page.on('console', message => browserDiagnostics.console.push({ type: message.type(), text: message.text() }));
  page.on('pageerror', error => browserDiagnostics.pageErrors.push(String(error)));
  page.on('requestfailed', request => browserDiagnostics.failedRequests.push({ url: request.url(), error: request.failure()?.errorText }));
  page.on('response', response => {
    const item = { status: response.status(), url: response.url() };
    if (new URL(response.url()).pathname.startsWith('/api/v1/')) browserDiagnostics.apiResponses.push(item);
    if (response.status() >= 400) browserDiagnostics.badResponses.push(item);
  });
  const initialBars = page.waitForResponse(r => new URL(r.url()).pathname === '/api/v1/bars');
  void initialBars.catch(() => {});
  await page.goto(webUrl);
  assert.equal(await page.evaluate(() => typeof window.__PFRT), 'object', 'review-mode chart probe must be available after app load');
  const indicatorResponse = page.waitForResponse(r => new URL(r.url()).pathname === '/api/v1/indicators/evaluate');
  void indicatorResponse.catch(() => {});
  await page.getByLabel('API 集成工作区').selectOption('行情');
  await pair(page);
  const probeAfterPair = await page.evaluate(() => ({ type: typeof window.__PFRT, url: location.href }));
  assert.equal(probeAfterPair.type, 'object', `review-mode chart probe must survive local API pairing (${JSON.stringify(probeAfterPair)})`);
  const initialBarsResponse = await initialBars;
  assert.equal(initialBarsResponse.status(), 200);
  const initialVersion = (await initialBarsResponse.json()).version;
  const indicatorResponseValue = await indicatorResponse;
  const indicatorValue = await indicatorResponseValue.json();
  try { await page.waitForFunction(version => window.__PFRT?.maVersion === version, initialVersion); }
  catch (error) {
    console.error('Initial market chart diagnostics:', JSON.stringify({ expectedVersion: initialVersion, indicatorVersion: indicatorValue.version, probeType: await page.evaluate(() => typeof window.__PFRT), probe: await page.evaluate(() => window.__PFRT), page: await page.evaluate(() => ({ url: location.href, title: document.title, scriptUrls: [...document.scripts].map(script => script.src) })), ...browserDiagnostics }, null, 2));
    throw error;
  }
  const plottedAverage = await page.evaluate(() => window.__PFRT.maSamples.find(point => point.time === '2024-01-04')?.value);
  assert.equal(plottedAverage, 11, 'MA(3) overlay must align with its final visible close');
  await page.getByLabel('指标周期').fill('2');
  await page.waitForFunction(() => window.__PFRT?.maFormula === 'MA(C,2)' && window.__PFRT.maSamples.some(point => point.time === '2024-01-04' && point.value === 11.5));
  await page.getByLabel('指标周期').fill('4');
  await page.waitForFunction(() => window.__PFRT?.maFormula === 'MA(C,4)' && window.__PFRT.maState === 'insufficient-window');
  assert.match(await page.getByLabel('指标图例').innerText(), /窗口不足/);
  await page.getByLabel('图表指标').selectOption('EMA');
  await page.getByLabel('指标周期').fill('3');
  await page.waitForFunction(() => window.__PFRT?.maFormula === 'EMA(C,3)' && window.__PFRT.maSamples.some(point => point.time === '2024-01-04' && point.value === 11.25));
  await page.getByLabel('图表指标').selectOption('MA');
  await page.waitForFunction(() => window.__PFRT?.maFormula === 'MA(C,3)' && window.__PFRT.maSamples.some(point => point.time === '2024-01-04' && point.value === 11));
  await page.getByLabel('价格口径').selectOption('adjusted');
  await page.getByRole('button', { name: '加载历史' }).click();
  await page.waitForFunction(() => window.__PFRT?.maSamples.some(point => point.time === '2024-01-04' && point.value === 7.5));
  await page.getByLabel('证券搜索').fill('SYN00000');
  await page.locator('.quote-row[data-instrument="INS_SYN_00000"]').click();
  await page.getByRole('button', { name: '加入自选' }).click();
  await page.getByRole('button', { name: '保存工作空间' }).click();
  await page.getByText('自选与工作空间已事务保存').waitFor();
  await page.getByRole('button', { name: '自选', exact: true }).click();
  assert.equal(await page.locator('.quote-row[data-instrument="INS_SYN_00000"]').count(), 1, 'saved fixed list must render after selecting watchlist view');
  const savedPreferences = await fetch(`${base}/api/v1/preferences`, {
    headers: { Origin: 'tauri://localhost', Authorization: `Bearer ${nativeToken}` },
  }).then(async response => {
    assert.equal(response.status, 200);
    return response.json();
  });
  assert.deepEqual(savedPreferences.workspace.groups['我的自选'], ['INS_SYN_00000']);
  assert.equal(savedPreferences.workspace.price_view, 'adjusted');
  await page.getByLabel('API 集成工作区').selectOption('指标');
  await page.getByTestId('workspace-page-header').getByRole('heading', { name: '技术指标与公式资产' }).waitFor();
  await page.getByRole('button', { name: '计算指标' }).click();
  await page.getByText('数据版本 ' + initialVersion, { exact: false }).waitFor();
  await page.getByText('基准 2024-01-04 复权研究口径', { exact: false }).waitFor();
  assert.match(await page.locator('.indicator-table').innerText(), /2024-01-04[\s\S]*7\.5/);
  await page.getByLabel('业务数据模式').selectOption('api');
  let failProviderVersionsOnce=true;
  let providerVersionRequests=0;
  await page.route('**/api/v1/data-center/provider-versions',async route=>{
    providerVersionRequests++;
    if(failProviderVersionsOnce){failProviderVersionsOnce=false;await route.fulfill({status:503,contentType:'application/json',body:JSON.stringify({detail:'LOCAL_DAY_UNAVAILABLE'})});return;}
    await route.continue();
  });
  let failOverviewOnce=false;
  await page.route('**/api/v1/data-center/overview',async route=>{
    if(failOverviewOnce){failOverviewOnce=false;await route.fulfill({status:503,contentType:'application/json',body:JSON.stringify({detail:'CENTER_TEMPORARILY_UNAVAILABLE'})});return;}
    await route.continue();
  });
  await page.getByLabel('API 集成工作区').selectOption('数据中心');
  await page.getByRole('heading',{name:'JSON 日线预览'}).waitFor();
  assert.equal(await page.getByRole('navigation',{name:'业务导航'}).getByRole('button',{name:'数据中心'}).count(),1,'import remains inside the single Data Center entry');
  const dataCenter=page.getByRole('region',{name:'数据中心总览'});
  if(localRoot) {
    await dataCenter.getByRole('alert').filter({hasText:'Provider Raw 版本读取失败'}).waitFor();
    assert.equal(await dataCenter.getByText('暂无 Provider Raw 版本',{exact:true}).count(),0,'provider versions HTTP failure must not masquerade as an empty catalog');
    await dataCenter.getByRole('button',{name:'重试 Provider Raw 版本'}).click();
    await dataCenter.getByText('暂无 Provider Raw 版本',{exact:true}).waitFor();
    assert.ok(providerVersionRequests>=2,'configured catalog retries the failed request');
  } else {
    await dataCenter.getByRole('status').filter({hasText:'本地 Raw 存储未配置'}).waitFor();
    assert.equal(providerVersionRequests,0,'unconfigured catalog must not request provider versions');
  }
  failOverviewOnce=true;
  await dataCenter.getByRole('button',{name:'刷新数据中心'}).click();
  await dataCenter.getByRole('alert').filter({hasText:'数据中心读取失败'}).waitFor();
  assert.equal(await dataCenter.getByText('Raw 数据集',{exact:true}).count(),0,'failed catalog refresh must clear stale overview and version data');
  await dataCenter.getByRole('button',{name:'刷新数据中心'}).click();
  await dataCenter.getByText('Raw 数据集',{exact:true}).waitFor();
  await page.unroute('**/api/v1/data-center/provider-versions');
  await page.unroute('**/api/v1/data-center/overview');
  if (!localRoot) {
    const overview=dataCenter;
    await overview.getByText('本地 Raw 数据目录尚未启用').waitFor();
    await overview.getByText(/Worker 未启用/).waitFor();
    assert.equal(await overview.getByRole('alert').count(),0);
  }
  if (localRoot) {
    const raw = page.getByLabel('本机原始日线');
    await raw.getByRole('button',{name:'读取原始目录'}).click();
    await raw.locator('code').first().waitFor();
    for (const symbol of ['sh600000','sz000001','bj920001']) {
      await raw.getByLabel('市场与代码').fill(symbol);
      await raw.getByRole('button',{name:'查询 Raw 版本'}).click();
      await raw.locator('tbody tr').first().waitFor();
      assert.equal(await raw.locator('tbody tr').count(),20);
    }
    await raw.getByRole('button',{name:'清除显示'}).click();
    assert.equal(await raw.locator('tbody').count(),0);
    if (syntheticWorkerE2E) {
      const overview=raw.getByRole('region',{name:'数据中心总览'});
      await overview.getByText(/Worker 运行中/).waitFor();
      const provider=overview.locator('article').filter({hasText:'synthetic-csv'});
      await provider.getByRole('button',{name:'检查连接'}).click();
      await provider.getByText('AVAILABLE').waitFor();
      await provider.getByRole('button',{name:'预览来源'}).click();
      const preview=overview.getByRole('region',{name:'来源只读预览'});
      await preview.getByLabel('起始日期').fill('2024-01-01');
      await preview.getByLabel('结束日期').fill('2024-01-03');
      await preview.getByRole('button',{name:'读取首批'}).click();
      await preview.getByText(/SYN/).waitFor();
      await preview.getByRole('button',{name:'关闭预览'}).click();
      await provider.getByRole('button',{name:'创建 Raw 导入'}).click();
      const ingest=overview.getByRole('region',{name:'Raw 导入任务'});
      await ingest.getByLabel('起始日期').fill('2024-01-01');
      await ingest.getByLabel('结束日期').fill('2024-01-03');
      page.once('dialog',dialog=>dialog.accept());
      await ingest.getByRole('button',{name:'确认创建导入'}).click();
      await overview.getByText(/任务 .*succeeded/).waitFor({timeout:30000});
      await overview.getByText(/synthetic-csv · daily · 1 条/).waitFor();
      page.once('dialog',dialog=>dialog.accept());
      await provider.getByRole('button',{name:'暂停来源'}).click();
      await provider.getByRole('button',{name:'启用来源'}).waitFor();
      page.once('dialog',dialog=>dialog.accept());
      await provider.getByRole('button',{name:'启用来源'}).click();
      await provider.getByRole('button',{name:'暂停来源'}).waitFor();
      const sourceSettings=overview.getByRole('button',{name:'设置数据源'});
      assert.equal(await sourceSettings.count(),1,'configured LocalDay source should expose its real settings operation');
      await sourceSettings.click();
      const sourceForm=overview.locator('form').filter({hasText:'接受新的导入任务'});
      await sourceForm.getByRole('checkbox').uncheck();
      await sourceForm.getByRole('button',{name:'保存'}).click();
      await overview.getByText(/暂停新任务/).waitFor();
      await overview.getByRole('button',{name:'设置数据源'}).click();
      const enableSourceForm=overview.locator('form').filter({hasText:'接受新的导入任务'});
      await enableSourceForm.getByRole('checkbox').check();
      await enableSourceForm.getByRole('button',{name:'保存'}).click();
      await overview.getByText(/接受新任务/).waitFor();
      await overview.getByRole('button',{name:'查询交易日期'}).click();
      await overview.getByText('交易日期与时段').waitFor();
      const qualityForm=overview.locator('form').filter({hasText:'生成质量报告'});
      await qualityForm.getByLabel('合成版本').fill(initialVersion);
      await qualityForm.getByLabel('证券标识').fill('INS_SYN_00000');
      await qualityForm.getByLabel('开始日期').fill('2024-01-02');
      await qualityForm.getByLabel('结束日期').fill('2024-01-04');
      await qualityForm.getByLabel('查询时点').fill('2024-01-10T00:00:00Z');
      await qualityForm.getByRole('button',{name:'生成质量报告'}).click();
      await overview.getByRole('region',{name:'日历质量报告'}).getByText(/覆盖 1/).waitFor();
      await overview.getByText(/通达信本地日线/).waitFor();
      await overview.getByRole('button',{name:'查看版本血缘'}).first().click();
      await overview.getByRole('region',{name:'版本血缘'}).getByText(/来源指纹/).waitFor();
      await overview.getByRole('button',{name:'查看此版本质量'}).first().click();
      await raw.getByText(/质量报告/).first().waitFor();
      await raw.getByRole('button',{name:'读取原始目录'}).click();
      await raw.locator('code').first().waitFor();
      await raw.getByRole('button',{name:'后台任务'}).click();
      const advance=spawn(python,[resolve(projectRoot,'backend/tests/market/advance_worker_http_fixture.py'),workerDataRoot],{
        cwd:projectRoot,env:{...process.env,PYTHONPATH:resolve(projectRoot,'backend/src')},stdio:'inherit'});
      const advanced=await new Promise((resolve,reject)=>{advance.once('error',reject);advance.once('close',resolve)});
      assert.equal(advanced,0,'generated Raw source should advance without importing user data');
      await raw.getByLabel('任务类型').selectOption('LOCAL_INCREMENTAL');
      await raw.getByRole('button',{name:'创建任务'}).click();
      await raw.getByText(/LOCAL_INCREMENTAL · succeeded/).waitFor({timeout:10000});
      await overview.getByRole('button',{name:'刷新数据中心'}).click();
      const activate=overview.getByRole('button',{name:'切换读取版本'});
      await activate.first().waitFor();
      page.once('dialog',dialog=>dialog.accept());
      await activate.first().click();
      await raw.getByText(/LOCAL_ACTIVATE · succeeded/).waitFor({timeout:15000});
      const providerTask=raw.locator('article').filter({hasText:/PROVIDER_INGEST · succeeded/});
      await providerTask.getByRole('button',{name:'查看检查点与批次'}).click();
      await providerTask.locator('pre').getByText(/"state": "COMPLETE"/).waitFor();
      assert.match(await raw.innerText(),/关联数据版本/);
      await raw.locator('article').filter({hasText:/LOCAL_INCREMENTAL · succeeded/}).getByRole('button',{name:'查看执行日志'}).click();
      await raw.locator('pre').filter({hasText:'"state": "PUBLISHED"'}).first().waitFor();
      page.once('dialog',dialog=>dialog.accept());
      await overview.getByRole('button',{name:'创建备份任务'}).click();
      await raw.getByRole('button',{name:'后台任务'}).click();
      await raw.getByText(/LOCAL_BACKUP · succeeded/).waitFor({timeout:15000});
      await overview.getByRole('button',{name:'刷新数据中心'}).click();
      await overview.getByRole('button',{name:'恢复到独立目录'}).first().waitFor();
      page.once('dialog',dialog=>dialog.accept());
      await overview.getByRole('button',{name:'恢复到独立目录'}).first().click();
      await raw.getByText(/LOCAL_RESTORE · succeeded/).waitFor({timeout:15000});
      await overview.getByRole('button',{name:'检查存储健康'}).click();
      await overview.getByRole('region',{name:'存储健康报告'}).getByText(/CLEAN/).waitFor();
      console.log('PASS: Data Center catalog, quality, Worker backup and independent restore over HTTP');
      console.log('PASS: authenticated Chrome HTTP task creation, real Worker, real LocalDayUpdateHandler and DayStore publication (synthetic only)');
    }
    console.log('PASS: local raw archive over authenticated HTTP across three markets');
  }
  const catalog = page.getByLabel('资产目录');
  await catalog.getByText(initialVersion, {exact:true}).waitFor();
  assert.match(await catalog.innerText(), /project-test-only/);
  await page.getByLabel('选择 JSON 文件').setInputFiles(fixture);
  await page.getByRole('button', { name: '校验并预览' }).click();
  await page.getByText('合成数据 · synthetic-m11 · project-test-only · 原始价格', { exact: false }).waitFor();
  const selectedBytes = await readFile(fixture);
  const selectedHash = createHash('sha256').update(selectedBytes).digest('hex');
  assert.match(await page.locator('.preview-table').innerText(), /11/);
  assert.equal(await page.getByRole('button', { name: '确认并发布导入' }).isEnabled(), true);
  const previewVersion = await fetch(`${base}/api/v1/bootstrap?as_of=2025-01-01T00%3A00%3A00Z`, {
    headers: { Origin: 'tauri://localhost', Authorization: `Bearer ${nativeToken}` },
  }).then(async response => (await response.json()).version);
  assert.equal(previewVersion, initialVersion, 'preflight must not publish a dataset');

  let dropFirstImportResponse = true;
  let committedWithoutAck;
  await page.route(`${base}/api/v1/imports`, async route => {
    const response = await route.fetch();
    const body = await response.json();
    if (dropFirstImportResponse) {
      dropFirstImportResponse = false;
      committedWithoutAck = body;
      assert.equal(response.status(), 200);
      assert.equal(body.idempotent_replay, false, 'the first request must publish a new version');
      await route.abort('connectionreset');
      return;
    }
    await route.fulfill({
      status: response.status(),
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify(body),
    });
  });
  await page.getByRole('button', { name: '确认并发布导入' }).click();
  await page.locator('.preview-error').waitFor();
  assert.equal(committedWithoutAck.input_sha256, selectedHash);
  assert.equal(await page.getByText(/导入已提交/).count(), 0, 'a dropped receipt must not be shown as a confirmed client result');

  const importResponsePromise = page.waitForResponse(r => new URL(r.url()).pathname === '/api/v1/imports');
  // Capture the real response before the import-triggered navigation can
  // discard Chromium's response body.
  let resolveNextBars;
  const nextBarsPromise = new Promise(resolve => { resolveNextBars = resolve; });
  const postImportRequests = [];
  page.on('request', request => { if (request.url().includes('/api/v1/')) postImportRequests.push(request.url()); });
  await page.route(`${base}/api/v1/bars`, async route => {
    const response = await route.fetch();
    const data = await response.json();
    await route.fulfill({ response });
    resolveNextBars({ data });
  });
  await page.getByRole('button', { name: '确认并发布导入' }).click();
  const importResponse = await importResponsePromise;
  assert.equal(importResponse.status(), 200);
  assert.deepEqual(importResponse.request().postDataBuffer(), selectedBytes);
  assert.equal(importResponse.request().postData().includes(fixture), false, 'local path leaked in HTTP body');
  const receipt = await importResponse.json();
  assert.equal(receipt.idempotent_replay, true, 'retry after a lost response must replay the committed receipt');
  assert.equal(receipt.version, committedWithoutAck.version, 'lost-response retry must not publish a second version');
  assert.equal(receipt.input_sha256, selectedHash);
  assert.equal(receipt.quality_status, 'VALIDATED_SYNTHETIC');
  assert.equal(receipt.license, 'project-test-only');
  assert.notEqual(receipt.version, initialVersion);
  let nextBarsTimer;
  const plotted = await Promise.race([
    nextBarsPromise,
    new Promise((_, reject) => {
      nextBarsTimer = setTimeout(async () => reject(new Error(`Timed out waiting for post-import bars; requests=${postImportRequests.join(',')}; footer=${await page.locator('footer').innerText().catch(() => 'unavailable')}`)), 20000);
    }),
  ]).finally(() => clearTimeout(nextBarsTimer));
  const plottedData = plotted.data;
  assert.equal(plottedData.version, receipt.version);
  assert.equal(plottedData.rows.find(row => row.trade_date === '2024-01-02').close, '11');
  assert.equal(plottedData.rows.find(row => row.trade_date === '2024-01-02').revision, 2);
  await page.waitForFunction(version=>document.querySelector('.workspace-shell')?.getAttribute('data-data-version')===version&&document.querySelector('.workspace-shell')?.getAttribute('data-instrument-id')==='INS_SYN_00000',receipt.version);assert.equal(await page.locator('.workspace-shell').getAttribute('data-date-start'),'2024-01-02');assert.equal(await page.locator('.workspace-shell').getAttribute('data-date-end'),'2024-01-02');
  const history = await fetch(`${base}/api/v1/versions?limit=10`, {
    headers: { Origin: 'tauri://localhost', Authorization: `Bearer ${nativeToken}` },
  }).then(async response => (await response.json()).versions);
  assert.deepEqual(history.map(item => item.version), [receipt.version, initialVersion]);
  const oldVersionData = await fetch(`${base}/api/v1/bars`, {
    method: 'POST',
    headers: { Origin: 'tauri://localhost', Authorization: `Bearer ${nativeToken}`, 'Content-Type': 'application/json' },
    body: JSON.stringify({ instrument_id: 'INS_SYN_00000', start: '2024-01-02', end: '2024-01-02', as_of: '2025-01-01T00:00:00Z', price_view: 'raw', anchor: '2024-01-02', version: initialVersion }),
  }).then(async response => (await response.json()));
  assert.equal(oldVersionData.version, initialVersion);
  assert.equal(oldVersionData.rows.find(row => row.trade_date === '2024-01-02').close, '10');
  assert.equal(oldVersionData.rows.find(row => row.trade_date === '2024-01-02').revision, 1);
  const historicalFacts = await fetch(`${base}/api/v1/query`, {
    method: 'POST',
    headers: { Origin: 'tauri://localhost', Authorization: `Bearer ${nativeToken}`, 'Content-Type': 'application/json' },
    body: JSON.stringify({ version: initialVersion, dataset: 'facts', as_of: '2025-01-01T00:00:00Z', instruments: ['INS_SYN_00000'], start: '2023-12-31', end: '2023-12-31', limit: 100 }),
  }).then(async response => {
    assert.equal(response.status, 200);
    return response.json();
  });
  assert.equal(historicalFacts.version, initialVersion);
  assert.equal(historicalFacts.rows.length, 2);
  assert.ok(historicalFacts.rows.every(row => row.value === '1234.125'));
  await page.getByLabel('业务数据模式').selectOption('api');
  await page.getByLabel('API 集成工作区').selectOption('基本面');
  await page.getByRole('heading', { name: '基本面事实查询' }).waitFor();
  await page.getByRole('button', { name: '查询基本面' }).click();
  await page.getByText('API · project-test-only · 2 项', { exact: false }).waitFor();
  assert.match(await page.locator('.fundamentals-table').innerText(), /2023-12-31[\s\S]*1234\.125[\s\S]*CNY \/ CNY_1000/);
  await page.getByLabel('API 集成工作区').selectOption('行情');

  await stop(web); web = null;
  await stop(server); server = null;
  await startServer();
  await startWeb();
  await context.close();
  context = await browser.newContext();
  page = await context.newPage();
  const restartedBarsPromise = page.waitForResponse(r => new URL(r.url()).pathname === '/api/v1/bars');
  await page.goto(webUrl);
  await page.getByLabel('API 集成工作区').selectOption('行情');
  await pair(page);
  const restartedBars = await restartedBarsPromise;
  assert.equal(restartedBars.status(), 200);
  const persisted = await restartedBars.json();
  assert.equal(persisted.version, receipt.version, 'restart must open latest committed data version');
  assert.equal(persisted.rows.find(row => row.trade_date === '2024-01-02').close, '5.50000000', 'restart must retain the saved adjusted research view');
  assert.equal(persisted.rows.find(row => row.trade_date === '2024-01-02').revision, 2);
  const restartedPreferences = await fetch(`${base}/api/v1/preferences`, {
    headers: { Origin: 'tauri://localhost', Authorization: `Bearer ${nativeToken}` },
  }).then(async response => {
    assert.equal(response.status, 200);
    return response.json();
  });
  assert.deepEqual(restartedPreferences.workspace.groups['我的自选'], ['INS_SYN_00000']);
  assert.equal(restartedPreferences.workspace.price_view, 'adjusted');
  await page.getByRole('button', { name: '自选', exact: true }).click();
  assert.equal(await page.locator('.quote-row[data-instrument="INS_SYN_00000"]').count(), 1, 'saved fixed list must render after API and Web restart');
  assert.match(await page.locator('footer').innerText(), new RegExp(receipt.version.slice(0, 12)));
  await page.getByLabel('业务数据模式').selectOption('api');
  await page.getByLabel('API 集成工作区').selectOption('数据中心');
  await page.getByLabel('资产目录').getByText(receipt.version,{exact:true}).waitFor();
  const day = Buffer.alloc(32);
  [20240102,1000,1100,900,1000].forEach((value,index)=>day.writeUInt32LE(value,4*index));
  day.writeFloatLE(1000,20);
  day.writeUInt32LE(100,24);
  await page.getByLabel('选择 JSON 文件').setInputFiles({name:'shSYN00002.day',mimeType:'application/octet-stream',buffer:day});
  const available = page.getByLabel('合成可用时间');
  await available.fill('2024-01-02T07:01:00Z');
  await page.getByRole('button',{name:'校验并预览'}).click();
  await page.locator('.preview-table').waitFor();
  assert.match(await page.locator('.preview-table').innerText(), /INS_SYN_00002[\s\S]*10/);
  await available.fill('2024-01-02T06:00:00Z');
  assert.equal(await page.getByRole('button',{name:'确认并发布导入'}).count(),0);
  await available.fill('2024-01-02T07:01:00Z');
  await page.getByRole('button',{name:'校验并预览'}).click();
  const confirmed = page.waitForResponse(r => new URL(r.url()).pathname === '/api/v1/imports');
  await page.getByRole('button',{name:'确认并发布导入'}).click();
  const dayReceipt = await (await confirmed).json();
  assert.equal(dayReceipt.imported_rows, 1);
  assert.notEqual(dayReceipt.version, receipt.version);
  const result = await fetch(`${base}/api/v1/bars`, {
    method:'POST',
    headers:{Origin:'tauri://localhost',Authorization:`Bearer ${nativeToken}`,'Content-Type':'application/json'},
    body:JSON.stringify({instrument_id:'INS_SYN_00002', start:'2024-01-02', end:'2024-01-02',
      as_of:'2025-01-01T00:00:00Z',price_view:'raw',anchor:'2024-01-02',version:dayReceipt.version})
  }).then(r=>r.json());
  assert.equal(result.rows[0].close,'10.00');
  console.log('PASS: synthetic .day gap publication and query');
  await page.getByLabel('业务数据模式').selectOption('api');
  await page.getByLabel('API 集成工作区').selectOption('数据中心');
  const csv = 'instrument_id,trade_date,open,high,low,close,volume,turnover,available_at,revision\nINS_SYN_00002,2024-01-03,10,11,9,10.50,100,1050,2024-01-03T08:00:00Z,1';
  await page.getByLabel('选择 JSON 文件').setInputFiles({name:'daily.csv',mimeType:'text/csv',buffer:Buffer.from(csv)});
  await page.getByRole('button',{name:'校验并预览'}).click();
  await page.locator('.preview-table').waitFor();
  assert.match(await page.locator('.preview-table').innerText(), /2024-01-03/);
  const csvResponse = page.waitForResponse(r => new URL(r.url()).pathname === '/api/v1/imports');
  await page.getByRole('button',{name:'确认并发布导入'}).click();
  const csvReceipt = await (await csvResponse).json();
  assert.equal(csvReceipt.imported_rows,1);
  const csvQuery = await fetch(`${base}/api/v1/bars`, {
    method:'POST', headers:{Origin:'tauri://localhost',Authorization:`Bearer ${nativeToken}`,'Content-Type':'application/json'},
    body:JSON.stringify({instrument_id:'INS_SYN_00002',start:'2024-01-03',end:'2024-01-03',
      as_of:'2025-01-01T00:00:00Z',price_view:'raw',anchor:'2024-01-03',version:csvReceipt.version})
  }).then(r=>r.json());
  assert.equal(csvQuery.rows[0].close,'10.50');
  console.log('PASS: synthetic CSV publication and query');
  console.log('PASS: real HTTP import with dropped commit response and idempotent retry, persisted search and fixed watchlist across restart, immutable version history, PIT historical bars and fundamentals, configurable MA/EMA overlays and insufficient-window legend, raw/adjusted MA(3) overlay and MA(C,3) workbench, future-function guard, and API/Web restart persistence');
} finally {
  if (browser) await browser.close();
  await stop(web);
  await stop(server);
  if (workerDataRoot) await rm(workerDataRoot,{recursive:true,force:true});
  await rm(temp, { recursive: true, force: true });
}
