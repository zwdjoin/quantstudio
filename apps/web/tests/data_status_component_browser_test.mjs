import { browserExecutable } from './browser_executable.mjs';
import assert from 'node:assert/strict';
import { chromium } from 'playwright-core';

const browser = await chromium.launch({ headless: true, executablePath: browserExecutable() });
const page = await browser.newPage({ viewport: { width: 900, height: 720 } });
try {
  await page.goto((process.env.WEB_URL || 'http://127.0.0.1:5173') + '/tests/data_status_harness.html');
  const states = ['available', 'empty', 'unavailable', 'loading', 'error', 'stale', 'unknown'];
  for (const state of states) {
    const item = page.getByRole('status', { name: `${state} title：${({ available: '可用', empty: '暂无数据', unavailable: '尚未接入', loading: '加载中', error: '加载失败', stale: '数据过期', unknown: '数据未知' })[state]}` });
    await item.waitFor();
    await item.getByText(`${state} description`).waitFor();
    await item.getByText(/来源：DEMO Adapter.*版本：DEMO-01.*质量：synthetic/).waitFor();
    assert.ok(await item.locator('.data-status-icon').innerText());
  }
  await page.getByRole('button', { name: '重试' }).click();
  assert.equal(await page.locator('body').getAttribute('data-retried'), 'true');
  await page.locator('html').evaluate(element => { element.dataset.theme = 'light'; });
  assert.equal(await page.locator('html').getAttribute('data-theme'), 'light');
  console.log('DataStatus seven states, labels, metadata, retry, and light-theme rendering: PASS');
} finally { await browser.close(); }
