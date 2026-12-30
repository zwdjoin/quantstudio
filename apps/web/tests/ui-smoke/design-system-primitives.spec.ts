import { test, expect } from './fixtures';

test.beforeEach(async ({ page }) => {
  await page.goto('/?design-system-gallery=1');
  await expect(page.getByTestId('design-system-gallery')).toBeVisible();
});

test('button variants, loading, disabled and activation states are accessible', async ({ page }) => {
  const primary = page.getByTestId('button-primary');
  await primary.click();
  await expect(page.getByTestId('button-count')).toContainText('已触发 1 次');

  const loading = page.getByTestId('button-loading');
  await expect(loading).toBeDisabled();
  await expect(loading).toHaveAttribute('aria-busy', 'true');
  await expect(page.getByTestId('button-disabled')).toBeDisabled();

  await expect(page.getByRole('button', { name: '运行回测' })).toBeVisible();
  await expect(page.getByRole('button', { name: '更多操作' })).toHaveAttribute('title', '更多操作');
});

test('form controls expose labels, validation and controlled values', async ({ page }) => {
  await page.getByLabel('委托数量').fill('300');
  await page.getByLabel('快速搜索').fill('平安银行');
  await page.getByLabel('交易市场').selectOption('HK');
  await expect(page.getByTestId('form-values')).toContainText('平安银行');
  await expect(page.getByTestId('form-values')).toContainText('300');
  await expect(page.getByTestId('form-values')).toContainText('HK');

  await expect(page.getByRole('alert').filter({ hasText: '证券代码校验失败' })).toBeVisible();
  await expect(page.getByRole('alert').filter({ hasText: '必须选择一个数据源' })).toBeVisible();

  await page.getByLabel('快速搜索').fill('600000');
  await page.getByRole('button', { name: '清空搜索' }).click();
  await expect(page.getByLabel('快速搜索')).toHaveValue('');
});

test('checkbox, radio and switch update their accessible state', async ({ page }) => {
  const checkbox = page.getByLabel('启用复权');
  await expect(checkbox).toBeChecked();
  await checkbox.uncheck();
  await expect(checkbox).not.toBeChecked();

  const radio = page.getByRole('radio', { name: '分钟' });
  await radio.check();
  await expect(radio).toBeChecked();
  await expect(page.getByTestId('choice-values')).toContainText('周期：minute');

  const toggle = page.getByRole('switch', { name: /自动刷新/ });
  await expect(toggle).toHaveAttribute('aria-checked', 'true');
  await toggle.click();
  await expect(toggle).toHaveAttribute('aria-checked', 'false');
  await expect(page.getByTestId('choice-values')).toContainText('自动刷新：关闭');
});

test('tabs support activation, arrow navigation and disabled items', async ({ page }) => {
  const tablist = page.getByRole('tablist', { name: '组件示例标签' });
  const overview = tablist.getByRole('tab', { name: '概览' });
  const indicators = tablist.getByRole('tab', { name: '技术指标' });
  await expect(overview).toHaveAttribute('aria-selected', 'true');
  await overview.focus();
  await page.keyboard.press('ArrowRight');
  await expect(indicators).toBeFocused();
  await expect(indicators).toHaveAttribute('aria-selected', 'true');
  await expect(page.getByRole('tabpanel')).toContainText('技术指标配置');
  await expect(indicators).toHaveAttribute('aria-controls', 'component-tabs-panel-1');
  await expect(page.getByRole('tabpanel')).toHaveAttribute('aria-labelledby', 'component-tabs-tab-1');
  await page.keyboard.press('End');
  await expect(tablist.getByRole('tab', { name: '成交记录' })).toHaveAttribute('aria-selected', 'true');
  await expect(tablist.getByRole('tab', { name: '暂不可用' })).toBeDisabled();
});

test('tooltip and popover work with pointer and keyboard dismissal', async ({ page }) => {
  const tooltipTrigger = page.getByTestId('tooltip-trigger');
  await tooltipTrigger.hover();
  await expect(page.getByRole('tooltip')).toBeVisible();
  await tooltipTrigger.focus();
  const describedBy = (await tooltipTrigger.getAttribute('aria-describedby'))?.split(' ') || [];
  expect(describedBy).toContain('existing-tooltip-description');
  expect(describedBy.length).toBe(2);

  await page.getByRole('button', { name: '快速筛选' }).click();
  const popover = page.getByRole('dialog', { name: '快速筛选' });
  await expect(popover).toBeVisible();
  await expect(popover.getByText('筛选条件')).toBeVisible();
  await expect(popover.getByLabel('仅显示有效证券')).toBeFocused();
  await page.keyboard.press('Escape');
  await expect(popover).toHaveCount(0);
  await expect(page.getByRole('button', { name: '快速筛选' })).toBeFocused();
});

