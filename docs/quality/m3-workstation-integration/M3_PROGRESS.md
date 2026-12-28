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
| Dashboard | Yes (bounded API snapshot/search/watchlist and data-operations status) | API mode is isolated from Demo cards; task/Worker/version quality status comes from the operations API; no index/news/industry API or full-market breadth | Open |
| Market | Yes (versioned daily synthetic bars; separate local TDX view) | API-mode navigation leak fixed and regression passed; some API features remain explicitly unavailable | Open |
| Research | Yes (bounded screening/run snapshots/replay, factor evaluation and declaration catalog) | API mode receives selected instrument/version; factor panel is now mounted in Research and Strategy, with synthetic analysis explicitly ineligible; broader scope integration remains partial | Open |
| Strategy | Yes (bounded synthetic backtest plus declaration catalog and independent arithmetic audit) | API Research hands stable instrument/version to the existing engine; ledger audit checks saved fills/marks for one synthetic model only; broader models/strategy breadth remain incomplete | Open |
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

Current branch verification: `env TMPDIR=/dev/shm PYTHONPATH=backend/tests/market:backend/tests/center:backend/src .venv/bin/python -m pytest backend/tests/market backend/tests/research/test_research_api.py -q` — 48 passed, 144 FastAPI deprecation warnings. PR #119 remains Draft at head `73af5292f671fe7d22d8b5c60453b6a2477196d8`; runs 52207588656, 52207694695 and 52207845138 were in progress at the latest check. Earlier runs 52206341498, 52206559071, 52206760581 and 52206962897 passed; current-head CI is not yet confirmed.

Research lifecycle checkpoint: factor definitions now persist in the backend SQLite preferences store as content-addressed immutable versions with a compare-and-swap name head. API supports list/get/save; each save rebuilds the definition through the existing indicator schema validator and verifies its hash. The Research UI saves and loads versions. Research runs continue to retain immutable definition/result snapshots, history, detail and replay. `pytest backend/tests/acceptance/test_m22_factor_research.py backend/tests/research/test_research_api.py -q` — 19 passed; `npm run build`, `PFRT_PYTHON=/workspace/quantstudio/.venv/bin/python npm run test:experimental:http`, and `npm run test:security-master:api` passed with synthetic fixtures. No real-data research eligibility changed.
- Context/range checkpoint: API security selection now normalizes date-only PIT context to an explicit Asia/Shanghai close timestamp and carries it into the saved workspace, Market bars/fundamental queries, Research, Strategy, and QC. Watchlist-to-security navigation retains that PIT context instead of replacing it with client receipt time. Market exposes editable start/end dates; invalid ranges are rejected locally and valid changes drive the selected version/as-of bars request.
- `apps/web`: `npm run build`, `npm run test:security-master:api`, `npm run test:qc:workspace`, and `npm run test:market:service` — passed. The browser fixture checks Dashboard → Market → Research → Strategy → QC as-of/version/identity handoff and verifies custom Market date range requests. These remain synthetic fixtures, not live data validation.
- QC context follow-up: QC date range now initializes and follows the selected security PIT date (two calendar days before through the selected date); explicit PIT instant remains unchanged. The API handoff browser asserts the QC end date tracks the selected security.
- `cd apps/web && npm run build && npm run test:security-master:api && npm run test:qc:workspace` — passed after the QC range alignment, with synthetic fixtures.
- Broader Web regression after context changes: `cd apps/web && npm run test:dashboard:api` — passed; `PFRT_PYTHON=/workspace/quantstudio/.venv/bin/python npm run test:research:http`, `npm run test:experimental:http`, and `npm run test:import:http` — passed. Research/data HTTP harnesses require the repository venv selected through `PFRT_PYTHON`; invoking the research harness without it initially failed because system Python lacks `duckdb`, then the configured venv run passed. Import covers Worker publication, idempotent retry, persistence, PIT, and restart; experimental covers Worker operations, factor analysis and lineage.
- Strategy empty-state wording now reflects the integrated API backtest engine and saved run history instead of claiming version/experiment APIs are absent. `cd apps/web && npm run build && npm run test:security-master:api` — passed; the browser handoff test asserts the corrected state.
- `cd apps/web && npm run test:preview:browser` — passed (mock API/preview UI). `npm run test:local-raw:browser` was not runnable because this session has no explicitly authorized `QS_LOCAL_TDX_RAW_ROOT`, `QS_LOCAL_TDX_SOURCE_ROOT`, and `QS_LOCAL_TDX_RAW_VERSION`; the test intentionally requires those local-data inputs, so no private/local data path was guessed or substituted.

