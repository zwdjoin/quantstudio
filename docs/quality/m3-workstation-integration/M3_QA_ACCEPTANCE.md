# M3 QA and acceptance ledger

This ledger distinguishes code checks from formal requirement acceptance. Only synthetic, `project-test-only` data may be used in cloud.

| Area | Required evidence | Current state |
|---|---|---|
| Audit / traceability | Six-workspace call-chain inventory and API mapping | Completed in this branch |
| Web | TypeScript/Vite build, targeted component or service checks, existing HTTP browser regression for touched workflows | Close-out implementation commit `f8db4d876f601ac56b20d7e13deac2ca33a6d27a` passed CI run `52256140714`, including Web/API/browser coverage. Synthetic fixtures only; see the final checkpoint below for exact commands and viewport limits. |
| Backend/API | Existing relevant unit/integration suites and contract/browser regression | Market suite passed 32/32; current synthetic Research/API and Data Center/Worker HTTP browser suites passed, including backtest replay/ledger and import/backup/restore; targeted QC API contract passed. Backend suite coverage passed in two environment-corrected runs: 651 passed plus 71 subtests (all except trusted-time module under `/dev/shm`) and trusted-time module 12 passed under approved executable `/var/tmp`. No backend failures remain in those full-suite runs. |
| Business closures | Search/detail, bars/indicators, watchlist persistence, fundamentals, research/screening/run replay, backtest/ledger, QC evidence, import/version/worker/error flows | API Dashboard master search, bounded daily bars, sample breadth and watchlist write are verified; Market → Research → Strategy → QC preserves stable instrument ID/version, and a screening-row handoff now reloads that exact context. API Factor definition and append-only strategy catalog save/version read are wired into Strategy; synthetic factor analysis remains explicitly ineligible. The API backtest UI derives interval return and maximum drawdown from the existing engine equity curve only when every valuation is known. Current synthetic Research HTTP regression covers screening, existing backtest engine, replay and persisted ledger. QC Center report run/history/detail and failure path are verified. Data import/worker and research have bounded tests. Broader Raw/provider QC and full M3 closure remain unaccepted. |
| Data trust | Explicit source, license, quality, version, as-of and failure state; no Demo fallback after API failure | Bounded synthetic flows show explicit source/version/PIT and API error isolation; Raw lineage preserves `pit_eligible=false`. Real provider data, authorized local TDX, and production admission are not accepted. |
| Tauri | Rust build and runtime smoke check | Current development container has no `rustc`/`cargo`; `pkg-config` cannot find GLib 2, GTK3 or WebKitGTK 4.1. Linux CI run `52256140714` built the native shell and passed Xvfb visible-window startup/liveness. This does not claim local-host or macOS/Windows acceptance. |
| Security / permissions | Loopback authentication, authorization, safe local file boundary, logging and provider/license gates | Existing controls must be preserved; no broad security re-acceptance claimed |
| PR / CI | Pushed branch, formal review, required CI and protected merge state | PR #119 is on the existing branch. Code Head `f8db4d876f601ac56b20d7e13deac2ca33a6d27a` passed run `52256140714`, including native Tauri build/start and browser/API checks; final evidence-only docs Head and its CI are recorded below. Historical transient queue-race attempts are retained; no test or assertion was weakened. |

For each new run, record exact command, exit status, environment, fixture scope and result here. Do not reuse historical PASS as current branch evidence. A synthetic pass does not accept real-data, complete PIT, Standard, production, macOS or Windows requirements.

Latest branch checks: `npm run build` passed (existing >500 kB main bundle warning); API Dashboard, QC workspace, API security-master handoff, experimental HTTP browser, data/QC contract and workspace-state matrix checks passed with synthetic fixtures. Market Service contract validates API daily bars, derived weekly/monthly OHLCV and explicit unavailable intraday behavior; the cross-workspace browser switches API Market periods. Dashboard browser coverage injects a 503 on one security's bars and confirms other samples remain, with explicit per-row failure and no Demo fallback; the UI separates master and market receipt timestamps. The security-master browser check exercises Research → Strategy context, backtest equity curve interval return/drawdown, and Strategy → QC context. The experimental browser check exercises API factor define/analyze/forward-outcome IC, strategy version save/read, Worker task/schedule UI, and Raw version lineage while preserving research and PIT ineligibility. QC browser coverage includes two calendar versions sharing one ID and asserts the selected version survives into the report. The experimental browser test reserves per-run ports and explicitly selects API mode for Worker UI and Demo mode for its separate factor prototype. A transient watchlist assertion race was fixed by waiting for the Preferences PUT response and the rerun passed.

