# M3 integration progress

## Checkpoint

- Starting main: `45b6930c93e1cdd6d4acae25a3e3c85f0c7abe8e` (matches fetched `origin/main`).
- Working branch: `feature/m3-unified-workstation-integration`.
- Audit scope: all six workspaces and Web/Tauri/API/data paths; see `M3_INTEGRATION_AUDIT.md` and `M3_API_MAPPING.md`.
- Current implementation checkpoint: fixed the API-mode market navigation leak. It now uses API security master and reports empty/error results without Demo fallback. Updated the cross-platform browser launcher in existing Web tests to detect `/usr/bin/chromium` on Linux while preserving macOS and Playwright fallback paths.
- Follow-up checkpoint: wired the existing synthetic Center quality report API into the API QC workspace: calendar selection, version/instrument/date/as-of inputs, report execution, history, detail, and explicit UNDETERMINED/issue counts. Added contract and browser coverage. This does not accept Raw/provider QC or real-data admission.
- Dashboard checkpoint: API mode now has a separate version-bound snapshot view that queries up to 20 master records and daily bars, computes breadth only from that bounded sample, supports API master search, and writes/removes API watchlist entries. Demo-only news/activity/industry cards are absent in API mode; the global API notification affordance is disabled and labeled unavailable.
- Cross-workspace checkpoint: the API Market workspace now opens API Research with the selected stable `instrument_id` and its master-data version prefilled. The browser regression exercises Dashboard search → Market bars/watchlist → Research context and checks both fields. No new pool-write API was invented; research still uses its existing bounded screening/run APIs.
- Strategy/QC checkpoint: the existing API backtest workspace receives the same instrument/version; its QC handoff reloads the requested security identity in that version and prefills QC's instrument plus matching data version. This keeps the report explicitly scoped and still requires a separate user-submitted check.
- Market copy checkpoint: the API chart's indicator control is now labeled `API 图表指标`; the browser contract asserts API and Demo controls are distinguishable while keeping the same bounded indicator calculations.
- Research/strategy checkpoint: API strategy workbench now exposes the existing factor definition/analyze and append-only strategy catalog endpoints. Users can validate definitions, save versioned strategy declarations, and load an exact stored version; generated analysis inputs remain explicitly synthetic and `research_eligible=false` is not overridden. Research screening rows and the selected pool context can hand the stable security ID plus chosen version directly into the API backtest workbench, which then keeps the QC version handoff.
- Backtest result checkpoint: the existing engine supplies a daily equity curve and fills but no summary metrics. API Strategy UI now derives interval return and peak-to-trough drawdown from that engine curve only when every mark is known; incomplete valuations render as unavailable. No engine or gate behavior changed.
- QC calendar checkpoint: calendar selection now keys on both calendar ID and immutable calendar version. The executed report displays the selected calendar version; a same-ID/two-version browser fixture verifies request and report preserve the selected version.
- Dashboard failure checkpoint: individual API daily-bar sample failures now remain visible per security while other successfully loaded samples and master search remain available; the sample is counted as unknown for breadth and never replaced with Demo data.
- Dashboard provenance checkpoint: API overview displays both security-master receipt time and market-sample receipt time, plus source and per-security failure count.
- Market period checkpoint: API 周K/月K now aggregate the selected version's validated daily bars in the shared Market Service; API source/version/as-of are preserved and the view labels the aggregate as derived. Intraday remains explicitly unavailable with an API error.
- Factor research checkpoint: FactorResearchView can submit a clearly synthetic forward-outcome sample to the existing outcomes API and display daily/mean IC. The response's `research_eligible=false` is shown as returned; it is not promoted to real research evidence.
- Data lineage checkpoint: Data Operations now exposes a read-only, path-free Raw version lineage endpoint over its already authorized Raw Catalog. The UI shows Manifest/import provenance and preserves `pit_eligible=false`; the general Data Center route can remain disabled independently.

## Workspace status

| Workspace | API path exists | Audit result | M3 completion |
|---|---|---|---|
| Dashboard | Yes (bounded API snapshot/search/watchlist) | API mode is isolated from Demo cards; no index/news/task/industry API or full-market breadth | Open |
| Market | Yes (versioned daily synthetic bars; separate local TDX view) | API-mode navigation leak fixed and regression passed; some API features remain explicitly unavailable | Open |
| Research | Yes (bounded screening/run snapshots/replay) | API mode can receive stable selected instrument/version from Market; factor breadth and complete project lifecycle remain incomplete | Open |
| Strategy | Yes (bounded synthetic backtest) | API Research hands stable instrument/version to the existing workbench; strategy catalog/version breadth remains incomplete | Open |
| QC | Yes (synthetic Center report lifecycle) | API mode now runs and reads report history/detail; wider Raw/provider QC and independent admission remain incomplete | Open |
| Data | Yes (Center, imports, versions, worker operations) | real operational view exists alongside simulated import path | Open |

