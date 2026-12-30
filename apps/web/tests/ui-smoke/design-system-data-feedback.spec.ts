import { test, expect, installApiFixture } from './fixtures';

test.beforeEach(async ({ page }) => {
  await page.goto('/?data-feedback-gallery=1');
  await expect(page.getByTestId('data-feedback-gallery')).toBeVisible();
});

test('DataStatus preserves seven states, provenance and retry contract', async ({ page }) => {
  const status = page.getByTestId('gallery-data-status');
  await expect(status).toHaveAttribute('data-state', 'available');
  await expect(status).toContainText('来源：SYNTHETIC_FIXTURE');
  await expect(status).toContainText('质量：SYNTHETIC_ONLY');

  for (const state of ['available', 'empty', 'unavailable', 'loading', 'error', 'stale', 'unknown']) {
    await page.getByRole('button', { name: state, exact: true }).click();
    await expect(status).toHaveAttribute('data-state', state);
    await expect(status).toHaveAttribute('aria-live', state === 'error' ? 'assertive' : 'polite');
  }
  await page.getByRole('button', { name: 'error', exact: true }).click();
  await status.getByRole('button', { name: '重试' }).click();
  await expect(page.getByTestId('feedback-retry-count')).toContainText('重试触发：1 次');
});

test('MetricCard, FinancialValue and PriceChange preserve units and market direction', async ({ page }) => {
  await expect(page.locator('[data-value="1234567.89"]')).toBeVisible();
  await expect(page.getByText('¥1,234,567.89', { exact: true })).toBeVisible();
  await expect(page.getByText('股', { exact: true })).toBeVisible();
  await expect(page.locator('[data-direction="up"]').first()).toBeVisible();
  await expect(page.locator('[data-direction="down"]').first()).toBeVisible();
  await expect(page.locator('[data-direction="flat"]').first()).toBeVisible();
  await expect(page.getByText('缺失', { exact: true })).toBeVisible();

  const upColor = await page.locator('[data-direction="up"]').first().evaluate(node => getComputedStyle(node).color);
  const downColor = await page.locator('[data-direction="down"]').first().evaluate(node => getComputedStyle(node).color);
  expect(upColor).not.toBe(downColor);
  await expect(page.getByText('SYNTHETIC / DEMO · 不代表真实账户')).toBeVisible();
});

test('DataTable sorts with TanStack and renders a useful empty state', async ({ page }) => {
  const table = page.getByRole('table', { name: '合成证券样本表' });
  const firstRow = table.locator('tbody tr').first();
  await expect(firstRow).toContainText('SYN-600000');
  await page.getByRole('button', { name: /证券代码/ }).click();
  await expect(table.locator('tbody tr').first()).toContainText('SYN-000001');
  await expect(table.locator('thead th').first()).toHaveAttribute('aria-sort', 'ascending');

  await page.getByRole('button', { name: '切换空数据示例' }).click();
  const emptyTable = page.getByRole('table', { name: '空数据示例表' });
  await expect(emptyTable.getByText('暂无证券记录')).toBeVisible();
  await expect(emptyTable.getByText('调整筛选条件或检查数据版本后重试。')).toBeVisible();
});

test('EmptyState, ErrorState, LoadingState and Skeleton expose correct semantics', async ({ page }) => {
  await expect(page.getByRole('status').filter({ hasText: '暂无研究结果' })).toBeVisible();
  const error = page.getByRole('alert').filter({ hasText: '数据读取失败' });
  await expect(error).toBeVisible();
  await error.getByRole('button', { name: '重试' }).click();
  await expect(page.getByTestId('feedback-retry-count')).toContainText('重试触发：1 次');
  await expect(page.getByRole('status').filter({ hasText: '正在计算' })).toHaveAttribute('aria-busy', 'true');
  await expect(page.getByTestId('gallery-skeletons').locator('[aria-hidden="true"]')).toHaveCount(3);
  await expect(page.getByTestId('gallery-skeletons').locator('[aria-hidden="true"]').first()).toBeVisible();
});

