import { test as base, expect, type Page } from '@playwright/test';

export type BrowserDiagnostics = { consoleErrors: string[]; pageErrors: string[]; failedRequests: string[]; badResponses: string[] };
export type SmokeFixtures = { diagnostics: BrowserDiagnostics; recordDiagnostics: void };

export const test = base.extend<SmokeFixtures>({
  diagnostics: async ({}, use) => use({ consoleErrors: [], pageErrors: [], failedRequests: [], badResponses: [] }),
  recordDiagnostics: [async ({ page, diagnostics }, use) => {
    const consoleError = (message: { text(): string }) => diagnostics.consoleErrors.push(message.text());
    const pageError = (error: Error) => diagnostics.pageErrors.push(error.stack || error.message);
    const requestFailed = (request: { method(): string; url(): string; failure(): { errorText?: string } | null }) => diagnostics.failedRequests.push(`${request.method()} ${request.url()} ${request.failure()?.errorText || ''}`);
    const response = (item: { status(): number; url(): string; request(): { method(): string } }) => { if (item.status() >= 400) diagnostics.badResponses.push(`${item.request().method()} ${item.status()} ${item.url()}`); };
    page.on('console', message => { if (message.type() === 'error') consoleError(message); });
    page.on('pageerror', pageError);
    page.on('requestfailed', requestFailed);
    page.on('response', response);
    await use();
    page.off('pageerror', pageError);
  }, { auto: true }],
});

export { expect };

test.afterEach(async ({ page, diagnostics }, testInfo) => {
  const text = JSON.stringify(diagnostics, null, 2);
  await testInfo.attach('browser-console-and-api-logs', { body: Buffer.from(text), contentType: 'application/json' });
  if (testInfo.status !== testInfo.expectedStatus) {
    console.error(`[ui-smoke diagnostics] ${testInfo.title}\n${text}`);
  }
});

export async function installApiFixture(page: Page, options: { unavailable?: boolean } = {}) {
  await page.route('http://127.0.0.1:8785/**', async route => {
    const url = new URL(route.request().url());
    if (options.unavailable && url.pathname === '/api/v1/preferences') {
      await route.fulfill({ status: 503, contentType: 'application/json', body: JSON.stringify({ error: 'synthetic fixture unavailable' }) });
      return;
    }
    if (url.pathname === '/api/v1/preferences') return route.fulfill({ json: { revision: 1, workspace: null } });
    if (url.pathname.startsWith('/api/v1/bootstrap')) return route.fulfill({ json: { version: 'fixture-v1', source: 'SYNTHETIC_FIXTURE', instruments: [], history_rows: 0 } });
    if (url.pathname === '/api/v1/versions') return route.fulfill({ json: { versions: [{ version: 'fixture-v1', source: 'SYNTHETIC_FIXTURE', quality_status: 'VALIDATED' }] } });
    if (url.pathname === '/api/v1/security-master/search') return route.fulfill({ json: { records: [], version: 'fixture-v1', as_of: '2025-01-01T00:00:00Z', received_at: '2025-01-01T00:00:00Z' } });
    if (url.pathname === '/api/v1/factor-research/strategies') return route.fulfill({ json: { strategies: [] } });
    if (url.pathname === '/api/v1/factor-research/factors') return route.fulfill({ json: { factors: [] } });
    await route.fulfill({ status: 404, contentType: 'application/json', body: JSON.stringify({ error: 'No deterministic fixture for ' + url.pathname }) });
  });
}

export async function expectNoHorizontalOverflow(page: Page) {
  const dimensions = await page.evaluate(() => ({ width: document.documentElement.clientWidth, scroll: document.documentElement.scrollWidth }));
  expect(dimensions.scroll, `document overflow: ${JSON.stringify(dimensions)}`).toBeLessThanOrEqual(dimensions.width + 1);
}
