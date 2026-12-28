# M3 QA and acceptance ledger

This ledger distinguishes code checks from formal requirement acceptance. Only synthetic, `project-test-only` data may be used in cloud.

| Area | Required evidence | Current state |
|---|---|---|
| Audit / traceability | Six-workspace call-chain inventory and API mapping | Completed in this branch |
| Web | TypeScript/Vite build, targeted component or service checks, existing HTTP browser regression for touched workflows | Build passed after QC and Dashboard wiring; `npm run test:qc:workspace`, `node tests/data_qc_contract_test.mjs`, and `npm run test:dashboard:api` passed with synthetic fixtures; earlier market service/API master routing, research real HTTP browser, shell/geometry, data status/retry, market chart/indicator, mode matrix, visual target, watchlist/fundamentals and strategy service checks passed. |
| Backend/API | Existing relevant unit/integration suites and contract/browser regression | Market suite passed 32/32; current synthetic Research/API and Data Center/Worker HTTP browser suites passed, including backtest replay/ledger and import/backup/restore; targeted QC API contract passed. Backend suite coverage passed in two environment-corrected runs: 651 passed plus 71 subtests (all except trusted-time module under `/dev/shm`) and trusted-time module 12 passed under approved executable `/var/tmp`. No backend failures remain in those full-suite runs. |
| Business closures | Search/detail, bars/indicators, watchlist persistence, fundamentals, research/screening/run replay, backtest/ledger, QC evidence, import/version/worker/error flows | API Dashboard master search, bounded daily bars, sample breadth and watchlist write are verified; Market → Research → Strategy → QC preserves stable instrument ID/version, and a screening-row handoff now reloads that exact context. API Factor definition and append-only strategy catalog save/version read are wired into Strategy; synthetic factor analysis remains explicitly ineligible. The API backtest UI derives interval return and maximum drawdown from the existing engine equity curve only when every valuation is known. Current synthetic Research HTTP regression covers screening, existing backtest engine, replay and persisted ledger. QC Center report run/history/detail and failure path are verified. Data import/worker and research have bounded tests. Broader Raw/provider QC and full M3 closure remain unaccepted. |
| Data trust | Explicit source, license, quality, version, as-of and failure state; no Demo fallback after API failure | Must be checked per workflow |
| Tauri | Rust build and runtime smoke check | Rust/Cargo 1.101 installed in workspace; `cargo check --locked` blocked because GLib/GTK/WebKit development libraries are absent and the environment has no sudo; desktop OS acceptance still requires native hosts |
| Security / permissions | Loopback authentication, authorization, safe local file boundary, logging and provider/license gates | Existing controls must be preserved; no broad security re-acceptance claimed |
| PR / CI | Pushed branch, formal review, required CI and protected merge state | Draft PR #119 remains open. Latest confirmed CI pass is 52194040574. Run 52193999513 failed during the independent acceptance step; GitHub exposed no failed-step log in this session. The full acceptance suite was rerun locally with repository-safe temp paths: env TMPDIR=/dev/shm PYTHONPATH=backend/tests/market:backend/tests/center .venv/bin/python -m pytest backend/tests/acceptance -q — 146 passed, 11 subtests passed (4 FastAPI deprecation warnings). Newer run 52206341498 is in progress on the current branch. |

For each new run, record exact command, exit status, environment, fixture scope and result here. Do not reuse historical PASS as current branch evidence. A synthetic pass does not accept real-data, complete PIT, Standard, production, macOS or Windows requirements.

Latest branch checks: `npm run build` passed (existing >500 kB main bundle warning); API Dashboard, QC workspace, API security-master handoff, experimental HTTP browser, data/QC contract and workspace-state matrix checks passed with synthetic fixtures. Market Service contract validates API daily bars, derived weekly/monthly OHLCV and explicit unavailable intraday behavior; the cross-workspace browser switches API Market periods. Dashboard browser coverage injects a 503 on one security's bars and confirms other samples remain, with explicit per-row failure and no Demo fallback; the UI separates master and market receipt timestamps. The security-master browser check exercises Research → Strategy context, backtest equity curve interval return/drawdown, and Strategy → QC context. The experimental browser check exercises API factor define/analyze/forward-outcome IC, strategy version save/read, Worker task/schedule UI, and Raw version lineage while preserving research and PIT ineligibility. QC browser coverage includes two calendar versions sharing one ID and asserts the selected version survives into the report. The experimental browser test reserves per-run ports and explicitly selects API mode for Worker UI and Demo mode for its separate factor prototype. A transient watchlist assertion race was fixed by waiting for the Preferences PUT response and the rerun passed.

