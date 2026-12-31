import { browserExecutable } from './browser_executable.mjs';
import assert from 'node:assert/strict';
import { chromium } from 'playwright-core';

const browser = await chromium.launch({ headless: true, executablePath: browserExecutable() });
try {
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  await page.goto('http://127.0.0.1:5173');
  await page.getByRole('textbox', { name: 'Dashboard 证券搜索' }).fill('600519');
  await page.getByRole('option').getByText('贵州茅台').click();

  const hosts = page.locator('.subchart-host');
  await page.locator('.rsi-subchart').waitFor({ state: 'visible' });
  await page.locator('.market-subchart').nth(3).waitFor({ state: 'visible' });
  const box = await hosts.first().boundingBox();
  const ranges = () => hosts.evaluateAll(nodes => nodes.map(node => JSON.parse(node.dataset.visibleRange || 'null')));

  await page.waitForFunction(() => {
    const nodes = [...document.querySelectorAll('.subchart-host')];
    return nodes.length === 4 && nodes.every(node => Boolean(node.dataset.visibleRange));
  });
  const before = await ranges();

  await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
  await page.mouse.wheel(0, -350);
  await page.waitForFunction(previous => {
    const current = JSON.parse(document.querySelector('.subchart-host')?.dataset.visibleRange || 'null');
    return current && Math.abs((current.to - current.from) - (previous.to - previous.from)) > 1;
  }, before[0]);
  const after = await ranges();
  assert.ok(after.every(Boolean));
  assert.ok(Math.abs((after[0].to - after[0].from) - (before[0].to - before[0].from)) > 1, 'real wheel changes visible span');
  for (const range of after) assert.ok(Math.abs(range.from - after[0].from) < 0.1 && Math.abs(range.to - after[0].to) < 0.1, 'wheel ranges synchronized');

  await page.mouse.down();
  await page.mouse.move(box.x + box.width / 2 + 90, box.y + box.height / 2, { steps: 10 });
  await page.mouse.up();
  await page.waitForFunction(previous => {
    const current = JSON.parse(document.querySelector('.subchart-host')?.dataset.visibleRange || 'null');
    return current && Math.abs(current.from - previous.from) > 0.1;
  }, after[0]);
  const dragged = await ranges();
  assert.ok(Math.abs(dragged[0].from - after[0].from) > 0.1, 'drag changes range');
  for (const range of dragged) assert.ok(Math.abs(range.from - dragged[0].from) < 0.1);

  await page.setViewportSize({ width: 1920, height: 1080 });
  await page.waitForFunction(previousWidth => document.querySelector('.subchart-host')?.getBoundingClientRect().width > previousWidth, box.width);
  assert.ok((await hosts.first().boundingBox()).width > box.width);

  await page.getByLabel('Demo 图表指标').selectOption('EMA');
  const current = await hosts.first().boundingBox();
  await page.mouse.move(current.x + current.width * 0.6, current.y + current.height * 0.5);
  await page.waitForFunction(() => {
    const times = [...document.querySelectorAll('.subchart-host')].map(node => node.dataset.crosshairTime);
    return times.length === 4 && Boolean(times[0]) && times.every(time => time === times[0]);
  });
  const times = await hosts.evaluateAll(nodes => nodes.map(node => node.dataset.crosshairTime));
  assert.ok(times[0]);
  assert.ok(times.every(time => time === times[0]), 'crosshair event time propagated');

  await page.getByLabel('MA 周期', { exact: true }).fill('8');
  await page.getByText('MA8　MA10　MA20　MA60', { exact: true }).waitFor();
  await page.waitForFunction(() => {
    const host = document.querySelector('.price-subchart .subchart-host');
    if (!host?.dataset.candleSeries || !host.dataset.maSeries) return false;
    const candles = JSON.parse(host.dataset.candleSeries);
    const ma = JSON.parse(host.dataset.maSeries);
    if (candles.length < 8 || !ma.length) return false;
    const expected = candles.slice(-8).reduce((sum, row) => sum + row.close, 0) / 8;
    return Math.abs(ma.at(-1).value - expected) < 1e-8;
  });

  await page.getByRole('button', { name: '切换属性栏' }).click();
  await page.getByRole('slider', { name: '属性栏宽度' }).fill('300');
  await page.waitForFunction(previousWidth => document.querySelector('.subchart-host')?.getBoundingClientRect().width < previousWidth, current.width);
  assert.ok((await hosts.first().boundingBox()).width < current.width, 'property panel resizes charts');

  const resized = await hosts.first().boundingBox();
  await page.getByRole('button', { name: '切换底部面板' }).click();
  await page.waitForFunction(previousHeight => document.querySelector('.subchart-host')?.getBoundingClientRect().height < previousHeight, resized.height);
  assert.ok((await hosts.first().boundingBox()).height < resized.height, 'dock resizes charts');

  console.log('real Chrome wheel, drag, synchronized time ranges, crosshair and responsive resize: PASS');
} finally {
  await browser.close();
}
