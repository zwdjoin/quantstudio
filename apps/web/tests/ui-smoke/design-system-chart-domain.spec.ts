import { test, expect } from './fixtures';

test.beforeEach(async ({ page }) => {
  await page.goto('/?chart-domain-gallery=1');
  await expect(page.getByTestId('chart-domain-gallery')).toBeVisible();
});

test('ChartContainer mounts a real synthetic chart and cleans up on unmount', async ({ page }) => {
  const chart = page.getByTestId('chart-canvas-canvas');
  await expect(chart).toHaveAttribute('data-chart-mounted', 'true');
  await expect(chart.locator('canvas').first()).toBeVisible();
  await expect(page.getByTestId('chart-lifecycle-counts')).toContainText('挂载：1 次');

  await page.getByRole('button', { name: '卸载图表' }).click();
  await expect(page.getByTestId('chart-unmounted')).toBeVisible();
  await expect(page.getByTestId('chart-lifecycle-counts')).toContainText('销毁：1 次');

  await page.getByRole('button', { name: '重新挂载图表' }).click();
  await expect(chart).toHaveAttribute('data-chart-mounted', 'true');
  await expect(page.getByTestId('chart-lifecycle-counts')).toContainText('挂载：2 次 · 销毁：1 次');
});

test('ChartContainer resizes with its host and follows semantic theme tokens', async ({ page }) => {
  const chart = page.getByTestId('chart-canvas-canvas');
  await expect(chart).toHaveAttribute('data-chart-theme', 'dark');
  const desktopWidth = Number(await chart.getAttribute('data-chart-width'));
  expect(desktopWidth).toBeGreaterThan(500);

  await page.setViewportSize({ width: 760, height: 900 });
  await expect.poll(async () => Number(await chart.getAttribute('data-chart-width'))).toBeLessThan(desktopWidth);
  await expect(chart).toHaveAttribute('data-chart-theme', 'dark');

  await page.getByTestId('chart-toggle-theme').click();
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'light');
  await expect(chart).toHaveAttribute('data-chart-theme', 'light');
});

test('ChartContainer exposes loading, empty, error and stale data states', async ({ page }) => {
  const chart = page.getByTestId('chart-canvas');
  await page.getByRole('button', { name: 'loading', exact: true }).click();
  await expect(chart).toHaveAttribute('data-chart-state', 'loading');
  await expect(chart).toContainText('加载中');

  await page.getByRole('button', { name: 'empty', exact: true }).click();
  await expect(chart).toHaveAttribute('data-chart-state', 'empty');
  await expect(chart).toContainText('暂无数据');

  await page.getByRole('button', { name: 'error', exact: true }).click();
  await expect(chart).toHaveAttribute('data-chart-state', 'error');
  await expect(chart.getByRole('button', { name: '重试' })).toBeVisible();
  await chart.getByRole('button', { name: '重试' }).click();
  await expect(chart).toHaveAttribute('data-chart-state', 'available');

  await page.getByRole('button', { name: 'stale', exact: true }).click();
  await expect(chart).toContainText('合成数据过期');
  await expect(chart).toContainText('SYNTHETIC_FIXTURE');
});

test('ChartToolbar controls period and indicator with accessible state', async ({ page }) => {
  const periods = page.getByRole('group', { name: '图表周期' });
  const day = periods.getByRole('button', { name: '日线' });
  await expect(day).toHaveAttribute('aria-pressed', 'true');
  await periods.getByRole('button', { name: '周线' }).click();
  await expect(periods.getByRole('button', { name: '周线' })).toHaveAttribute('aria-pressed', 'true');
  await page.getByLabel('技术指标').selectOption('RSI');
  await expect(page.getByTestId('chart-lifecycle-counts')).toContainText('指标：RSI');
});

test('QuoteHeader, FactorTable and BacktestSummary preserve explicit financial semantics', async ({ page }) => {
  const quote = page.getByTestId('quote-header');
  await expect(quote).toContainText('SYN-600000');
  await expect(quote).toContainText('合成样本证券');
  await expect(quote).toContainText('¥12.86');
  await expect(quote).toContainText('SYNTHETIC_FIXTURE');

  const factors = page.getByRole('table', { name: '因子研究结果' });
  await expect(factors).toContainText('盈利质量');
  await expect(factors).toContainText('0.8234');
  await expect(factors).toContainText('—');
  await factors.getByRole('button', { name: '因子', exact: true }).click();
  await expect(factors.locator('tbody tr').first()).toContainText('价格动量');

  const summary = page.getByTestId('backtest-summary');
  await expect(summary).toContainText('累计收益');
  await expect(summary).toContainText('最大回撤');
  await expect(summary).toContainText('SYNTHETIC / DEMO · 非真实回测');
});

test('chart and domain gallery stays within desktop and compact viewports', async ({ page }, testInfo) => {
  for (const viewport of [{ width: 1920, height: 1080 }, { width: 1440, height: 900 }, { width: 1024, height: 768 }, { width: 760, height: 900 }]) {
    await page.setViewportSize(viewport);
    await expect(page.getByRole('heading', { name: '图表与量化业务组件' })).toBeVisible();
    const dimensions = await page.evaluate(() => ({ width: document.documentElement.clientWidth, scroll: document.documentElement.scrollWidth }));
    expect(dimensions.scroll, JSON.stringify(dimensions)).toBeLessThanOrEqual(dimensions.width + 1);
    await testInfo.attach(`ds04-gallery-${viewport.width}x${viewport.height}`, { body: await page.screenshot({ fullPage: true }), contentType: 'image/png' });
  }
});

test('chart and domain gallery emits no uncaught browser errors', async ({ page, diagnostics }) => {
  await page.getByRole('button', { name: '周线' }).click();
  await page.getByLabel('技术指标').selectOption('EMA');
  await page.getByRole('button', { name: 'error', exact: true }).click();
  await page.getByTestId('chart-toggle-theme').click();
  expect(diagnostics.pageErrors, diagnostics.pageErrors.join('\n')).toEqual([]);
  expect(diagnostics.consoleErrors, diagnostics.consoleErrors.join('\n')).toEqual([]);
});
