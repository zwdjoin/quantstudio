import { test, expect, installApiFixture, expectNoHorizontalOverflow } from './fixtures';

test.beforeEach(async ({ page }) => {
  await installApiFixture(page);
  await page.goto('/');
  await expect(page.getByTestId('quantstudio-app')).toBeVisible();
  await expect(page.getByTestId('primary-navigation')).toBeVisible();
  await expect(page.getByTestId('secondary-navigation')).toBeVisible();
});

test('primary navigation stays vertical and secondary navigation is confined to the right content column', async ({ page }) => {
  const primary = page.getByTestId('primary-navigation');
  const secondary = page.getByTestId('secondary-navigation');
  await expect(primary.getByRole('button')).toHaveCount(10);
  await expect(primary).toHaveCSS('flex-direction', 'column');
  const primaryBox = await primary.boundingBox();
  const secondaryBox = await secondary.boundingBox();
  expect(primaryBox).not.toBeNull();
  expect(secondaryBox).not.toBeNull();
  expect(Math.abs(secondaryBox!.x - (primaryBox!.x + primaryBox!.width))).toBeLessThanOrEqual(1);
  expect(secondaryBox!.y).toBeGreaterThanOrEqual(primaryBox!.y);
  await expectNoHorizontalOverflow(page);
});

test('secondary pages follow the active module and planned pages are not clickable', async ({ page }) => {
  await page.getByTestId('nav-research').click();
  const researchTabs = page.getByRole('tablist', { name: '研究中心页面' });
  await expect(researchTabs.getByRole('tab')).toHaveCount(4);
  await expect(page.getByTestId('subnav-security-screening')).toBeVisible();
  await expect(page.getByTestId('subnav-event-research')).toHaveCount(0);
  await page.getByTestId('nav-strategy').click();
  await expect(page.getByRole('tablist', { name: '策略实验室页面' }).getByRole('tab')).toHaveCount(2);
  await page.getByTestId('nav-data').click();
  await expect(page.getByRole('tablist', { name: '数据中心页面' }).getByRole('tab')).toHaveCount(1);
  await page.getByTestId('nav-other').filter({ hasText: '资产中心' }).click();
  await expect(page.getByTestId('secondary-navigation')).toContainText('此模块暂无已开放的二级页面');
  await expectNoHorizontalOverflow(page);
});

test('each module retains its own workspace tabs and active page across module switches', async ({ page }) => {
  await page.getByTestId('nav-research').click();
  await page.getByTestId('subnav-security-screening').click();
  await expect(page.getByTestId('subnav-security-screening')).toHaveAttribute('aria-selected', 'true');
  await expect(page.getByRole('tablist', { name: '工作区标签' }).getByRole('tab', { name: '筛选工作台' })).toBeVisible();

  await page.getByTestId('nav-strategy').click();
  await expect(page.getByRole('tablist', { name: '工作区标签' }).getByRole('tab', { name: '策略实验室' })).toBeVisible();
  await page.getByTestId('subnav-backtest-workbench').click();
  await expect(page.getByTestId('subnav-backtest-workbench')).toHaveAttribute('aria-selected', 'true');

  await page.getByTestId('nav-research').click();
  await expect(page.getByTestId('subnav-security-screening')).toHaveAttribute('aria-selected', 'true');
  await expect(page.getByRole('tablist', { name: '工作区标签' }).getByRole('tab', { name: '筛选工作台' })).toBeVisible();
  await expect(page.getByTestId('workspace-shell')).toHaveAttribute('data-layout-template', 'research');

  await page.reload();
  await expect(page.getByTestId('nav-research')).toHaveAttribute('aria-current', 'page');
  await expect(page.getByTestId('subnav-security-screening')).toHaveAttribute('aria-selected', 'true');
  await expect(page.getByRole('tablist', { name: '工作区标签' }).getByRole('tab', { name: '筛选工作台' })).toBeVisible();
});

