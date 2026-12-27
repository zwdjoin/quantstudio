# M3 integration progress

## Checkpoint

- Starting main: `45b6930c93e1cdd6d4acae25a3e3c85f0c7abe8e` (matches fetched `origin/main`).
- Working branch: `feature/m3-unified-workstation-integration`.
- Audit scope: all six workspaces and Web/Tauri/API/data paths; see `M3_INTEGRATION_AUDIT.md` and `M3_API_MAPPING.md`.
- Current implementation checkpoint: fixed the API-mode market navigation leak. It now uses API security master and reports empty/error results without Demo fallback. Updated the cross-platform browser launcher in existing Web tests to detect `/usr/bin/chromium` on Linux while preserving macOS and Playwright fallback paths.

## Workspace status

| Workspace | API path exists | Audit result | M3 completion |
|---|---|---|---|
| Dashboard | Partial (master search/watchlist) | overview, activity, breadth remain Demo | Open |
| Market | Yes (versioned daily synthetic bars; separate local TDX view) | API-mode navigation leak fixed and regression passed; some API features remain explicitly unavailable | Open |
| Research | Yes (bounded screening/run snapshots/replay) | primary default page remains Demo; coverage bounded | Open |
| Strategy | Yes (bounded synthetic backtest) | primary default page remains Demo; strategy catalog/version flow incomplete | Open |
| QC | Partial | API metadata/evidence reads exist; simulated default; execution/history incomplete | Open |
| Data | Yes (Center, imports, versions, worker operations) | real operational view exists alongside simulated import path | Open |

## Limits and next work

Cloud runs will use only fixed synthetic fixtures. No local TDX records, derived data, credentials, absolute paths, or vendor data enter this branch. User-authorized local TDX research, full PIT/standard admission, production collection, full-market coverage, complete factor/strategy/QC breadth, and real macOS/Windows Tauri checks remain unaccepted unless separately proven under their gates.

## Current branch verification

- `npm ci --cache /workspace/quantstudio/.npm-cache` — passed; 27 Web packages installed. npm reported one unapproved `esbuild` install script; Vite build nevertheless completed.
- `npm run build` (apps/web) — passed; TypeScript and Vite production build. Existing chunk warning: main JS about 686 kB (>500 kB threshold).
- `npm run test:security-master:api` (apps/web) — passed; synthetic browser route coverage includes API selection, watchlist persistence, API bars and navigation back into API market without Demo.
- `npm run test:market:service` (apps/web) — passed; synthetic contract/error/cancellation/quality coverage.
- `env TMPDIR=/dev/shm PFRT_PYTHON=/workspace/quantstudio/.venv/bin/python npm run test:import:http` — passed; synthetic `.day`/CSV import, publish/query, dropped-response idempotent retry, watchlist/search persistence, immutable versions, PIT/fundamentals/indicators and API/Web restart.
- `PYTHONPATH=backend/tests/market .venv/bin/python -m pytest backend/tests/market -q` — passed, 32 tests. FastAPI `on_event` deprecation warnings remain.
- `node tests/research_service_browser_test.mjs` — passed; synthetic research API workspace save/restore, run snapshot/history and error isolation.
- `PFRT_PYTHON=/workspace/quantstudio/.venv/bin/python npm run test:research:http` — passed; real local synthetic FastAPI/Chromium screening, formula, replay and persistence across API restart.
- Cross-platform Chromium checks passed: `workspace_shell_test.mjs`, `shell_geometry_test.mjs`, `data_status_browser_test.mjs`, `data_status_component_browser_test.mjs`, `initial_retry_test.mjs`, `prototype_error_state_test.mjs`, `market_chart_interaction_test.mjs`, `market_indicator_data_test.mjs`, `workspace_state_matrix_test.mjs`, `visual_target_test.mjs`, `watchlist_fundamentals_contract_test.mjs`, and `strategy_service_contract_test.mjs`. Updated legacy test launchers to use the existing browser detector; corrected stale expectations/locators for the current 10-item navigation.
- Full `PYTHONPATH=backend/tests/market:backend/tests/center .venv/bin/python -m pytest backend/tests -q` — first completed with 478 passed, 164 failed, 21 errors (69 subtests passed). The environment exposes `/tmp/.git`; repository path-fence tests rejected pytest's default `/tmp/pytest-of-agent/...` temporary roots. This was an invalid environment run, not a clean code result.
- Environment-corrected full coverage: installed the CI-declared `pytz==2026.6` into the local `.venv`; `env TMPDIR=/dev/shm PYTHONPATH=backend/tests/market:backend/tests/center .venv/bin/python -m pytest backend/tests -q --ignore=backend/tests/center/test_trusted_time.py` — 651 passed, 71 subtests passed. The ignored module was run separately with `env TMPDIR=/var/tmp/quantstudio-m3-tests PYTHONPATH=backend/tests/market:backend/tests/center .venv/bin/python -m pytest backend/tests/center/test_trusted_time.py -q` using approved `/var/tmp` access — 12 passed. This split avoids `/tmp/.git` path-fence collisions and `/dev/shm`'s `noexec` mount without changing tests or production safety code.
- `RUSTUP_HOME=/workspace/quantstudio/.rustup CARGO_HOME=/workspace/quantstudio/.cargo .../cargo check --locked` — blocked by missing system `glib-2.0` development package. Rust 1.101 is installed in this workspace; no sudo is available to install OS packages.
- Initial invocations also exposed the outdated UI label, stale 9-item navigation expectation/ambiguous market locator, missing `PYTHONPATH`, and an integration script's `PFRT_PYTHON` variable requirement; these were corrected and relevant checks rerun. The repository CI already declares `pytest==9.2.0 pytz==2026.6`; no dependency manifest change was needed.

Next: continue closing the audited workspace gaps through existing services, starting with Dashboard source separation and QC/Data unified mode. Do not mark REQ/TASK accepted based on a bounded slice.
