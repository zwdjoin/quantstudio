import { test, expect, installApiFixture, expectNoHorizontalOverflow } from './fixtures';

const areas = [
  ['dashboard', '工作台'], ['market', '行情'], ['research', '研究中心'],
  ['strategy', '策略实验室'], ['qc', '验证中心'], ['data', '数据中心'],
] as const;

test.beforeEach(async ({ page }) => {
  await installApiFixture(page);
  await page.goto('/');
  await expect(page.getByTestId('quantstudio-app')).toBeVisible();
});

for (const [id, title] of areas) {
  test(`${title} workspace has a stable primary entry and renders`, async ({ page }) => {
    await page.getByTestId(`nav-${id}`).click();
    await expect(page.getByTestId('workspace-shell')).toBeVisible();
    await expect(page.getByTestId(`nav-${id}`)).toHaveClass(/active/);
    await expect(page.getByRole('tablist', { name: '工作区标签' })).toBeVisible();
    await expect(page.getByTestId('workspace-shell')).toHaveAttribute('data-data-mode', 'demo');
    if (id === 'qc' || id === 'data') await expect(page.getByRole('heading', { name: title, exact: false }).first()).toBeVisible();
    if (id === 'dashboard') await expect(page.getByTestId('dashboard-view')).toBeVisible();
  });
}

test('API mode reports unavailable API and does not fall back to demo', async ({ page, diagnostics }) => {
  await installApiFixture(page, { unavailable: true });
  await page.getByTestId('data-mode-select').selectOption('api');
  await expect(page.getByTestId('workspace-shell')).toHaveAttribute('data-data-mode', 'api');
  await expect(page.getByTestId('data-mode-select')).toHaveValue('api');
  await expect.poll(() => diagnostics.badResponses.some(line => line.includes('503'))).toBeTruthy();
  await expect(page.getByText(/HTTP 503/).first()).toBeVisible();
});

test('Local mode clearly identifies unsupported workspaces', async ({ page }) => {
  await page.getByTestId('data-mode-select').selectOption('local');
  await page.getByTestId('nav-research').click();
  await expect(page.getByTestId('unsupported-mode')).toContainText('暂不支持此模式');
  await expect(page.getByTestId('workspace-shell')).toHaveAttribute('data-data-mode', 'local');
});

test('narrow viewport has no document-wide horizontal overflow and navigation remains usable', async ({ page }) => {
  await page.setViewportSize({ width: 760, height: 900 });
  for (const [id] of areas) {
    await page.getByTestId(`nav-${id}`).click();
    await expect(page.getByTestId('workspace-shell')).toBeVisible();
    const box = await page.getByTestId(`nav-${id}`).boundingBox();
    expect(box, `${id} navigation geometry`).not.toBeNull();
    expect(box!.x).toBeGreaterThanOrEqual(0);
    expect(box!.x + box!.width).toBeLessThanOrEqual(760);
    await expectNoHorizontalOverflow(page);
  }
});

test('Data Operations API error clears and recovers on retry', async ({ page }) => {
  let fail = true;
  await page.route('http://127.0.0.1:8785/api/v1/data-operations', async route => {
    if (fail) return route.fulfill({ status: 503, contentType: 'application/json', body: JSON.stringify({ error: 'temporary fixture outage' }) });
    return route.fulfill({ json: { enabled: false } });
  });
  await page.getByTestId('data-mode-select').selectOption('api');
  await page.getByTestId('nav-data').click();
  await expect(page.getByRole('alert').filter({ hasText: 'temporary fixture outage' })).toBeVisible();
  fail = false;
  await page.getByRole('button', { name: '重试数据运营状态' }).click();
  await expect(page.getByRole('alert').filter({ hasText: 'temporary fixture outage' })).toHaveCount(0);
  await expect(page.getByTestId('data-operations')).toContainText('运营服务未配置');
});

test('browser pages produce no uncaught errors during workspace navigation', async ({ page, diagnostics }) => {
  for (const [id] of areas) await page.getByTestId(`nav-${id}`).click();
  expect(diagnostics.pageErrors, diagnostics.pageErrors.join('\n')).toEqual([]);
  expect(diagnostics.consoleErrors, diagnostics.consoleErrors.join('\n')).toEqual([]);
});

test('active workspace and mode restore after browser reload', async ({ page }) => {
  await page.getByTestId('data-mode-select').selectOption('local');
  await page.getByTestId('nav-research').click();
  await expect(page.getByTestId('unsupported-mode')).toBeVisible();
  await page.reload();
  await expect(page.getByTestId('workspace-shell')).toHaveAttribute('data-data-mode', 'local');
  await expect(page.getByTestId('unsupported-mode')).toBeVisible();
  await expect(page.getByTestId('nav-research')).toHaveClass(/active/);
});