test('navigation collapse is persisted and preserves accessible module names', async ({ page }) => {
  const app = page.getByTestId('quantstudio-app');
  const toggle = page.getByTestId('primary-nav-toggle');
  await expect(toggle).toHaveAttribute('aria-expanded', 'true');
  await toggle.click();
  await expect(app).toHaveAttribute('data-nav-collapsed', 'true');
  await expect(page.getByTestId('nav-research')).toHaveAttribute('aria-label', '研究中心');
  const nav = page.getByTestId('primary-navigation');
  const box = await nav.boundingBox();
  expect(box).not.toBeNull();
  expect(box!.width).toBeGreaterThanOrEqual(56);
  expect(box!.width).toBeLessThanOrEqual(64);
  await page.reload();
  await expect(app).toHaveAttribute('data-nav-collapsed', 'true');
  await expect(page.getByTestId('primary-nav-toggle')).toHaveAttribute('aria-expanded', 'false');
});

test('secondary navigation scrolls internally and supports arrow-key activation', async ({ page }) => {
  await page.getByTestId('nav-research').click();
  const viewport = page.locator('.secondary-navigation-viewport');
  await viewport.evaluate(element => {
    const node = element as HTMLElement;
    node.style.flex = '0 0 190px';
    node.style.width = '190px';
  });
  await expect(page.getByRole('button', { name: '向右滚动二级导航' })).toBeVisible();
  const scrollBefore = await viewport.evaluate(element => element.scrollLeft);
  await page.getByRole('button', { name: '向右滚动二级导航' }).click();
  await expect.poll(() => viewport.evaluate(element => element.scrollLeft)).toBeGreaterThan(scrollBefore);

  const screening = page.getByTestId('subnav-security-screening');
  await screening.focus();
  await page.keyboard.press('ArrowRight');
  await expect(page.getByTestId('subnav-indicator-research')).toHaveAttribute('aria-selected', 'true');
  await expect(page.getByTestId('subnav-indicator-research')).toBeFocused();
  await expectNoHorizontalOverflow(page);
});

test('overview, data, research and strategy use their shared page templates', async ({ page }) => {
  await expect(page.getByTestId('workspace-shell')).toHaveAttribute('data-layout-template', 'overview');
  await page.getByTestId('nav-market').click();
  await expect(page.getByTestId('workspace-shell')).toHaveAttribute('data-layout-template', 'data');
  await page.getByTestId('nav-research').click();
  await expect(page.getByTestId('workspace-shell')).toHaveAttribute('data-layout-template', 'research');
  await page.getByTestId('nav-strategy').click();
  await expect(page.getByTestId('workspace-shell')).toHaveAttribute('data-layout-template', 'strategy');
});

test('all navigation layers remain usable without document overflow at supported viewports', async ({ page }) => {
  for (const width of [1920, 1672, 1440, 1280, 1024, 760]) {
    await page.setViewportSize({ width, height: width === 1024 ? 768 : 900 });
    for (const moduleId of ['dashboard', 'market', 'research', 'strategy', 'qc', 'data']) {
      await page.getByTestId('nav-' + moduleId).click();
      await expect(page.getByTestId('secondary-navigation')).toBeVisible();
      await expect(page.getByTestId('workspace-shell')).toBeVisible();
      await expectNoHorizontalOverflow(page);
    }
  }
});


test('legacy flat workspace tabs migrate into module-specific stores', async ({ page }) => {
  await page.evaluate(() => {
    localStorage.removeItem('qs.workspace.tabsByModule');
    localStorage.removeItem('qs.workspace.activeTabsByModule');
    localStorage.removeItem('qs.workspace.closedTabsByModule');
    localStorage.setItem('qs.workspace.tabs', JSON.stringify([
      { id: '工作台', section: '工作台', title: '工作台', fixed: true },
      { id: '研究中心', section: '研究中心', title: '研究中心', fixed: false },
      { id: '策略实验室', section: '策略实验室', title: '策略实验室', fixed: false },
    ]));
    localStorage.setItem('qs.workspace.activeTab', JSON.stringify('研究中心'));
    localStorage.setItem('qs.workspace.active', JSON.stringify('研究中心'));
    localStorage.setItem('qs.workspace.closed', JSON.stringify([
      { id: '指标', section: '指标', title: '指标管理', fixed: false },
    ]));
  });
  await page.reload();
  await expect(page.getByTestId('nav-research')).toHaveAttribute('aria-current', 'page');
  await expect(page.getByRole('tablist', { name: '工作区标签' }).getByRole('tab', { name: '研究中心' })).toBeVisible();
  await page.getByTestId('nav-strategy').click();
  await expect(page.getByRole('tablist', { name: '工作区标签' }).getByRole('tab', { name: '策略实验室' })).toBeVisible();
  const migrated = await page.evaluate(() => JSON.parse(localStorage.getItem('qs.workspace.tabsByModule') || '{}'));
  expect(migrated.research.map((tab: { section: string }) => tab.section)).toContain('研究中心');
  expect(migrated.strategy.map((tab: { section: string }) => tab.section)).toContain('策略实验室');
});