test('RuntimeStatusPanel remains presentational and never sends an enrollment request', async ({ page }) => {
  let sessionRequests = 0;
  page.on('request', request => { if (request.url().endsWith('/session') && request.method() === 'POST') sessionRequests += 1; });
  const panel = page.getByTestId('runtime-status-panel');
  await expect(panel).toContainText('healthy');
  await expect(panel).toContainText('fixture-runtime-v1');
  await expect(panel).toContainText('unavailable');

  await panel.getByLabel('浏览器一次性配对码').fill('SYNTHETIC-NOT-A-REAL-CODE');
  await panel.getByRole('button', { name: '建立会话' }).click();
  await expect(panel).toContainText('合成验证：未发送授权请求');
  await expect(panel.getByLabel('浏览器一次性配对码')).toHaveValue('');
  expect(sessionRequests).toBe(0);
});

test('existing RuntimeStatus keeps health retry and session enrollment behavior', async ({ page }) => {
  await installApiFixture(page);
  let healthRequests = 0;
  let sessionPayload: unknown;
  await page.route('http://127.0.0.1:8785/runtime/health', async route => {
    healthRequests += 1;
    if (healthRequests === 1) return route.fulfill({ status: 503, contentType: 'application/json', body: JSON.stringify({ error: 'synthetic runtime outage' }) });
    return route.fulfill({ json: {
      service: 'quantstudio-market', status: 'healthy', center: 'online',
      version: 'runtime-fixture-v1', data_mode: 'synthetic',
      local_tdx: 'unavailable', local_worker: 'unknown',
    } });
  });
  await page.route('http://127.0.0.1:8785/session', async route => {
    sessionPayload = route.request().postDataJSON();
    await route.fulfill({ json: { authenticated: true } });
  });
  await page.goto('/');
  await page.getByRole('button', { name: '运行状态' }).click();
  const panel = page.getByTestId('runtime-status-panel');
  await expect(panel).toContainText('运行状态连接失败');
  await panel.getByRole('button', { name: '重试连接' }).click();
  await expect(panel).toContainText('runtime-fixture-v1');
  await panel.getByLabel('浏览器一次性配对码').fill('SYNTHETIC-SESSION-CODE');
  await panel.getByRole('button', { name: '建立会话' }).click();
  await expect(panel).toContainText('已建立浏览器会话');
  expect(sessionPayload).toEqual({ enrollment_code: 'SYNTHETIC-SESSION-CODE' });
});

test('DataFreshness and Timestamp show explicit freshness and timezone behavior', async ({ page }) => {
  await expect(page.locator('[data-freshness="stale"]')).toContainText('数据过期');
  await expect(page.locator('[data-freshness="stale"] time')).toHaveAttribute('dateTime', '2026-12-30T08:00:00.000Z');
  await expect(page.locator('time[dateTime="2026-12-30T09:30:00.000Z"]')).toBeVisible();
  await expect(page.getByText('SYNTHETIC_FIXTURE').last()).toBeVisible();
});

test('gallery supports desktop and narrow viewports with theme screenshots', async ({ page }, testInfo) => {
  for (const viewport of [{ width: 1920, height: 1080 }, { width: 1440, height: 900 }, { width: 1024, height: 768 }, { width: 760, height: 900 }]) {
    await page.setViewportSize(viewport);
    await expect(page.getByRole('heading', { name: '数据与反馈组件' })).toBeVisible();
    const dimensions = await page.evaluate(() => ({ width: document.documentElement.clientWidth, scroll: document.documentElement.scrollWidth }));
    expect(dimensions.scroll, JSON.stringify(dimensions)).toBeLessThanOrEqual(dimensions.width + 1);
    await testInfo.attach(`ds03-gallery-${viewport.width}x${viewport.height}`, { body: await page.screenshot({ fullPage: true }), contentType: 'image/png' });
  }
  await page.setViewportSize({ width: 1440, height: 900 });
  await testInfo.attach('ds03-gallery-dark-1440x900', { body: await page.screenshot({ fullPage: true }), contentType: 'image/png' });
  await page.getByTestId('feedback-toggle-theme').click();
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'light');
  await testInfo.attach('ds03-gallery-light-1440x900', { body: await page.screenshot({ fullPage: true }), contentType: 'image/png' });
});

test('DataFeedback components do not emit uncaught browser errors', async ({ page, diagnostics }) => {
  await page.getByRole('button', { name: 'error', exact: true }).click();
  await page.getByRole('button', { name: '切换空数据示例' }).click();
  await page.getByTestId('feedback-toggle-theme').click();
  expect(diagnostics.pageErrors, diagnostics.pageErrors.join('\n')).toEqual([]);
  expect(diagnostics.consoleErrors, diagnostics.consoleErrors.join('\n')).toEqual([]);
});