- Research factor/catalog checkpoint: the existing FactorResearchView now also mounts in the API Research workspace, beside screening configurations and run history, so factor definitions, synthetic IC flow and versioned strategy declarations are discoverable in Research. Strategy retains the panel for declaration-to-backtest work. No research gate or source-scope behavior changed. npm run build, npm run test:security-master:api, PFRT_PYTHON=/workspace/quantstudio/.venv/bin/python npm run test:experimental:http, and git diff --check — passed. Synthetic fixtures only.

- Current full acceptance rerun: env TMPDIR=/dev/shm PYTHONPATH=backend/tests/market:backend/tests/center .venv/bin/python -m pytest backend/tests/acceptance -q — 146 passed, 11 subtests passed; 4 FastAPI lifecycle deprecation warnings. This was run after CI 52193999513 failed during the same independent-acceptance workflow step; its remote failure log was unavailable from the current GitHub session. Latest confirmed CI pass remains 52194040574; current-head run 52206341498 is in progress.

- Factor catalog boundary: the strategy declaration list now loads on entry instead of requiring an initial manual refresh. UI copy distinguishes stateless factor definition/evaluation from the persisted versioned strategy declaration catalog; backend currently exposes no separate persisted factor catalog API. Build, security-master API browser, and experimental HTTP browser passed after this change.

- Dashboard operations checkpoint: API Dashboard now reads the existing data-operations status endpoint and displays Worker heartbeat, active/failed task counts, current Raw dataset version/quality, and a Data Center navigation action. Disabled and failed states stay explicit. Build, Dashboard API browser fixture, and cross-workspace security-master browser passed.

- Strategy ledger checkpoint: added authenticated GET /api/v1/backtest-runs/:id/ledger-audit and exposed it from the Strategy workbench. The server independently checks fixed-fee synthetic fills, cash/position transitions, equity marks and instrument/version/PIT bindings; it does not regenerate signals or validate market evidence. Unsupported models return UNSUPPORTED. Targeted backend tests: 16 passed (new audit unit cases plus research API integration); Web build and security-master cross-workspace browser passed.

- Ledger binding follow-up: the audit now fails on saved result instrument, data-version or normalized PIT timestamp mismatch. Targeted audit and Research API tests — 16 passed.

- Ledger malformed-state guard: missing saved mark fields now fail closed instead of producing an audit result. Targeted ledger and Research API tests — 16 passed.

## UI consolidation checkpoint (2026-12-28)

The main Dashboard, Market, Research, Strategy, QC and Data workflows each have one primary navigation entry; `Demo`, `API`, and `Local` are data modes, not parallel navigation destinations. Legacy saved destinations `真实行情` and `数据中心API` normalize to `行情` and `数据中心`. Local mode routes through Market and unsupported workspaces show an explicit mode boundary rather than rendering Demo content. Data Center API mode composes the existing operational task view, Data API/QC workspace, and import preview in one page. Import and QC actions navigate/scroll to the same Data Center entry.

`WorkspaceShell` now provides shared instrument, market, version, PIT/as-of, date range, mode, research run, strategy version, backtest run and task context. Workflow identifiers are persisted in `qs.workspace.context`; active workspace values are JSON persisted and legacy raw values remain readable. Research, Strategy, Factor Research, Data API and Data Operations views update/read the shared context on actual operations. Existing server-side immutable run definitions remain authoritative.

The API Strategy page now also exposes the existing daily backtest panel, preserving the prior saved-run read/replay path inside the single Strategy entry. API workbench and daily panel use the existing backend engine; the browser test explicitly scopes controls to the intended panel.

