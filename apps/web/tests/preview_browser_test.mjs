import { browserExecutable } from './browser_executable.mjs';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { mkdtemp, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { setTimeout as delay } from 'node:timers/promises';
import { createRequire } from 'node:module';
import { existsSync } from 'node:fs';
import { spawn } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const require = createRequire(import.meta.url);
const { chromium } = require('playwright-core');
const root = resolve(fileURLToPath(new URL('..', import.meta.url)));
const webPort = Number(process.env.PREVIEW_WEB_PORT || 5184);
const url = process.env.PREVIEW_WEB_URL || `http://127.0.0.1:${webPort}/`;
const executablePath = browserExecutable();
const previewPath = 'http://127.0.0.1:8785/api/v1/preview';
const bytes = Buffer.from(JSON.stringify({ selected: true, synthetic: true }));
const digest = createHash('sha256').update(bytes).digest('hex');
const temp = await mkdtemp(join(tmpdir(), 'pfrt-preview-browser-'));
const file = join(temp, 'selected-synthetic.json');
const vite = spawn('npm', ['run', 'dev', '--', '--host', '127.0.0.1', '--port', String(webPort), '--strictPort'], {
  cwd: root,
  stdio: 'ignore',
  detached: process.platform !== 'win32',
});
let browser;

try {
  await writeFile(file, bytes);
  let ready = false;
  for (let i = 0; i < 100; i += 1) {
    if (vite.exitCode !== null) throw new Error(`Vite exited with ${vite.exitCode}`);
    try {
      const response = await fetch(url);
      ready = response.ok;
      if (ready) break;
    } catch {}
    await delay(50);
  }
  assert.equal(ready, true, 'Vite did not become ready');
  browser = await chromium.launch({ headless: true, executablePath, args: ['--no-sandbox'] });
  const page = await browser.newPage();
  let directoryRequests = 0;
  let sampleRequests = 0;
  let historyRequests = 0;
let importHistoryRequests = 0;
let storageRequests = 0;
  const version = 'c'.repeat(64);
  let exactUploadVerified = false;
  await page.route('http://127.0.0.1:8785/**', async route => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    if (path === '/api/v1/catalog') return route.fulfill({json:{free_bytes:0,versions:[],sources:[]}});
    if (path === '/api/v1/local-day') {
      if (++directoryRequests === 1) return route.fulfill({status:404});
      return route.fulfill({json:{version,files:1,partitions:1,records:1,quarantined:0}});
    }
    if (path === '/api/v1/local-day/sample') {
      sampleRequests++;
      assert.equal(new URL(request.url()).search, '?symbol=sh000000&version='+version);
      return route.fulfill({json:{rows:[{trade_date:20240102,open_raw:100,high_raw:110,low_raw:90,close_raw:105,volume_raw:12345}]}});
    }
    if (path === '/api/v1/local-day/history') {
      historyRequests++;
      assert.equal(new URL(request.url()).search, '?symbol=sh000000&version='+version+'&limit=500&offset=0');
      return route.fulfill({json:{scope:'LOCAL_REAL_RAW',dataset_layer:'RAW',symbol:'sh000000',
        source_file_hash:'d'.repeat(64),source_version:version,imported_at:'2026-12-26T00:00:00Z',
        price_basis:'ORIGINAL_FILE_CANDIDATE; adjustment status UNKNOWN',field_semantics:'UNKNOWN',
        standard_allowed:false,strict_pit_allowed:false,total:1,limit:500,offset:0,
        rows:[{source_row:0,trade_date:20240102,open_raw:100,high_raw:110,low_raw:90,
          close_raw:105,amount_raw:12.5,volume_raw:12345,tail_raw:7,quality:'UNCHECKED_UNITS'}]}});
    }
    if (path === '/api/v1/local-day/imports') {
      importHistoryRequests++;
      return route.fulfill({json:{runs:[{run_id:'run-test',state:'PUBLISHED',events:[{state:'RECEIVED'},{state:'PARSED'},{state:'QUARANTINED'},{state:'VALIDATED'},{state:'PUBLISHED'}]}]}});
    }
    if (path === '/api/v1/local-day/storage') {
      storageRequests++;
      return route.fulfill({json:{status:'CLEAN',referenced_parts:1,orphan_parts:0,automatic_deletion:false}});
    }
    if (path === '/api/v1/preferences') {
      return route.fulfill({ json: { revision: 0, workspace: null } });
    }
    if (path === '/api/v1/bootstrap') {
      return route.fulfill({ json: {
        version: 'a'.repeat(32), source: 'synthetic-m11', quality: 'VALIDATED_SYNTHETIC',
        synthetic: true, calendar: [], instruments: [],
        preferences: { revision: 0, workspace: null }, history_rows: 0, completeness: 'COMPLETE',
      } });
    }
    if (path === '/api/v1/versions') {
      return route.fulfill({ json: { versions: [{ version: 'a'.repeat(32), source: 'synthetic-m11', license: 'project-test-only', quality_status: 'VALIDATED_SYNTHETIC', synthetic: true }], returned_count: 1, completeness: 'COMPLETE' } });
    }
    if (path === '/api/v1/bars') {
      return route.fulfill({ json: {
        version: 'a'.repeat(32), source: 'synthetic-m11', quality: 'VALIDATED_SYNTHETIC',
        synthetic: true, rows: [], returned_count: 0, completeness: 'COMPLETE',
      } });
    }
    if (path === '/api/v1/indicators/evaluate') {
      return route.fulfill({ json: { version: 'a'.repeat(32), indicator_version: 'm04.2', dates: [], values: [], returned_count: 0, synthetic: true } });
    }
    if (path === '/api/v1/preview') {
      assert.equal(request.method(), 'POST');
      assert.deepEqual(request.postDataBuffer(), bytes);
      assert.equal(request.headers()['x-as-of'], '2025-01-01T00:00:00Z');
      assert.equal(request.headers()['content-type'], 'application/json');
      assert.equal(request.headers()['content-disposition'], undefined);
      assert.equal(request.postData().includes(file), false);
      exactUploadVerified = true;
      return route.fulfill({ json: {
        synthetic: true, source: 'synthetic-m11', license: 'project-test-only',
        input_sha256: digest, as_of: '2025-01-01T00:00:00.000000+00:00', price_mode: 'raw',
        rows: [{ instrument_id: 'INS_SYN_00000', trade_date: '2024-01-02', revision: 1,
          open: '10', high: '11', low: '9', close: '10', volume: '100', status: 'TRADING' }],
        quarantined: [],
      } });
    }
    return route.fulfill({ status: 404, body: 'not mocked' });
  });

  await page.goto(url);
  await page.getByLabel('业务数据模式').selectOption('api');
  await page.getByLabel('API 集成工作区').selectOption('数据中心');
  const raw = page.getByLabel('本机原始日线');
  await raw.waitFor();
  assert.equal(directoryRequests,0);
  await raw.getByText('读取原始目录').click();
  await raw.getByText(/服务未开启/).waitFor();
  await raw.getByText('读取原始目录').click();
  await raw.getByText(version).waitFor();
  await raw.getByRole('button',{name:'导入历史'}).click();
  await raw.getByText('导入 PUBLISHED · run-test').waitFor();
  await raw.getByRole('button',{name:'存储盘点'}).click();
  await raw.getByText('本地存储 · CLEAN · 只读盘点').waitFor();
  assert.equal(importHistoryRequests,1);
  assert.equal(storageRequests,1);
  const query = raw.getByText('查询 Raw 版本');
  const input = raw.getByLabel('市场与代码');
  await input.fill('../invalid');
  assert.equal(await query.isEnabled(),false);
  await input.fill('sh000000');
  assert.equal(sampleRequests,0);
  await query.click();
  await raw.getByText('12345').waitFor();
  await raw.getByText('12.5').waitFor();
  assert.equal(historyRequests,1);
  await input.fill('sz000000');
  assert.equal(await raw.locator('table').count(),0);
  await raw.getByText('清除显示').click();
  assert.equal(await raw.getByText(version).count(),0);
  await page.getByLabel('选择 JSON 文件').setInputFiles(file);
  await page.getByRole('button', { name: '校验并预览' }).click();
  await page.getByText('合成数据 · synthetic-m11 · project-test-only · 原始价格', { exact: false }).waitFor();
  assert.equal(exactUploadVerified, true);
  assert.match(await page.locator('.preview-table').innerText(), /INS_SYN_00000/);
  await page.locator('#preview-chart').waitFor();
  assert.equal(await page.getByLabel('预览标的').inputValue(), 'INS_SYN_00000');
  console.log('PASS: selected bytes only; returned SHA-256 verified; synthetic preview, Raw Dataset lifecycle and storage UI rendered (mock API)');
} finally {
  if (browser) await browser.close();
  if (vite.pid && vite.exitCode === null) {
    if (process.platform === 'win32') vite.kill('SIGTERM');
    else { try { process.kill(-vite.pid, 'SIGTERM'); } catch {} }
  }
  await rm(temp, { recursive: true, force: true });
}