The Data Operations CLI module's intermittent queue state was traced to its immediate post-worker state read; in CI `worker --once` returned a task ID while the subsequent read still saw `queued`. Targeted local test passed (1/1 in 1.05s), and the complete CI rerun passed without test/fixture changes.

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
| Current PR head CI | PASS on rerun | `52231569586` for `6af3d3a05dbf584bfcd31a4510b2932836da8740` passed all steps, including independent acceptance, Web, Tauri native build/window launch and browser/API workflows. First attempt had the existing CLI worker queue race; no assertions were changed, targeted local test passed and full rerun passed. PR #119 remains Draft. |

Latest CI evidence: run `52216772567` for code commit `996fa374c2d777dcc0df9303fb9ae8e282af695e` — PASS on rerun, including Independent Acceptance and all browser checks. The first attempt observed a transient `queued` state in the existing `test_cancel_cannot_hide_raw_publication_after_queue_crash`; the rerun passed with no test/fixture edits. PR #119 remains Draft.

## Final UI verification checkpoint (2026-12-28)

| Check | Result | Evidence / scope |
| --- | --- | --- |
| Web build/typecheck | PASS | `cd apps/web && npm run build`; TypeScript and Vite pass, existing 716.40 kB minified-entry warning remains. |
| Workspace state and content layout | PASS | `node tests/workspace_state_matrix_test.mjs` at 1440×900 and 1920×1080; `node tests/shell_geometry_test.mjs` at 1440×900, 1672×941 and 1920×1080; `node tests/visual_target_test.mjs` verifies Dashboard watchlist last row and Strategy risk form visibility. |
| Narrow viewport and zoom geometry | PASS, bounded | Browser probe at 800×600, 1024×768, 1280×720 and 1440×900; 125%/150% CSS zoom simulation at 1440×900 and 1280×720. No horizontal document overflow in the shell probe. Not a full six-workspace workflow test at every size or a native DPI test. |
| Six-workspace identity/PIT and mode handoff | PASS, synthetic fixture | `npm run test:security-master:api`; validates Dashboard → Market → Research → Strategy → QC, stable instrument/version/as-of/date range, refresh, watchlist persistence, API errors, and API/Local/Demo transitions. Not live market data. |
| Historical PR Head CI | PASS (historical) | `52234306482` for `d2a20e97ab2245d837dea228149fbeef3f2c8192`; includes Web build, independent acceptance, synthetic backend/API/browser checks, Linux Tauri native build and Xvfb window startup/liveness. Superseded by the close-out evidence below. |
| Development-container Tauri | BLOCKED locally | No `rustc`/`cargo`; GLib 2, GTK3 and WebKitGTK 4.1 pkg-config development metadata missing. |
| Linux CI Tauri | PASS | Current-head CI built the native shell and launched a visible window under Xvfb with liveness check. This is separate from local-container status and does not establish macOS/Windows acceptance. |
| Real financial-data acceptance | NOT RUN / BLOCKED on authorized inputs | No authorized local TDX inputs were provided. No local/vendor data was accessed; synthetic fixtures remain explicitly synthetic. |
| PR state | Open / Draft | PR #119 remains on the existing branch. Broader M3/real-data acceptance stays open. |

No new UI defect was reproduced in the final pass. The checks above do not claim that every M3 requirement or real-data gate is accepted.

## UI closure regression and native runner follow-up (2026-12-28)

