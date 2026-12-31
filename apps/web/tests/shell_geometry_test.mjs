import { browserExecutable } from './browser_executable.mjs';
import assert from 'node:assert/strict';
import { chromium } from 'playwright-core';

const browser = await chromium.launch({ headless: true, executablePath: browserExecutable() });
try {
  for (const width of [1440, 1672, 1920]) {
    const page = await browser.newPage();
    await page.setViewportSize({ width, height: width === 1672 ? 941 : width === 1440 ? 900 : 1080 });
    await page.goto('http://127.0.0.1:5173');
    const height = width === 1672 ? 941 : width === 1440 ? 900 : 1080;
    const geometry = await page.evaluate(() => {
      const rect = selector => { const el = document.querySelector(selector); const r = el.getBoundingClientRect(); return { x: r.x, y: r.y, width: r.width, height: r.height, right: r.right, bottom: r.bottom }; };
      const top = document.querySelector('.app>header');
      return { top: rect('.app>header'), topComputedHeight: getComputedStyle(top).height, shellHeaderToken: getComputedStyle(document.documentElement).getPropertyValue('--qs-shell-header').trim(), devicePixelRatio: window.devicePixelRatio, nav: rect('.primary-nav'), tabs: rect('.workspace-tabbar'), view: rect('.workspace-view'), status: rect('.app-main>footer') };
    });
    const expectedNav = Math.min(220, Math.max(166, width * 0.116));
    assert.equal(geometry.top.height, 60, `top bar geometry mismatch ${JSON.stringify(geometry)}`);
    assert.ok(Math.abs(geometry.nav.width - expectedNav) < 1.1, `nav width mismatch ${JSON.stringify(geometry)}`);
    assert.equal(geometry.tabs.height, 34);
    assert.equal(geometry.tabs.y, 60);
    assert.equal(geometry.status.x, 0);
    assert.equal(geometry.status.width, width);
    assert.equal(geometry.status.y, height - 38);
    assert.equal(geometry.status.height, 38);
    await page.getByRole('button', { name: '切换属性栏' }).click();
    await page.getByRole('button', { name: '切换底部面板' }).click();
    const panels = await page.evaluate(() => {
      const p = document.querySelector('.workspace-properties').getBoundingClientRect();
      const d = document.querySelector('.workspace-dock').getBoundingClientRect();
      return { propertyWidth: p.width, propertyRight: p.right, dockHeight: d.height, dockBottom: d.bottom };
    });
    assert.equal(panels.propertyWidth, 210);
    assert.equal(panels.propertyRight, width);
    assert.equal(panels.dockBottom, height - 38);
    assert.ok(panels.dockHeight >= 100);
    await page.close();
  }
  for (const width of [1440, 1920]) {
    const page = await browser.newPage({ viewport: { width, height: width === 1440 ? 900 : 1080 } });
    await page.goto('http://127.0.0.1:5173');
    await page.getByRole('navigation', { name: '业务导航' }).getByRole('button', { name: '▥ 行情' }).click();
    await page.locator('.prototype-market').waitFor();
    let layout = await page.evaluate(() => ({ id: document.querySelector('.app').dataset.layout, nav: document.querySelector('.primary-nav').getBoundingClientRect().width, columns: getComputedStyle(document.querySelector('.prototype-market-layout')).gridTemplateColumns, view: document.querySelector('.workspace-view').getBoundingClientRect().width }));
    assert.equal(layout.id, 'market');
    assert.equal(layout.nav, width);
    assert.equal(await page.locator('.primary-nav').evaluate(el => el.getBoundingClientRect().height), 34);
    assert.ok(await page.locator('.primary-nav button').evaluateAll(buttons => buttons.every(el => el.getBoundingClientRect().height === 34)));
    assert.equal(await page.locator('.workspace-shell').getAttribute('data-content-grid'), 'market-three-column');
    await page.getByRole('button', { name: '切换属性栏' }).click();
    const marketOverlay = await page.evaluate(() => ({ view: document.querySelector('.workspace-view').getBoundingClientRect().width, property: document.querySelector('.workspace-properties').getBoundingClientRect().width, position: getComputedStyle(document.querySelector('.workspace-properties')).position }));
    assert.equal(marketOverlay.position, 'static');
    assert.equal(marketOverlay.property, 210);
    assert.ok(marketOverlay.view < layout.view, 'market property panel must resize chart workspace');
    await page.locator('.primary-nav button').filter({ hasText: '策略实验室' }).click();
    await page.locator('.prototype-strategy').waitFor();
    layout = await page.evaluate(() => ({ id: document.querySelector('.app').dataset.layout, nav: document.querySelector('.primary-nav').getBoundingClientRect().width, directory: document.querySelector('.strategy-directory').getBoundingClientRect().width }));
    assert.equal(layout.id, 'strategy');
    assert.equal(layout.nav, width);
    assert.equal(await page.locator('.primary-nav').evaluate(el => el.getBoundingClientRect().height), 34);
    assert.ok(await page.locator('.primary-nav button').evaluateAll(buttons => buttons.every(el => el.getBoundingClientRect().height === 34)));
    assert.equal(await page.locator('.workspace-shell').getAttribute('data-content-grid'), 'strategy-ide-grid');
    assert.ok(layout.directory >= 200 && layout.directory <= 240, JSON.stringify(layout));
    await page.close();
  }
  console.log('shared geometry and Dashboard/Market/Strategy page-level nav, grid and resizable property presets: PASS');
} finally { await browser.close(); }