## Limits and next work

Cloud runs will use only fixed synthetic fixtures. No local TDX records, derived data, credentials, absolute paths, or vendor data enter this branch. User-authorized local TDX research, full PIT/standard admission, production collection, full-market coverage, complete factor/strategy/QC breadth, and real macOS/Windows Tauri checks remain unaccepted unless separately proven under their gates.

## Current branch verification

- `npm ci --cache /workspace/quantstudio/.npm-cache` — passed; 27 Web packages installed. npm reported one unapproved `esbuild` install script; Vite build nevertheless completed.
- `npm run build` (apps/web) — passed; TypeScript and Vite production build. Existing chunk warning: main JS about 686 kB (>500 kB threshold).
- `npm run test:security-master:api` (apps/web) — current branch checks Dashboard → Market → Research → Strategy → QC context handoff and verifies stable instrument ID plus selected data version at each transition.
- `npm run build` and `npm run test:security-master:api` rerun after the API/Demo chart-label correction — passed; Vite still reports the existing >500 kB main bundle warning.
- `npm run test:qc:workspace` (apps/web) — passed; synthetic UI report run, history/detail, UNDETERMINED evidence and API failure isolation.
- `npm run test:dashboard:api` (apps/web) — passed; synthetic versioned master search and daily-bar sample, saved API watchlist, and Demo-card isolation.
- `npm run test:experimental:http` (apps/web; `PFRT_PYTHON=/workspace/quantstudio/.venv/bin/python`) — passed after hardening the browser harness: per-run ephemeral ports, direct Vite CLI startup, API mode for Worker checks, Demo mode restored for the separate factor prototype, and forced child cleanup. Covers experimental market, blocked scope/PIT behavior, Data Center Worker sync/scheduling, and synthetic factor API.
- `npm run test:security-master:api` — passed; Dashboard → Market → Research → Strategy → QC stable ID/version handoff and API failure isolation.
- `npm run test:security-master:api` (rerun after adding the Research → Strategy exact ID/version callback) — passed with a synthetic browser contract fixture. The test now waits for the Dashboard's actual Preferences PUT before checking watchlist state.
- `npm run test:experimental:http` — passed with the API factor definition, strategy declaration save/version read, Worker UI and experimental HTTP fixture; generated factor inputs remain synthetic.
- `npm run test:security-master:api` — passed with synthetic API backtest fixture; validates Research → Strategy ID/version handoff, equity-curve interval return/drawdown display, then Strategy → QC context.
- `npm run test:qc:workspace` and `node tests/data_qc_contract_test.mjs` — passed with two versions of one calendar ID; selected calendar version is retained by the QC request/report.
- `npm run test:dashboard:api` — passed with an injected 503 for one security's daily bars; the other sample still renders, the failure is visible, and Demo market cards remain absent.
- `npm run build` and `npm run test:dashboard:api` — passed after adding separate master and market receipt timestamps.
- `npm run test:market:service` — passed for daily, derived weekly/monthly OHLCV aggregation and explicit intraday-unavailable behavior. `npm run test:security-master:api` — passed with API Market period switching in the cross-workspace route.
- `npm run test:experimental:http` — passed against the real synthetic API/Worker fixture; opened Raw Manifest lineage and asserted PIT remains ineligible.
- `npm run test:experimental:http` — passed API factor define → synthetic analyze → forward outcomes/IC, strategy declaration save/version read; asserted `research_eligible=false` remains visible.
- `env TMPDIR=/dev/shm PYTHONPATH=backend/tests/market:backend/tests/center .venv/bin/python -m pytest backend/tests/acceptance/test_m21_data_operations.py -q` — 10 passed (existing worker/Raw operations regression module).
- `npm run test:qc:workspace` and `node tests/data_qc_contract_test.mjs` — passed; report lifecycle/history/detail, explicit UNDETERMINED evidence and API error isolation.
- `node tests/workspace_state_matrix_test.mjs` (with Vite on `127.0.0.1:5173`) — passed; mode isolation, status/retry, long-content scroll and page-state checks at 1440/1920. `git diff --check` — passed.
- CI run `52138739855` exposed two harness defects in `experimental_http_test.mjs`: fixed-port collision/orphan Vite and a Worker step running in Demo mode. Both were corrected and the full test now passes locally; CI must rerun on the next push.
- CI run `52191509337` failed in the pre-existing `test_cli_and_queue_control`: the CLI worker returned the requested ID while the recorded task still showed `queued`. The full Data Operations acceptance module passed locally (10/10), and the CLI case passed five consecutive repeats plus a fresh targeted run. The assertion now includes the complete task record on failure to expose `attempts/error_code` in the next CI trace; no assertion was weakened.
- `node tests/data_qc_contract_test.mjs` (apps/web) — passed; synthetic service requests validate versions/calendars/report provenance, history, detail, and errors.
- `npm run test:market:service` (apps/web) — passed; synthetic contract/error/cancellation/quality coverage.
- `env TMPDIR=/dev/shm PFRT_PYTHON=/workspace/quantstudio/.venv/bin/python npm run test:import:http` — passed; synthetic `.day`/CSV import, publish/query, dropped-response idempotent retry, watchlist/search persistence, immutable versions, PIT/fundamentals/indicators and API/Web restart.
- `env TMPDIR=/dev/shm PFRT_TEST_LOCAL_WORKER=1 PFRT_PYTHON=/workspace/quantstudio/.venv/bin/python npm run test:import:http` — passed; real synthetic Worker/LocalDayUpdateHandler publication, Data Center quality/backup/restore, three-market Raw archive, dropped-response idempotent retry, PIT/fundamental/indicator checks and restart persistence.
- `PYTHONPATH=backend/tests/market .venv/bin/python -m pytest backend/tests/market -q` — passed, 32 tests. FastAPI `on_event` deprecation warnings remain.
- `node tests/research_service_browser_test.mjs` — passed; synthetic research API workspace save/restore, run snapshot/history and error isolation.
- `PFRT_PYTHON=/workspace/quantstudio/.venv/bin/python npm run test:research:http` — passed on current branch; real local synthetic FastAPI/Chromium screening, saved configurations/runs, existing backtest engine and ledger replay, and persistence across API restart. Updated only the QC metadata button locator after the UI label became explicit.
- Cross-platform Chromium checks passed: `workspace_shell_test.mjs`, `shell_geometry_test.mjs`, `data_status_browser_test.mjs`, `data_status_component_browser_test.mjs`, `initial_retry_test.mjs`, `prototype_error_state_test.mjs`, `market_chart_interaction_test.mjs`, `market_indicator_data_test.mjs`, `workspace_state_matrix_test.mjs`, `visual_target_test.mjs`, `watchlist_fundamentals_contract_test.mjs`, and `strategy_service_contract_test.mjs`. Updated legacy test launchers to use the existing browser detector; corrected stale expectations/locators for the current 10-item navigation.
- `git diff --check` — passed after QC integration edits; CI validation is pending on Draft PR #119.
- Full `PYTHONPATH=backend/tests/market:backend/tests/center .venv/bin/python -m pytest backend/tests -q` — first completed with 478 passed, 164 failed, 21 errors (69 subtests passed). The environment exposes `/tmp/.git`; repository path-fence tests rejected pytest's default `/tmp/pytest-of-agent/...` temporary roots. This was an invalid environment run, not a clean code result.
- Environment-corrected full coverage: installed the CI-declared `pytz==2026.6` into the local `.venv`; `env TMPDIR=/dev/shm PYTHONPATH=backend/tests/market:backend/tests/center .venv/bin/python -m pytest backend/tests -q --ignore=backend/tests/center/test_trusted_time.py` — 651 passed, 71 subtests passed. The ignored module was run separately with `env TMPDIR=/var/tmp/quantstudio-m3-tests PYTHONPATH=backend/tests/market:backend/tests/center .venv/bin/python -m pytest backend/tests/center/test_trusted_time.py -q` using approved `/var/tmp` access — 12 passed. This split avoids `/tmp/.git` path-fence collisions and `/dev/shm`'s `noexec` mount without changing tests or production safety code.
- `RUSTUP_HOME=/workspace/quantstudio/.rustup CARGO_HOME=/workspace/quantstudio/.cargo .../cargo check --locked` — blocked by missing system `glib-2.0` development package. Rust 1.101 is installed in this workspace; no sudo is available to install OS packages.
- Initial invocations also exposed the outdated UI label, stale 9-item navigation expectation/ambiguous market locator, missing `PYTHONPATH`, and an integration script's `PFRT_PYTHON` variable requirement; these were corrected and relevant checks rerun. The repository CI already declares `pytest==9.2.0 pytz==2026.6`; no dependency manifest change was needed.

Next: continue Research and Strategy API coverage beyond the bounded screening/backtest slice, especially strategy catalog/version editing and result/history evidence. Then rerun the full CI workflow and retain Draft state until the six workspace acceptance gates are actually met. Do not mark REQ/TASK accepted based on a bounded slice.