| Check | Result | Evidence / scope |
| --- | --- | --- |
| Import receipt → stable security ID → Market bars | PASS | `test:import:http`; authenticated import response, alias-based security-master lookup followed by exact `instrument_id` match, bars queried with the committed receipt version, prior version remains immutable, restart restores persisted version/preferences. Synthetic fixture only. |
| Dashboard → Market → Research → Strategy → QC context and mode changes | PASS | `test:security-master:api`; stable security, market, version, PIT and date range assertions; API→Local clears unsupported API context, Local→Demo loads explicit demo security, Demo→API revalidates via API, refresh preserves research run context. Synthetic contract fixture only. |
| Research snapshot/history refresh | PASS | `node tests/research_service_browser_test.mjs`; saved configuration, immutable run snapshot, history restore, mode/failure handling. Synthetic fixture only. |
| Worker/Data Center import and quality lifecycle | PASS | `PFRT_TEST_LOCAL_WORKER=1 npm run test:import:http`; synthetic Raw catalog, HTTP Worker task creation/execution, LocalDayUpdateHandler/DayStore publication, version/quality reads, backup and independent restore. No user-authorized data access. |
| Web typecheck/build | PASS | `npm run build`; Vite output 716.33 kB minified entry (existing bundle-size warning). |
| Tauri native compile and window startup | PASS | CI run `52227615652` on `7b0d21f756a515d89bc83db2ae646577e76b6369`: locked Cargo build passed; Xvfb found a visible PFRT window that remained alive for the check. |
| Authorized Local TDX dataset | BLOCKED / not accessed | Required `QS_LOCAL_TDX_*` inputs are absent. Synthetic worker fixture is clearly separate; no user files were read. |
| PR #119 | Draft | Latest head `6af3d3a05dbf584bfcd31a4510b2932836da8740` is pushed. CI run `52231569586` passed on rerun with independent acceptance, Web, Tauri native build/window startup, import/restart, QC, Dashboard, security-master/PIT, Worker/Data Center, Experimental HTTP and Research workbench checks. |

Native CI diagnostics: runs `52226211031` and `52226932344` installed Rust, WebKitGTK and GTK dependencies, then failed in `tauri::generate_context!()` because `apps/desktop/icons/icon.png` was absent; an empty `bundle.icon` did not suppress the lookup. Added a valid icon resource and explicitly set `bundle.icon=["icons/icon.png"]`. Runs `52227615652` and `52229523102` confirmed Cargo build and Xvfb startup pass. After correcting Strategy→QC PIT handoff, run `52231569586` on `6af3d3a05dbf584bfcd31a4510b2932836da8740` passed every workflow step, including Tauri, Research, mode/context, Worker, Data Center and independent acceptance. Its first attempt had the existing CLI worker queue race; an unmodified full rerun passed. PR #119 remains Draft.

## UI/API contract review (2026-12-28)

| Check | Result | Evidence / scope |
|---|---|---|
| Core API contract regression | PASS | 52 backend tests across `test_api.py`, `test_research_api.py`, `test_local_day_api.py`, factor acceptance and backtest ledger audit. Existing FastAPI deprecation warnings remain. |
| Data Center provider-version failure isolation | PASS | `test:import:http` injects a 503 for `/api/v1/data-center/provider-versions`; UI shows an error, not empty success, and retry is exercised. |
| Data Center Worker/import closure | PASS | `TMPDIR=/dev/shm PFRT_TEST_LOCAL_WORKER=1 PFRT_PYTHON=... npm run test:import:http`; generated/synthetic Worker, version, quality, backup and restore fixture. |
| Research/QC/cross-workspace UI | PASS | Research HTTP (serial), QC workspace, security-master Dashboard→Market→Research→Strategy→QC synthetic browser checks. |
| Experimental HTTP | PASS | `TMPDIR=/dev/shm` serial run passed. Initial default `/tmp` fixture attempts were rejected by repository-path fence; no fence was changed. |
| Six-workspace completeness | PARTIAL, bounded | 38 capability rows: 28 integrated within stated bounds, 7 partial, 2 missing capability/route, 1 blocked on authorized real-data evidence. See traceability document for row-level status and limits. |
| Provider Raw QC | NOT IMPLEMENTED | No broad Provider-specific QC report route/UI was found. Center QC and LocalDay Raw `LOCAL_QUALITY` do not establish Provider QC. |
| Historical implementation Head CI | PASS (historical) | Run `52246159377` passed for `8012102acb65e5930d26d9ad69ebcb657f8fea47`: backend and independent acceptance, Web build, Linux Tauri native build/Xvfb window, and all HTTP browser checks. Superseded by the close-out evidence below. |
| PR | Open / Draft | Existing PR #119; no branch or PR created. |

Detailed commands and response/error outcome coverage are recorded in `M3_API_CONTRACT_TESTS.md`. No authorized real TDX/Provider dataset was present or accessed. Development-container and CI Tauri results remain separately documented in the preceding checkpoints.

## 38-capability close-out regression (2026-12-28)

