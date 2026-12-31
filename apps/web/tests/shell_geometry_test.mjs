import { browserExecutable } from './browser_executable.mjs';
import assert from 'node:assert/strict';
import { chromium } from 'playwright-core';

const browser = await chromium.launch({ headless: true, executablePath: browserExecutable() });
try {
  for (const width of [1440, 1672, 1920]) {
    const height = width === 1672 ? 941 : width === 1440 ? 900 : 1080;
    const page = await browser.newPage({ viewport: { width, height } });
    await page.goto('http://127.0.0.1:5173', { waitUntil: 'domcontentloaded' });
    const geometry = await page.evaluate(() => {
      const rect = selector => {
        const element = document.querySelector(selector);
        const bounds = element.getBoundingClientRect();
        return { x: bounds.x, y: bounds.y, width: bounds.width, height: bounds.height, right: bounds.right, bottom: bounds.bottom };
      };
      const root = getComputedStyle(document.documentElement);
      return {
        toolbar: rect('.app>header'),
        primary: rect('.primary-nav'),
        secondary: rect('.secondary-navigation'),
        tabs: rect('.workspace-tabbar'),
        view: rect('.workspace-view'),
        status: rect('.app-main>footer'),
        tokens: {
          toolbar: root.getPropertyValue('--qs-size-toolbar-height').trim(),
          primary: root.getPropertyValue('--qs-size-primary-nav-expanded').trim(),
          secondary: root.getPropertyValue('--qs-size-secondary-nav-height').trim(),
          tabs: root.getPropertyValue('--qs-size-workspace-tabs-height').trim(),
          status: root.getPropertyValue('--qs-size-statusbar-height').trim(),
        },
        primaryButtons: [...document.querySelectorAll('.primary-nav button')].map(element => element.getBoundingClientRect().height),
      };
    });
    assert.deepEqual(geometry.tokens, { toolbar: '50px', primary: '184px', secondary: '40px', tabs: '36px', status: '38px' });
    assert.equal(geometry.toolbar.height, 50, `global toolbar must use the compact DS-05 height: ${JSON.stringify(geometry)}`);
    assert.equal(geometry.primary.x, 0);
    assert.equal(geometry.primary.y, 50);
    assert.equal(geometry.primary.width, 184);
    assert.equal(geometry.primary.height, height - 50);
    assert.equal(geometry.secondary.x, 184);
    assert.equal(geometry.secondary.y, 50);
    assert.equal(geometry.secondary.height, 40);
    assert.equal(geometry.tabs.x, 184);
    assert.equal(geometry.tabs.y, 90);
    assert.equal(geometry.tabs.height, 36);
    assert.equal(geometry.view.x, 184);
    assert.equal(geometry.view.y, 126);
    assert.equal(geometry.status.x, 0);
    assert.equal(geometry.status.width, width);
    assert.equal(geometry.status.y, height - 38);
    assert.equal(geometry.status.height, 38);
    assert.ok(geometry.primaryButtons.length >= 6);
    assert.ok(geometry.primaryButtons.every(value => value === 38), `primary navigation remains a compact vertical rail: ${JSON.stringify(geometry.primaryButtons)}`);

    await page.getByRole('button', { name: '切换属性栏' }).click();
    await page.getByRole('button', { name: '切换底部面板' }).click();
    const panels = await page.evaluate(() => {
      const property = document.querySelector('.workspace-properties').getBoundingClientRect();
      const dock = document.querySelector('.workspace-dock').getBoundingClientRect();
      return { propertyWidth: property.width, propertyRight: property.right, dockHeight: dock.height, dockBottom: dock.bottom };
    });
    assert.equal(panels.propertyWidth, 210);
    assert.equal(panels.propertyRight, width);
    assert.equal(panels.dockBottom, height - 38);
    assert.ok(panels.dockHeight >= 100);
    await page.close();
  }

  for (const width of [1440, 1920]) {
    const height = width === 1440 ? 900 : 1080;
    const page = await browser.newPage({ viewport: { width, height } });
    await page.goto('http://127.0.0.1:5173', { waitUntil: 'domcontentloaded' });
    await page.getByTestId('nav-market').click();
    await page.locator('.prototype-market').waitFor();
    let layout = await page.evaluate(() => ({
      id: document.querySelector('.app').dataset.layout,
      grid: document.querySelector('.workspace-shell').getAttribute('data-content-grid'),
      primary: document.querySelector('.primary-nav').getBoundingClientRect().toJSON(),
      secondary: document.querySelector('.secondary-navigation').getBoundingClientRect().toJSON(),
    }));
    assert.equal(layout.id, 'market');
    assert.equal(layout.grid, 'market-three-column');
    assert.equal(layout.primary.width, 184);
    assert.equal(layout.primary.height, height - 50);
    assert.equal(layout.secondary.y, 50);
    assert.equal(layout.secondary.height, 40);

    await page.getByTestId('nav-strategy').click();
    await page.locator('.prototype-strategy').waitFor();
    layout = await page.evaluate(() => ({
      id: document.querySelector('.app').dataset.layout,
      grid: document.querySelector('.workspace-shell').getAttribute('data-content-grid'),
      primary: document.querySelector('.primary-nav').getBoundingClientRect().toJSON(),
      secondary: document.querySelector('.secondary-navigation').getBoundingClientRect().toJSON(),
      directory: document.querySelector('.strategy-directory').getBoundingClientRect().width,
    }));
    assert.equal(layout.id, 'strategy');
    assert.equal(layout.grid, 'strategy-ide-grid');
    assert.equal(layout.primary.width, 184);
    assert.equal(layout.primary.height, height - 50);
    assert.equal(layout.secondary.y, 50);
    assert.equal(layout.secondary.height, 40);
    assert.ok(layout.directory >= 200 && layout.directory <= 260, JSON.stringify(layout));
    await page.close();
  }
  console.log('compact toolbar, persistent left primary navigation, horizontal secondary navigation, workspace tabs, status bar and page-specific content grids: PASS');
} finally {
  await browser.close();
}