test('popover closes on outside pointer interaction without stealing focus', async ({ page }) => {
  await page.getByRole('button', { name: '快速筛选' }).click();
  await expect(page.getByRole('dialog', { name: '快速筛选' })).toBeVisible();
  await page.getByTestId('toggle-theme').click();
  await expect(page.getByRole('dialog', { name: '快速筛选' })).toHaveCount(0);
  await expect(page.getByTestId('toggle-theme')).toBeFocused();
});

test('dialog and drawer manage focus, Escape and close actions', async ({ page }) => {
  await page.getByTestId('open-dialog').click();
  const dialog = page.getByRole('dialog', { name: '确认操作' });
  await expect(dialog).toBeVisible();
  const focusInsideDialog = await dialog.evaluate(node => node.contains(document.activeElement));
  expect(focusInsideDialog).toBe(true);
  await page.keyboard.press('Escape');
  await expect(dialog).toBeHidden();
  await expect(page.getByTestId('open-dialog')).toBeFocused();

  await page.getByTestId('open-dialog').click();
  await page.getByRole('button', { name: '关闭弹窗' }).click();
  await expect(dialog).toBeHidden();

  await page.getByTestId('open-drawer').click();
  const drawer = page.getByRole('dialog', { name: '运行参数' });
  await expect(drawer).toBeVisible();
  await expect(drawer.getByLabel('初始资金')).toHaveValue('1000000');
  await page.keyboard.press('Escape');
  await expect(drawer).toBeHidden();
});

test('badges, removable tags and theme tokens render consistently', async ({ page }) => {
  await expect(page.getByText('已完成', { exact: true })).toBeVisible();
  await expect(page.getByTestId('tag-count')).toContainText('2 个标签');
  await page.getByRole('button', { name: '移除沪深300' }).click();
  await expect(page.getByTestId('tag-count')).toContainText('1 个标签');

  const dark = await page.evaluate(() => getComputedStyle(document.documentElement).getPropertyValue('--qs-bg-panel').trim());
  expect(dark).toBe('#0c1420');
  await page.getByTestId('toggle-theme').click();
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'light');
  const light = await page.evaluate(() => getComputedStyle(document.documentElement).getPropertyValue('--qs-bg-panel').trim());
  expect(light).toBe('#f5f8fb');
});

test('component gallery remains usable without document-wide overflow at desktop and compact widths', async ({ page }, testInfo) => {
  for (const viewport of [{ width: 1920, height: 1080 }, { width: 1440, height: 900 }, { width: 1024, height: 768 }, { width: 760, height: 900 }]) {
    await page.setViewportSize(viewport);
    await expect(page.getByRole('tab', { name: '概览' })).toBeVisible();
    const dimensions = await page.evaluate(() => ({ width: document.documentElement.clientWidth, scroll: document.documentElement.scrollWidth }));
    expect(dimensions.scroll, JSON.stringify(dimensions)).toBeLessThanOrEqual(dimensions.width + 1);
    await testInfo.attach(`ds02-gallery-${viewport.width}x${viewport.height}`, { body: await page.screenshot({ fullPage: true }), contentType: 'image/png' });
  }
  await page.setViewportSize({ width: 1440, height: 900 });
  await testInfo.attach('ds02-gallery-dark-1440x900', { body: await page.screenshot({ fullPage: true }), contentType: 'image/png' });
  await page.getByTestId('toggle-theme').click();
  await testInfo.attach('ds02-gallery-light-1440x900', { body: await page.screenshot({ fullPage: true }), contentType: 'image/png' });
});

test('component interactions produce no uncaught browser errors', async ({ page, diagnostics }) => {
  await page.getByTestId('button-primary').click();
  await page.getByRole('button', { name: '快速筛选' }).click();
  await page.keyboard.press('Escape');
  await page.getByTestId('open-dialog').click();
  await page.keyboard.press('Escape');
  expect(diagnostics.pageErrors, diagnostics.pageErrors.join('\n')).toEqual([]);
  expect(diagnostics.consoleErrors, diagnostics.consoleErrors.join('\n')).toEqual([]);
});
