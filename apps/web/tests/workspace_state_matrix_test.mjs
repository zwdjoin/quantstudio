import { browserExecutable } from './browser_executable.mjs';
import assert from 'node:assert/strict';
import { chromium } from 'playwright-core';

const browser = await chromium.launch({ headless: true, executablePath: browserExecutable() });
const base = process.env.WEB_URL || 'http://127.0.0.1:5173';
try {
  for (const viewport of [{ width: 1440, height: 900 }, { width: 1920, height: 1080 }]) {
    const page = await browser.newPage({ viewport });
    await page.goto(base);
    const install = async (name, fn) => page.evaluate(async ([name, fnText]) => {
      const { mockPrototypeAdapter: adapter } = await import('/src/services/prototype.ts');
      window.__adapterBackup ||= {}; window.__adapterBackup[name] ||= adapter[name];
      adapter[name] = (0, eval)(`(${fnText})`);
    }, [name, fn.toString()]);
    const restore = async name => page.evaluate(async name => {
      const { mockPrototypeAdapter: adapter } = await import('/src/services/prototype.ts');
      if (window.__adapterBackup?.[name]) adapter[name] = window.__adapterBackup[name];
    }, name);
    const nav = label => page.getByRole('navigation', { name: '业务导航' }).getByRole('button', { name: new RegExp(label) });

    // Research initial loading, success, empty and both themes. Adapter controls the delayed loading state.
    await install('runResearch', async function (definition) { await new Promise(resolve => setTimeout(resolve, 220)); return window.__researchEmpty ? [] : window.__researchLong ? Array.from({ length: 160 }, (_, i) => ({ id: `LONG-${i}`, code: `${String(i).padStart(6, '0')}`, name: `合成证券${i}`, sector: 'DEMO', price: `${i + 1}`, percent: '+0.1%' })) : window.__adapterBackup.runResearch(definition); });
    await nav('研究中心').click();
     await page.getByRole('navigation', { name: '模块内页面导航' }).getByRole('tab', { name: '研究总览' }).click();
    await page.getByText('研究初始加载中', { exact: true }).waitFor();
    await page.getByText('筛选结果（12）', { exact: true }).waitFor();
    await page.getByRole('button', { name: '切换主题' }).click();
    await page.getByText('筛选结果（12）', { exact: true }).waitFor();
    await page.evaluate(() => { window.__researchEmpty = true; });
    await page.getByRole('button', { name: '运行筛选' }).click();
    await page.getByText('筛选结果（0）', { exact: true }).waitFor();
    assert.match(await page.locator('.research-results').innerText(), /SYNTHETIC \/ DEMO/);
    await page.evaluate(() => { window.__researchEmpty = false; window.__researchLong = true; });
    await page.getByRole('button', { name: '运行筛选' }).click();
    await page.getByText('筛选结果（160）', { exact: true }).waitFor();
    const researchScroll = await page.locator('.research-results').evaluate(el => ({ overflow: el.scrollHeight > el.clientHeight, header: getComputedStyle(el.querySelector('th')).position, runVisible: [...document.querySelectorAll('button')].find(b => b.textContent === '运行筛选')?.getBoundingClientRect().height > 0 }));
    assert.equal(researchScroll.overflow, true, `research content must scroll at ${viewport.width}`);
    assert.equal(researchScroll.header, 'sticky');
    assert.equal(researchScroll.runVisible, true);
    await install('runResearch', async function () { throw new Error('deterministic state test failure'); });
    await page.getByRole('button', { name: '运行筛选' }).click();
    await page.getByText('筛选失败 · DEMO', { exact: true }).waitFor();
    await restore('runResearch');
    await page.getByRole('button', { name: '重试', exact: true }).click();
    await page.getByText(/筛选结果（12）|筛选结果（160）/).waitFor();

    // Navigation isolation: leaving failed research for QC must not carry research error UI.
    await install('runResearch', async function () { throw new Error('isolation failure'); });
    await page.getByRole('button', { name: '运行筛选' }).click();
    await page.getByText('筛选失败 · DEMO', { exact: true }).waitFor();
    await nav('验证中心').click();
    assert.equal(await page.getByText('筛选失败 · DEMO', { exact: true }).count(), 0);

    // QC has no initial read by contract. Validate empty -> loading -> success -> error -> retry success.
    await page.getByText('暂无验证记录', { exact: true }).waitFor();
    await install('runValidation', async function (scope, progress) { progress?.(0); await new Promise(resolve => setTimeout(resolve, 240)); progress?.(100); return window.__qcFail ? Promise.reject(new Error('controlled failure')) : window.__adapterBackup.runValidation(scope, progress); });
    await page.getByRole('button', { name: '运行模拟验证' }).click();
    await page.getByText('模拟验证 0%').waitFor();
    await page.getByRole('button', { name: /DEMO-QC-/ }).waitFor({ timeout: 5000 });
    assert.equal(await page.locator('.qc-summary').count(), 1);
    await page.evaluate(() => { window.__qcFail = true; });
    await page.getByRole('button', { name: '运行模拟验证' }).click();
    await page.getByText('验证请求失败 · DEMO', { exact: true }).waitFor();
    await page.evaluate(() => { window.__qcFail = false; });
    await page.getByRole('button', { name: '重试', exact: true }).click();
    await page.getByText('验证记录（2）', { exact: true }).waitFor({ timeout: 5000 });
    await install('runValidation', async function (scope) { const item = await window.__adapterBackup.runValidation(scope); item.checks = Array.from({ length: 80 }, (_, i) => ({ name: `长证据项 ${i}`, result: i % 9 ? '通过' : '失败', detail: `SYNTHETIC / DEMO 证据说明 ${i}` })); return item; });
    await page.getByRole('button', { name: '运行模拟验证' }).click();
    await page.getByText('验证记录（3）', { exact: true }).waitFor({ timeout: 5000 });
    const qcScroll = await page.locator('.qc-detail').evaluate(el => ({ overflow: el.scrollHeight > el.clientHeight, preOverflow: el.querySelector('pre').scrollHeight > el.querySelector('pre').clientHeight }));
    assert.equal(qcScroll.overflow, true, `QC detail must scroll at ${viewport.width}`);
    await page.getByRole('button', { name: '切换主题' }).click();
    assert.equal(await page.locator('.qc-summary').count(), 1);

    // Data dataset list and preview long-content scrolling; importing is an operation, not an initial request.
    await install('getDatasets', async function () { await new Promise(resolve => setTimeout(resolve, 200)); return Array.from({ length: 100 }, (_, i) => ({ id: `LONG-DS-${i}`, name: `合成数据集 ${i}`, version: `DEMO-${i}`, rows: i + 1, quality: '演示检查', source: 'SYNTHETIC / DEMO', updatedAt: '2026-12-21' })); });
    await nav('数据中心').click();
    assert.equal(await page.getByRole('region',{name:'数据运营'}).count(),0,'Demo data center must not mount API Worker operations');
    await page.getByText('数据集加载中', { exact: true }).waitFor();
    await page.getByText('数据集（100）', { exact: true }).waitFor();
    const datasetScroll = await page.locator('.data-workarea aside').evaluate(el => ({ overflow: el.scrollHeight > el.clientHeight, buttonVisible: [...el.querySelectorAll('button')].some(b => b.getBoundingClientRect().height > 0) }));
    assert.equal(datasetScroll.overflow, true, `dataset list must scroll at ${viewport.width}`);
    assert.equal(datasetScroll.buttonVisible, true);
    await install('simulateImport', async function () { if (window.__importFail) throw new Error('controlled import failure'); return window.__adapterBackup.simulateImport('controlled.csv'); });
    await page.evaluate(() => { window.__importFail = true; });
    await page.getByRole('button', { name: '开始模拟导入' }).click();
    await page.getByText('模拟导入失败', { exact: true }).waitFor();
    await page.evaluate(() => { window.__importFail = false; });
    await page.getByRole('button', { name: '重试', exact: true }).click();
    await page.getByText(/模拟导入完成/).waitFor();
    await page.getByRole('button', { name: '切换主题' }).click();
    await page.getByText('数据集（100）', { exact: true }).waitFor();

    // Empty dataset list is a valid data state, not a failed initial load.
    await nav('验证中心').click();
    await install('getDatasets', async function () { return []; });
    await nav('数据中心').click();
    await page.getByText('暂无数据集', { exact: true }).waitFor();

    // No cross-page state pollution: data error is not rendered on Dashboard; watchlist and market context remain independent.
    await nav('工作台').click();
    assert.equal(await page.getByText('模拟导入失败', { exact: true }).count(), 0);
    await page.getByRole('textbox', { name: 'Dashboard 证券搜索' }).fill('600519');
    await page.getByRole('option').getByText('贵州茅台').click();
    await page.getByRole('heading', { level: 2, name: '贵州茅台' }).waitFor();
    await page.getByTestId('quote-header').getByText(/600519/).waitFor();
    await nav('^行情
    await page.getByRole('heading', { level: 2, name: '贵州茅台' }).waitFor();
    await page.getByTestId('quote-header').getByText(/600519/).waitFor();
    await page.close();
  }
  console.log('Research/QC/data status matrix, retries, long-content scroll and page isolation at 1440/1920: PASS');
} finally { await browser.close(); }
).click();
    await page.getByRole('heading', { level: 2, name: '贵州茅台' }).waitFor();
    await page.getByTestId('quote-header').getByText(/600519/).waitFor();
    await page.close();
  }
  console.log('Research/QC/data status matrix, retries, long-content scroll and page isolation at 1440/1920: PASS');
} finally { await browser.close(); }
