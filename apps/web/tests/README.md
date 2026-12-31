# Web test suite

This directory contains the Web service-contract, browser-regression and local HTTP integration tests used by QuantStudio CI.

## Test layers

| Layer | CI job / command | Coverage |
|---|---|---|
| Syntax preflight | `npm run test:syntax --prefix apps/web` | Parses every root-level `.mjs` test before Chromium is installed. |
| Service contracts | `web-regression` | Data Management/QC, Strategy, Market, Research, Watchlist and Fundamentals adapter contracts. |
| Deterministic browser regression | `web-regression` | DataStatus states, retries, chart interactions and indicator values, error isolation, workspace navigation/state, responsive geometry and screenshots. |
| HTTP integration | `web-http` | Local synthetic backend, authentication, API workspaces, imports, QC, research, backtest/replay and persistence across restart. |
| UI smoke / business E2E | `ui-quality` | Playwright smoke and affected business workflows using the configured Playwright projects. |
| Desktop acceptance | `desktop-shell` | Tauri native build, launch, window geometry and close lifecycle. |

## Test inventory

### Service contracts

- `data_qc_contract_test.mjs`
- `strategy_service_contract_test.mjs`
- `market_service_contract_test.mjs`
- `research_service_contract_test.mjs`
- `watchlist_fundamentals_contract_test.mjs`

### Deterministic browser regression

- `data_status_browser_test.mjs` and `data_status_component_browser_test.mjs`
- `initial_retry_test.mjs`
- `market_chart_interaction_test.mjs` and `market_indicator_data_test.mjs`
- `prototype_error_state_test.mjs`
- `shell_geometry_test.mjs`, `workspace_shell_test.mjs`, `workspace_state_matrix_test.mjs`
- `visual_target_test.mjs` and `prototype_screenshots.mjs`

### HTTP integration

- `preview_browser_test.mjs`
- `data_qc_workspace_browser_test.mjs`
- `api_dashboard_browser_test.mjs`
- `security_master_api_browser_test.mjs`
- `import_http_browser_test.mjs`
- `experimental_http_test.mjs`
- `research_workbench_http_test.mjs`

The HTTP scripts use temporary local service roots and synthetic fixtures. The research workbench integration intentionally retains one cross-module flow so it can verify context handoff, backtest/replay identity, result equality and persistence across a service restart. Focused adapter contracts remain separate for faster fault isolation.

### Explicitly configured local-data test

- `local_raw_history_browser_test.mjs` is an opt-in test. It requires `QS_LOCAL_TDX_RAW_ROOT`, `QS_LOCAL_TDX_SOURCE_ROOT` and `QS_LOCAL_TDX_RAW_VERSION`; it is not part of the default pull-request CI because it depends on an explicitly supplied local raw-data source.

## Authoring and maintenance rules

1. Prefer Playwright locator auto-waiting, `waitForFunction`, `waitForResponse` and request/event assertions over arbitrary sleeps.
2. Keep a fixed delay only when the delay itself is the behavior under test (for example, debounce) or when a visual/chart transition has no observable completion signal. Add a short comment explaining why.
3. Prefer accessible roles and labels for user-visible controls. Use `data-testid` for stable page boundaries and state that are not naturally exposed to users.
4. Use synthetic fixtures and local HTTP services. Do not make live market-provider requests in pull-request tests.
5. Preserve assertions for provenance, PIT/version isolation, authentication, persistence, replay linkage and deterministic result equality. Do not weaken an assertion just to make CI green.
6. Keep focused service-contract tests small. Use an integrated browser/HTTP test only when the cross-module sequence itself is the acceptance target.
7. Run `npm run test:syntax --prefix apps/web` before browser suites when changing test scripts. CI runs this preflight in both Web jobs.

`browser_executable.mjs` centralizes Chromium selection. `check-syntax.mjs` implements the Node syntax preflight.
