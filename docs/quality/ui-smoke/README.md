# Deterministic UI Smoke Tests

QuantStudio's web workspace smoke suite uses Playwright Test and deterministic browser/API fixtures. It does not call a visual model, a language model, production market data, or a real Provider. Existing HTTP browser tests remain in place and continue to exercise synthetic backend workflows.

## Run locally

```bash
cd apps/web
npm ci
npx playwright-core install chromium
npm run test:ui-smoke
```

If Chromium is installed outside Playwright's cache, set `CHROMIUM_EXECUTABLE=/absolute/path/to/chromium`. The Playwright Test runner uses the same executable. The suite builds the web bundle and starts Vite Preview automatically.

## Coverage

`apps/web/tests/ui-smoke/workspaces.spec.ts` checks primary navigation for all six workspaces, mode isolation, API 503 state and recovery, Local unsupported messaging, narrow viewport overflow, reload restoration, and uncaught browser errors. API calls that must be controlled use Playwright route fixtures. Diagnostics attach browser console errors, page exceptions, failed requests, and HTTP error responses to each test.

The repository's existing browser/API scripts cover synthetic backend operations such as imports and Worker restarts, Research history/replay, QC reports, Dashboard API, and security-master context handoff. They remain separate because they launch dedicated backend test fixtures and are not replaced by browser-only mocks.

Level 2 business UI cases run with `npm run test:ui-business --prefix apps/web`. Coverage boundaries and per-test endpoint mapping are in [UI_E2E_COVERAGE.md](./UI_E2E_COVERAGE.md). These cases use deterministic API fixtures to assert actual UI actions and requests. Existing synthetic HTTP integration scripts continue to provide the real-backend persistence/restart evidence; the two kinds of evidence are reported separately.

## Reports

Playwright HTML report: `apps/web/playwright-report/`

JUnit: `apps/web/test-results/ui-smoke-junit.xml`

Failure screenshots and traces: `apps/web/test-results/`

CI uploads the report, traces, screenshots, and per-test diagnostic JSON for 21 days.

## CI

`.github/workflows/quantstudio-mvp.yml` runs on pull requests, pushes to `main`, a daily UTC schedule, and manual dispatch. The workflow's Linux Tauri step is a separate native build/window test; it is not counted as Playwright web coverage.

Level 1 always runs for PRs. Level 2 runs on a PR when the Web UI, its business E2E/config/dependency files, or the workflow changes; it runs fully on main, daily, and manual dispatch. Both HTML reports, JUnit, screenshots, traces and per-test browser console/API request-response JSON attachments are included in the workflow artifact.
