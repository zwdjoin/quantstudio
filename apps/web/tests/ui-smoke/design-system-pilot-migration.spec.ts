import { test, expect, installApiFixture, expectNoHorizontalOverflow } from './fixtures';

test('DEMO dashboard uses the shared page header and keeps its market summary usable', async ({ page }, testInfo) => {
  await page.goto('/');
  const primaryLabels = page.locator('.primary-nav-list .primary-nav-label');
  const expectedPrimaryLabels = ['工作台', '行情', '研究中心', '策略实验室', '验证中心', '资产中心', '数据中心', '研究知识库', '系统管理'];

  for (const viewport of [{ width: 1440, height: 900 }, { width: 1024, height: 768 }]) {
    await page.setViewportSize(viewport);
    await expect(primaryLabels).toHaveText(expectedPrimaryLabels);
    for (let index = 0; index < expectedPrimaryLabels.length; index += 1) {
      const label = primaryLabels.nth(index);
      await expect(label).toBeVisible();
      const bounds = await label.boundingBox();
      expect(bounds?.width ?? 0, `primary navigation label width: ${expectedPrimaryLabels[index]}`).toBeGreaterThan(20);
    }
  }

  await page.getByTestId('nav-dashboard').click();
  await expect(page.getByTestId('page-header')).toContainText('市场总览');
  await expect(page.getByRole('navigation', { name: '工作台页面' })).toBeVisible();
  await expect(page.getByRole('textbox', { name: 'Dashboard 证券搜索' })).toBeVisible();

  for (const viewport of [{ width: 1440, height: 900 }, { width: 1024, height: 768 }]) {
    await page.setViewportSize(viewport);
    await expectNoHorizontalOverflow(page);
    await testInfo.attach(`ds06-dashboard-${viewport.width}x${viewport.height}`, { body: await page.screenshot({ fullPage: true }), contentType: 'image/png' });
  }
});

test('DEMO market reuses QuoteHeader and ChartToolbar without changing chart interactions', async ({ page }, testInfo) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto('/');
  expect(page.viewportSize()).toEqual({ width: 1440, height: 900 });
  await page.getByRole('textbox', { name: 'Dashboard 证券搜索' }).fill('600519');
  await page.getByRole('option').getByText('贵州茅台').click();

  await expect(page.getByTestId('page-header')).toContainText('行情分析');
  const quote = page.getByTestId('quote-header');
  await expect(quote).toContainText('600519');
  await expect(quote).toContainText('贵州茅台');
  await expect(quote).toContainText('SYNTHETIC / DEMO');

  const periods = page.getByRole('group', { name: '图表周期' });
  await expect(periods.getByRole('button', { name: '日K' })).toHaveAttribute('aria-pressed', 'true');
  await periods.getByRole('button', { name: '周K' }).click();
  await expect(page.locator('.price-subchart')).toContainText('周K K 线');
  await page.getByLabel('Demo 图表指标').selectOption('EMA');
  await expect(page.locator('.indicator-subchart')).toContainText('EMA 技术指标');
  await expect(page.locator('.market-subchart')).toHaveCount(4);
  await expect(page.locator('.subchart-host')).toHaveCount(4);
  await expect.poll(() => page.locator('.subchart-host canvas').count()).toBeGreaterThanOrEqual(4);
  const chartMounts = await page.locator('.subchart-host').evaluateAll(nodes => nodes.map(node => (node as HTMLElement).dataset.chartMounted));
  expect(chartMounts).toEqual(['true', 'true', 'true', 'true']);
  await expectNoHorizontalOverflow(page);
  const pageHeaderBounds = await page.getByTestId('page-header').boundingBox();
  const quoteHeaderBounds = await quote.boundingBox();
  expect(pageHeaderBounds?.width ?? 0, 'market page header remains readable at 1440px').toBeGreaterThan(200);
  expect(quoteHeaderBounds?.width ?? 0, 'market quote header remains readable at 1440px').toBeGreaterThan(250);
  await testInfo.attach('ds06-market-1440x900', { body: await page.screenshot({ fullPage: true }), contentType: 'image/png' });
  await page.setViewportSize({ width: 1024, height: 768 });
  await expectNoHorizontalOverflow(page);
  const narrowPageHeader = await page.getByTestId('page-header').boundingBox();
  const narrowQuoteHeader = await quote.boundingBox();
  expect(narrowPageHeader?.width ?? 0, 'market page header remains readable at 1024px').toBeGreaterThan(200);
  expect(narrowQuoteHeader?.width ?? 0, 'market quote header remains readable at 1024px').toBeGreaterThan(200);
  await testInfo.attach('ds06-market-1024x768', { body: await page.screenshot({ fullPage: true }), contentType: 'image/png' });
});

test('DEMO strategy uses the shared page header and BacktestSummary', async ({ page }, testInfo) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto('/');
  expect(page.viewportSize()).toEqual({ width: 1440, height: 900 });
  await page.getByTestId('nav-strategy').click();
  await expect(page.getByTestId('page-header')).toContainText('策略实验室');
  await expect(page.getByTestId('page-header')).toContainText('SYNTHETIC / DEMO');

  await page.getByRole('button', { name: '▶ 运行模拟回测' }).click();
  const summary = page.getByTestId('backtest-summary');
  await expect(summary).toBeVisible({ timeout: 10000 });
  await expect(summary).toContainText('累计收益');
  await expect(summary).toContainText('最大回撤');
  await expect(summary).toContainText('SYNTHETIC / DEMO');
  await expectNoHorizontalOverflow(page);
  await testInfo.attach('ds06-strategy-1440x900', { body: await page.screenshot({ fullPage: true }), contentType: 'image/png' });
  await page.setViewportSize({ width: 1024, height: 768 });
  await expectNoHorizontalOverflow(page);
  await testInfo.attach('ds06-strategy-1024x768', { body: await page.screenshot({ fullPage: true }), contentType: 'image/png' });
});

test('API dashboard and strategy keep the same page-level header structure', async ({ page }) => {
  await installApiFixture(page);
  await page.goto('/');
  await page.getByTestId('data-mode-select').selectOption('api');

  await page.getByTestId('nav-dashboard').click();
  await expect(page.getByTestId('page-header')).toContainText('市场总览');
  await expect(page.getByTestId('page-header')).toContainText('API · SYNTHETIC VALIDATION');

  await page.getByTestId('nav-strategy').click();
  await expect(page.getByTestId('page-header')).toContainText('策略实验室');
  await expect(page.getByTestId('page-header')).toContainText('API · 合成日线研究回测');
  await expect(page.getByText('回测配置')).toBeVisible();
});
