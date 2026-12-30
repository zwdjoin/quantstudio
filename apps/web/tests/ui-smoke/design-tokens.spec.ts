import { test, expect, installApiFixture } from './fixtures';

function contrastRatio(foreground: string, background: string) {
  const luminance = (hex: string) => {
    const rgb = [0, 2, 4].map(index => parseInt(hex.replace('#', '').slice(index, index + 2), 16) / 255);
    const linear = rgb.map(value => value <= 0.04045 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4);
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2];
  };
  const a = luminance(foreground);
  const b = luminance(background);
  return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
}

test.beforeEach(async ({ page }) => {
  await installApiFixture(page);
  await page.goto('/');
  await expect(page.getByTestId('quantstudio-app')).toBeVisible();
});

test('semantic design tokens expose a stable dark-theme contract', async ({ page }, testInfo) => {
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark');

  for (const viewport of [{ width: 1920, height: 1080 }, { width: 1440, height: 900 }, { width: 1024, height: 768 }]) {
    await page.setViewportSize(viewport);
    await testInfo.attach(`tokens-dark-${viewport.width}x${viewport.height}`, { body: await page.screenshot(), contentType: 'image/png' });
  }

  const tokens = await page.evaluate(() => {
    const root = getComputedStyle(document.documentElement);
    const read = (name: string) => root.getPropertyValue(name).trim();
    return {
      colorScheme: root.colorScheme,
      app: read('--qs-bg-app'),
      panel: read('--qs-bg-panel'),
      primaryText: read('--qs-text-primary'),
      secondaryText: read('--qs-text-secondary'),
      mutedText: read('--qs-text-muted'),
      panelBackground: read('--qs-bg-panel'),
      accent: read('--qs-accent-primary'),
      marketUp: read('--qs-market-up'),
      marketDown: read('--qs-market-down'),
      statusSuccess: read('--qs-status-success'),
      statusDanger: read('--qs-status-danger'),
      chartGrid: read('--qs-chart-grid'),
      fontUi: read('--qs-font-ui'),
      fontMono: read('--qs-font-mono'),
      space1: read('--qs-space-1'),
      space12: read('--qs-space-12'),
      secondaryNavHeight: read('--qs-size-secondary-nav-height'),
      legacyBg: read('--qs-bg'),
      legacyUp: read('--qs-up'),
      legacyRadius: read('--qs-radius'),
    };
  });

  expect(tokens.colorScheme).toBe('dark');
  expect(tokens.app).toBe('#080f19');
  expect(tokens.panel).toBe('#0c1420');
  expect(tokens.primaryText).toBe('#c4d0dd');
  expect(contrastRatio(tokens.primaryText, tokens.panelBackground)).toBeGreaterThanOrEqual(4.5);
  expect(contrastRatio(tokens.secondaryText, tokens.panelBackground)).toBeGreaterThanOrEqual(4.5);
  expect(contrastRatio(tokens.mutedText, tokens.panelBackground)).toBeGreaterThanOrEqual(4.5);
  expect(tokens.accent).toBe('#6ea8ef');
  expect(tokens.marketUp).toBe('#ed626b');
  expect(tokens.marketDown).toBe('#32b992');
  expect(tokens.statusSuccess).not.toBe(tokens.marketDown);
  expect(tokens.statusDanger).not.toBe(tokens.marketUp);
  expect(tokens.chartGrid).not.toBe('');
  expect(tokens.fontUi).toContain('Inter');
  expect(tokens.fontMono).toContain('Consolas');
  expect(tokens.space1).toBe('4px');
  expect(tokens.space12).toBe('48px');
  expect(tokens.secondaryNavHeight).toBe('40px');
  expect(tokens.legacyBg).toBe(tokens.app);
  expect(tokens.legacyUp).toBe(tokens.marketUp);
  expect(tokens.legacyRadius).toBe('3px');
});

test('semantic tokens switch to light theme and persist without changing market semantics', async ({ page }, testInfo) => {
  await page.getByRole('button', { name: '切换主题' }).click();
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'light');

  for (const viewport of [{ width: 1920, height: 1080 }, { width: 1440, height: 900 }, { width: 1024, height: 768 }]) {
    await page.setViewportSize(viewport);
    await testInfo.attach(`tokens-light-${viewport.width}x${viewport.height}`, { body: await page.screenshot(), contentType: 'image/png' });
  }

  const light = await page.evaluate(() => {
    const root = getComputedStyle(document.documentElement);
    const read = (name: string) => root.getPropertyValue(name).trim();
    return {
      colorScheme: root.colorScheme,
      app: read('--qs-bg-app'),
      primaryText: read('--qs-text-primary'),
      secondaryText: read('--qs-text-secondary'),
      mutedText: read('--qs-text-muted'),
      panelBackground: read('--qs-bg-panel'),
      marketUp: read('--qs-market-up'),
      marketDown: read('--qs-market-down'),
      statusSuccess: read('--qs-status-success'),
      statusDanger: read('--qs-status-danger'),
      legacyBg: read('--qs-bg'),
      legacyDown: read('--qs-down'),
      legacyRadius: read('--qs-radius'),
    };
  });

  expect(light.colorScheme).toBe('light');
  expect(light.app).toBe('#e8eef4');
  expect(light.primaryText).toBe('#263a4d');
  expect(light.marketDown).toBe('#14785d');
  expect(contrastRatio(light.primaryText, light.panelBackground)).toBeGreaterThanOrEqual(4.5);
  expect(contrastRatio(light.secondaryText, light.panelBackground)).toBeGreaterThanOrEqual(4.5);
  expect(contrastRatio(light.mutedText, light.panelBackground)).toBeGreaterThanOrEqual(4.5);
  expect(contrastRatio(light.marketUp, light.panelBackground)).toBeGreaterThanOrEqual(4.5);
  expect(contrastRatio(light.marketDown, light.panelBackground)).toBeGreaterThanOrEqual(4.5);
  expect(light.marketUp).toBe('#c43c48');
  expect(light.marketDown).toBe('#168363');
  expect(light.statusSuccess).not.toBe(light.marketDown);
  expect(light.statusDanger).not.toBe(light.marketUp);
  expect(light.legacyBg).toBe(light.app);
  expect(light.legacyDown).toBe(light.marketDown);
  expect(light.legacyRadius).toBe('3px');

  await page.reload();
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'light');
  await expect(page.getByTestId('quantstudio-app')).toBeVisible();
});
