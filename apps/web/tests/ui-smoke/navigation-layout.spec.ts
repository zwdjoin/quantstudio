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