The Data Operations CLI integration module most recently passed locally: `env TMPDIR=/dev/shm PYTHONPATH=backend/tests/market:backend/tests/center .venv/bin/python -m pytest backend/tests/acceptance/test_m21_data_operations.py -q` — 10 passed. CI's intermittent queued-state failure remains open pending diagnostic output.

Latest context/range regression: `cd apps/web && npm run build && npm run test:security-master:api && npm run test:qc:workspace && npm run test:market:service` — all passed. API date-only selection is normalized to Shanghai close (`07:00Z`) and preserved through Market, Research, Strategy and QC; Market date inputs drive version-bound bar requests. Fixture data is explicitly synthetic. Production/real-data PIT admission remains unaccepted. Vite still reports the existing main bundle >500 kB warning.
QC range context regression: the API handoff browser additionally asserts QC’s default end date equals the selected security’s PIT calendar date. Build, API security/workspace handoff, and QC browser test passed with synthetic fixtures.
Broader regression: Dashboard API, Research HTTP, experimental Worker/data HTTP and import HTTP passed. Research HTTP requires `PFRT_PYTHON=/workspace/quantstudio/.venv/bin/python` because system Python does not include the project’s `duckdb` dependency; rerun with the repository venv passed. Fixtures are synthetic.
Strategy empty-state copy was corrected and asserted in the API cross-workspace browser test; build and `npm run test:security-master:api` passed with synthetic fixtures.
The preview browser passed with a mock API. The local Raw browser acceptance remains unrun: this session does not provide the three required authorized `QS_LOCAL_TDX_*` inputs. The test’s input guard stopped before reading data.

Research factor panel is now accessible in both API Research and Strategy workspaces. npm run build, npm run test:security-master:api, PFRT_PYTHON=/workspace/quantstudio/.venv/bin/python npm run test:experimental:http, and git diff --check passed; synthetic IC still reports research_eligible=false.

Latest integration checkpoint: API Research now mounts the existing FactorResearchView alongside screening/history. npm run build, npm run test:security-master:api, and PFRT_PYTHON=/workspace/quantstudio/.venv/bin/python npm run test:experimental:http passed; factor outcomes remain explicitly synthetic and ineligible.

The factor panel loads the existing strategy declaration catalog on entry and labels factor definitions as stateless because no persisted factor catalog API exists. The UI no longer implies factor definitions are saved. Build, security-master API browser and experimental HTTP browser passed with synthetic fixtures.

Dashboard now shows existing Data Operations Worker/task/current-version quality state and handles disabled/error responses explicitly. Build, API Dashboard browser, and security-master cross-workspace browser passed using synthetic fixtures.

Strategy now exposes an authenticated independent ledger arithmetic audit for the fixed-quantity/fixed-fee synthetic model; unsupported models are labeled UNSUPPORTED. Unit plus Research API integration tests passed (16 total), including identity/version/PIT mismatch cases; Web build and cross-workspace strategy browser passed. Audit limitations explicitly exclude signal regeneration and source evidence.

The ledger audit also checks instrument, data-version and normalized PIT bindings; mismatch tests return FAIL. Targeted backend suite passed 15 tests.

Malformed persisted mark shapes are rejected by the ledger audit; the targeted audit plus Research API suite passed 16 tests.

Current branch backend regression before this iteration: `env TMPDIR=/dev/shm PYTHONPATH=backend/tests/market:backend/tests/center:backend/src .venv/bin/python -m pytest backend/tests/market backend/tests/research/test_research_api.py -q` — 48 passed, 144 FastAPI deprecation warnings. Current factor lifecycle verification: `env TMPDIR=/dev/shm PYTHONPATH=backend/tests/market:backend/tests/center:backend/src .venv/bin/python -m pytest backend/tests/acceptance/test_m22_factor_research.py backend/tests/research/test_research_api.py -q` — 19 passed; Web build, experimental HTTP browser (including save/load factor version), and security-master cross-workspace browser passed. Factor definitions remain content-addressed and schema validated; synthetic factor outcomes remain ineligible.

PR #119 is still Draft. The earlier head `d6a37b58e8d9fc069d874a46e54b6943ee1f8693` was reported by the user as CI green; the new lifecycle changes need CI on their new head. Six-workspace acceptance remains open; no readiness claim is made from bounded synthetic coverage.

## Unified UI entry and context regression (2026-12-28)