Current iteration verification:
- `PFRT_PYTHON=/workspace/quantstudio/.venv/bin/python npm run build` — PASS (TypeScript and Vite); existing 712 kB minified main bundle warning remains.
- `npm run test:research:http` — PASS; synthetic backend HTTP screening, configuration/run persistence, replay, backtest lifecycle, restart restore and QC path.
- `npm run test:import:http` — PASS; synthetic `.day`/CSV import, idempotent retry, version/PIT/indicator/fundamental flows and restart.
- `npm run test:experimental:http` — PASS; Local TDX fixture and blocked research/PIT behavior.
- `npm run test:security-master:api` — PASS; Dashboard → Market → Research → Strategy → QC identity/version/PIT and error isolation.
- `npm run test:qc:workspace` — PASS; report execution/history/detail, undetermined evidence and failure isolation.
- `npm run test:dashboard:api` — PASS; versioned master search, bounded market sample, watchlist persistence and Demo-card isolation.
- `npm run test:market:service` — PASS; bar aggregation/validation, cancellation and API error isolation.
- `npm run test:preview:browser` — PASS after explicitly selecting API mode before the unified Data Center route.
- `node tests/research_service_browser_test.mjs` — PASS; API Research config save/restore, run snapshot/history, failure isolation and Demo-mode route.
- `npm run test:local-raw:browser` — NOT RUN: required `QS_LOCAL_TDX_RAW_ROOT`, `QS_LOCAL_TDX_SOURCE_ROOT` and `QS_LOCAL_TDX_RAW_VERSION` are unavailable; test stopped at its authorization/input guard before reading data.

Tauri native acceptance remains open. Host lacks Rust/Cargo and GLib/GTK/WebKit development packages. A rootless Docker Rust build environment was attempted once; pulling the full image exhausted available disk, and the slim container setup also reached the host storage limit before apt completed. Temporary images/containers were removed. No native build or runtime result is claimed; do not repeat this route without a higher-storage environment.

PR #119 remains Draft. The current UI integration changes are not yet pushed and therefore have no CI evidence. Continue with diff review, commit and push on the existing branch; retain Draft until six-workspace acceptance and current-head CI evidence are available.

CI evidence: run `52216772567` on code commit `996fa374c2d777dcc0df9303fb9ae8e282af695e` completed successfully on its rerun. The first attempt failed only at `test_cancel_cannot_hide_raw_publication_after_queue_crash` when the immediate task read was still `queued`; no test or assertion was changed. The rerun passed Independent Acceptance and every Web/API/browser step. PR #119 remains Draft.

## UI business-closure regression and native CI checkpoint (2026-12-28)

Fixed a post-import Market handoff defect. The security-master endpoint searches effective aliases (code/name), not `instrument_id`; the import callback had passed the stable ID as its search term, so the committed dataset was published but Market never issued the versioned bars request. Import now resolves the record from the imported version and then matches the stable ID exactly. Mode revalidation searches the prior code/name and matches the same stable ID; Research-to-Strategy resolution uses the same contract. No backend API or synthetic result was added.

Shared date context now follows the active Market range, Research run/saved snapshot range, Strategy backtest definition and QC date range. Import publishes the receipt version and date range into context, clears the incompatible prior security selection, then resolves the imported security against the server-published version before opening Market.

Verification in this iteration:
- `npm run build` — PASS (TypeScript and Vite; 716 kB minified entry chunk warning remains).
- `npm run test:import:http` — PASS; authenticated synthetic import, lost response/idempotent retry, versioned bars, immutable prior version and server restart persistence.
- `npm run test:security-master:api` — PASS; Dashboard → Market → Research → Strategy → QC identity/version/PIT handoff, API error isolation, API → Local → Demo → API mode switch and refresh restoration (synthetic contract fixture).
- `node tests/research_service_browser_test.mjs` — PASS; saved Research configuration, run snapshot/history, refresh restoration and Demo mode (synthetic API fixture).
- `npm run test:experimental:http` — PASS (synthetic worker and research integration fixtures).
- `PFRT_TEST_LOCAL_WORKER=1 npm run test:import:http` — PASS; synthetic Raw catalog, Worker task creation/execution, LocalDayUpdateHandler/DayStore publication, version/QC reads, backup and restore. No authorized user data.
- Native host inspection: 3.1 GiB available; Rust/Cargo absent; `pkg-config` cannot resolve `glib-2.0`, GTK3 or WebKitGTK 4.1. No local native build/run is claimed. Docker installation was not retried.

Added a Linux Tauri native build and Xvfb window-start check to the existing PR workflow. It installs WebKitGTK build dependencies on GitHub's Ubuntu runner, runs locked Cargo build, then launches the shell under Xvfb and checks for a visible PFRT window. This is pending a new CI run; Web build is not treated as native acceptance. PR #119 stays Draft.

First native CI attempt (`52226211031`) confirmed Rust, WebKitGTK and GTK dependencies installed and compiled; Cargo then failed because Tauri's context macro tried to load the absent default `apps/desktop/icons/icon.png`. As this app has `bundle.active=false` and CI validates the runnable shell rather than a distributable bundle, `tauri.conf.json` now explicitly sets an empty bundle icon list. This configuration fix needs a fresh native CI run before acceptance.