| Check | Result | Evidence / scope |
|---|---|---|
| Capability state | 28 integrated / 7 partial / 2 not implemented / 1 external blocked | All 38 rows remain in traceability. Seven partial rows document existing UI behavior and backend/data root cause; the two absent routes are full-market index/news and Provider-specific broad Raw QC. One external gate is authorized real-data research eligibility. |
| Data Operations error and retry | PASS | `test:experimental:http` injects a 503; stale task/Worker snapshot is cleared, error is visible, and retry reloads the existing API response. |
| Data Center catalog failure recovery | PASS | Worker import HTTP browser check injects overview 503; stale catalog/source/version data is removed and explicit refresh recovers. Provider Raw version 503 remains distinctly tested. |
| Data Center full supported UI operations | PASS, synthetic fixture | `TMPDIR=/dev/shm PFRT_TEST_LOCAL_WORKER=1 ... npm run test:import:http`: provider preview/import, Worker, LocalDay source pause/resume, quality, incremental version publication, version activation, lineage, backup/restore and storage health. Generated fixtures only. |
| Strategy results and ledger | PASS, synthetic | Cross-workspace security-master browser and Research HTTP cover engine submission, persisted result, replay, return/drawdown/fills, ledger audit and strategy→QC binding. |
| Web build/typecheck | PASS | `npm run build` after UI changes; TypeScript/Vite pass, existing large-entry chunk warning remains. |
| Close-out implementation CI | PASS | `f8db4d876f601ac56b20d7e13deac2ca33a6d27a`, run `52256140714`: full CI including Web, HTTP browser workflows, backend checks, Linux Tauri native build and Xvfb window startup. |
| Final evidence-only docs Head CI | PENDING | Documentation-only updates follow the passing application commit above; record the exact final Head and its own current CI result after push. |
| PR state | Open / Draft | Existing PR #119 only. |

The seven partial rows are limited by absent broader backend products or synthetic/authorized-data scope, not by a known unhandled UI action: full-market indexes/news, broader fact products, minute bars, expanded indicator language, real-data IC outcomes, durable authorized evidence scope and Dashboard's deeper live-source health. No real source was accessed, and no Provider Raw result is inferred from Center QC.

## Main synchronization and pre-merge acceptance (2026-12-28)

| Check | Result | Evidence / scope |
|---|---|---|
| Main synchronization | MERGED LOCALLY, NO CONFLICTS | PR base `main` at `4d252f2ed2fb32b4336da17476fb13d7361102f1`; merge commit has parents PR Head `83bf1574442174553bda64d82ff41e9f5dec8911` and main. The workflow, market API, data-operations route and M21 acceptance test auto-merged. Main Provider Management, TDX Scan, Scan Plans and tests were retained. |
| Backend M1.2 regression | PASS | `scripts/m12_tests.py`: 32 tests. |
| Backend acceptance/provider management | PASS | `pytest backend/tests/acceptance backend/tests/center/test_provider_management.py backend/tests/center/test_provider_management_api.py`: 180 passed, 11 subtests passed. |
| Financial/data regression | PASS | `scripts/financial_test_driver.py`: 396 tests passed when run with the user-authorized `/var/tmp` temp path for the trusted-time/OpenSSL fixture. Report `complete=false` and `external_release_allowed=false` are expected for synthetic evidence and do not indicate a test failure. |
| Level 2 / Level 2B | PASS | Level 2 unittest discovery: 12 tests; `pytest backend/tests/level2b backend/tests/test_cloud_validation_partitions.py`: 31 passed. |
| Web build | PASS | `npm run build --prefix apps/web`; TypeScript/Vite pass, existing large-entry warning remains. |
| Browser UI regression | PASS | Preview, import/Worker/restart, QC, Dashboard, security-master context, Experimental HTTP and Research HTTP tests passed with synthetic fixtures. |
| Linux Tauri | PENDING POST-SYNC CI | Local container lacks Cargo and GLib/GTK/WebKitGTK development packages. Do not infer native acceptance from Web build. |
| Main-synchronized implementation Head CI | PASS | Head `8809aab97c642d1c28621e9e1af2a96728ab1c19`, run `52263263210`: all backend, Level 2/2B, independent acceptance/provider, Web, browser/API and Linux Tauri/Xvfb steps passed. |
| Final evidence-only docs Head CI | PENDING | This follow-up records the successful implementation CI above; its own current-Head CI must pass before PR is made Ready or merged. |
| PR merge / main CI | NOT RUN | Keep PR #119 Draft until its post-sync Head checks pass; then use merge commit and verify the resulting main SHA and main CI. |

An attempted monolithic `pytest backend/tests -q` invocation was interrupted during collection/execution; it is not recorded as passing. CI-aligned groups listed above passed, and final GitHub CI remains the merge gate.