| Check | Result | Evidence / scope |
| --- | --- | --- |
| Six primary workspace navigation; mode persistence and legacy route normalization | PASS | Browser check in `test:experimental:http`; one Market entry for Local, no separate Local nav, refresh restores mode. Unsupported Local workspaces do not silently render Demo. |
| Shared Workspace Context fields and workflow propagation | PASS | `test:research:http` + `test:security-master:api`; research run context verified in API service browser fixture; Dashboard → Market → Research → Strategy → QC keeps stable instrument/version/PIT. |
| Unified Data Center API route with Worker/task, data API/QC and import preview | PASS | `test:import:http`, `test:qc:workspace`, `test:preview:browser`; synthetic backend fixtures only. Preview test selects API data mode before accessing Raw operations. |
| Research run lifecycle and persistence | PASS | `test:research:http`; HTTP backend plus synthetic fixture, configuration save, run, history/detail, replay and restart persistence. |
| Strategy/backtest lifecycle in the unified entry | PASS | `test:research:http`, `test:security-master:api`; existing engine panel and API strategy page are both reachable under Strategy; saved run, result, replay and ledger audit covered by synthetic fixtures. |
| Dashboard and Market service/API integration | PASS | `test:dashboard:api`, `test:market:service`, `test:import:http`; versioned fixtures and explicit API failure handling. No live market data validation. |
| Web typecheck/build | PASS | `npm run build`; Vite reports existing main bundle >500 kB (about 712 kB minified). |
| Authorized local Raw data | BLOCKED / not run | `test:local-raw:browser` stopped at required `QS_LOCAL_TDX_*` environment inputs; no local data read. |
| Tauri native build/runtime | BLOCKED | No host Rust/Cargo or GLib/GTK/WebKit development packages. Rootless Docker setup was stopped after storage exhaustion before package install/build. Web success is not native acceptance. |
| Current PR head CI | PENDING | Changes have not yet been committed/pushed; PR #119 remains Draft. |

Latest CI evidence: run `52216772567` for code commit `996fa374c2d777dcc0df9303fb9ae8e282af695e` — PASS on rerun, including Independent Acceptance and all browser checks. The first attempt observed a transient `queued` state in the existing `test_cancel_cannot_hide_raw_publication_after_queue_crash`; the rerun passed with no test/fixture edits. PR #119 remains Draft.

## UI closure regression and native runner follow-up (2026-12-28)

| Check | Result | Evidence / scope |
| --- | --- | --- |
| Import receipt → stable security ID → Market bars | PASS | `test:import:http`; authenticated import response, alias-based security-master lookup followed by exact `instrument_id` match, bars queried with the committed receipt version, prior version remains immutable, restart restores persisted version/preferences. Synthetic fixture only. |
| Dashboard → Market → Research → Strategy → QC context and mode changes | PASS | `test:security-master:api`; stable security, market, version, PIT and date range assertions; API→Local clears unsupported API context, Local→Demo loads explicit demo security, Demo→API revalidates via API, refresh preserves research run context. Synthetic contract fixture only. |
| Research snapshot/history refresh | PASS | `node tests/research_service_browser_test.mjs`; saved configuration, immutable run snapshot, history restore, mode/failure handling. Synthetic fixture only. |
| Worker/Data Center import and quality lifecycle | PASS | `PFRT_TEST_LOCAL_WORKER=1 npm run test:import:http`; synthetic Raw catalog, HTTP Worker task creation/execution, LocalDayUpdateHandler/DayStore publication, version/quality reads, backup and independent restore. No user-authorized data access. |
| Web typecheck/build | PASS | `npm run build`; Vite output 716.33 kB minified entry (existing bundle-size warning). |
| Tauri native compile and window startup | PENDING CI | Host has no Cargo/Rust or GLib/GTK/WebKit development packages, with 3.1 GiB free. Existing workflow now includes locked Cargo build and Xvfb visible-window launch. Must wait for CI on the pushed head; Web build does not satisfy native acceptance. |
| Authorized Local TDX dataset | BLOCKED / not accessed | Required `QS_LOCAL_TDX_*` inputs are absent. Synthetic worker fixture is clearly separate; no user files were read. |
| PR #119 | Draft | Current iteration changes have not yet been committed/pushed; current-head CI evidence is pending. |

Native CI diagnostics: runs `52226211031` and `52226932344` installed Rust, WebKitGTK and GTK dependencies, then failed in `tauri::generate_context!()` because `apps/desktop/icons/icon.png` was absent; an empty `bundle.icon` did not suppress the lookup. Added a valid icon resource and explicitly set `bundle.icon=["icons/icon.png"]`. Retry pending on a new PR head; no native build/run pass is claimed.
