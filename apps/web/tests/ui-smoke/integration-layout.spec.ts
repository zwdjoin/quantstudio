import { test, expect, installApiFixture } from './fixtures';

for (const width of [1920, 1672, 1440, 1280, 1024]) {
  test(`toolbar controls remain reachable at ${width}`, async ({ page }) => {
    await page.setViewportSize({ width, height: width === 1024 ? 768 : 900 });
    await page.goto('/');
    for (const name of ['运行状态', '切换主题', '保存工作空间']) {
      const button = page.getByRole('button', { name, exact: true });
      await expect(button).toBeVisible();
      const box = await button.boundingBox();
      expect(box!.x).toBeGreaterThanOrEqual(0);
      expect(box!.x + box!.width).toBeLessThanOrEqual(width + 1);
    }
    const cards = page.locator('.index-card');
    await expect(cards.first()).toBeVisible();
    const clipped = await cards.evaluateAll(items => items.filter(item => item.scrollWidth > item.clientWidth + 2).length);
    expect(clipped).toBe(0);
    const overlap = await page.locator('.dashboard-reference-grid .dash-panel').evaluateAll(items => {
      const rects = items.map(item => item.getBoundingClientRect()).filter(r => r.width && r.height);
      return rects.some((a, i) => rects.slice(i + 1).some(b =>
        Math.min(a.right, b.right) - Math.max(a.left, b.left) > 2 &&
        Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 2));
    });
    expect(overlap).toBe(false);
  });
}

test('unavailable navigation retains each destination name', async ({ page }) => {
  await page.goto('/');
  for (const name of ['资产中心', '研究知识库', '系统管理']) {
    await page.getByTestId('nav-other').filter({ hasText: name }).click();
    await expect(page.getByRole('heading', { name, exact: true })).toBeVisible();
    await expect(page.getByText('此工作区尚未开放。', { exact: false })).toBeVisible();
  }
});

test('demo strategy does not call business APIs', async ({ page }) => {
  const requests: string[] = [];
  page.on('request', request => { if (request.url().includes('/api/v1/')) requests.push(request.url()); });
  await page.goto('/');
  await page.getByTestId('nav-strategy').click();
  await expect(page.getByRole('heading', { name: '策略实验室' })).toBeVisible();
  await page.waitForTimeout(500);
  expect(requests).toEqual([]);
});

test('local market reports disabled services without requesting them', async ({ page }) => {
  const requests: string[] = [];
  await page.route('**/runtime/health', route => route.fulfill({ json: {
    service: 'quantstudio-market', local_tdx: 'disabled', experimental_enabled: false,
  } }));
  page.on('request', request => { if (/\/api\/v1\/(local-tdx|experimental)/.test(request.url())) requests.push(request.url()); });
  await page.goto('/');
  await page.getByLabel('业务数据模式').selectOption('local');
  await page.getByTestId('nav-market').click();
  await expect(page.getByText('本地 TDX 源目录尚未配置')).toBeVisible();
  expect(requests).toEqual([]);
});

test('API authentication failure is visible without demo fallback', async ({ page }) => {
  await installApiFixture(page);
  await page.route('**/api/v1/preferences', route => route.fulfill({ status: 401, json: { code: 'AUTH_REQUIRED' } }));
  await page.route('**/api/v1/backtest-runs?*', route => route.fulfill({ status: 401, json: { code: 'AUTH_REQUIRED' } }));
  await page.goto('/');
  await page.getByLabel('业务数据模式').selectOption('api');
  await page.getByTestId('nav-strategy').click();
  await expect(page.getByTestId('data-mode-select')).toHaveValue('api');
  await expect(page.getByRole('alert').filter({ hasText: 'AUTH_REQUIRED' })).toBeVisible();
});