test('market tabs restore their own security and workspace context', async ({ page }) => {
  const securityA = { id: 'DEMO_A', code: 'AAA', name: 'Alpha Security', market: 'SSE', price: '10.00', change: '0.10', percent: '1.00%', sector: 'Synthetic' };
  const securityB = { id: 'DEMO_B', code: 'BBB', name: 'Beta Security', market: 'SZSE', price: '20.00', change: '-0.20', percent: '-1.00%', sector: 'Synthetic' };
  await page.evaluate(({ securityA, securityB }) => {
    const snapshot = (security: typeof securityA) => ({
      securityMode: 'demo',
      demoSecurity: security,
      apiSecurity: null,
      workspaceOverrides: { instrument_id: security.id, market: security.market, data_version: null },
      instrumentId: security.id,
      asOf: '2025-01-01T00:00:00Z',
    });
    const tabs = [
      { id: '行情::DEMO_A', section: '行情', title: 'Alpha', fixed: false, contextKey: 'DEMO_A', pageId: 'market-analysis', contextSnapshot: snapshot(securityA) },
      { id: '行情::DEMO_B', section: '行情', title: 'Beta', fixed: false, contextKey: 'DEMO_B', pageId: 'market-analysis', contextSnapshot: snapshot(securityB) },
    ];
    localStorage.setItem('qs.workspace.tabsByModule', JSON.stringify({ market: tabs }));
    localStorage.setItem('qs.workspace.activeTabsByModule', JSON.stringify({ market: '行情::DEMO_A' }));
    localStorage.setItem('qs.workspace.active', JSON.stringify('行情'));
    localStorage.setItem('qs.workspace.activeTab', JSON.stringify('行情::DEMO_A'));
    localStorage.setItem('qs.workspace.context', JSON.stringify({ instrument_id: securityA.id, market: securityA.market, data_version: null }));
    localStorage.setItem('qs.workspace.security', JSON.stringify(securityA));
    localStorage.setItem('qs.integration.security-mode', 'demo');
  }, { securityA, securityB });
  await page.reload();
  const shell = page.getByTestId('workspace-shell');
  await expect(shell).toHaveAttribute('data-instrument-id', 'DEMO_A');
  await page.getByRole('tab', { name: 'Beta' }).click();
  await expect(shell).toHaveAttribute('data-instrument-id', 'DEMO_B');
  await expect(page.getByRole('heading', { name: /Beta Security/, level: 2 })).toBeVisible();
  await page.getByRole('tab', { name: 'Alpha' }).click();
  await expect(shell).toHaveAttribute('data-instrument-id', 'DEMO_A');
  await expect(page.getByRole('heading', { name: /Alpha Security/, level: 2 })).toBeVisible();
});

test('closing the last module tab recreates its default page and restore does not duplicate it', async ({ page }) => {
  await page.getByTestId('nav-research').click();
  const workTabs = page.getByRole('tablist', { name: '工作区标签' });
  await expect(workTabs.getByRole('tab', { name: '研究中心' })).toBeVisible();
  await page.getByRole('button', { name: '关闭研究中心' }).click();
  await expect(workTabs.getByRole('tab', { name: '研究中心' })).toBeVisible();
  await expect(page.getByTestId('subnav-research-home')).toHaveAttribute('aria-selected', 'true');
  await page.getByRole('button', { name: /恢复关闭标签/ }).click();
  await expect(workTabs.getByRole('tab', { name: '研究中心' })).toHaveCount(1);
});
