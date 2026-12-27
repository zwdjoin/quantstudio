# M3 workstation integration audit

Baseline: `45b6930c93e1cdd6d4acae25a3e3c85f0c7abe8e` (`origin/main`, clean at audit start). Branch: `feature/m3-unified-workstation-integration`.

Scope is the user's M3 request, reconciled with repository governance: cloud work uses synthetic, `project-test-only` data; existing admission/PIT/license gates remain authoritative. The audit is a code-path inventory, not product acceptance.

## Workspace path inventory

| Workspace | React entry and current behavior | Services/API/domain/storage | Demo and closure gaps | Existing verification |
|---|---|---|---|---|
| Dashboard | Demo mode retains the prototype overview. API mode now uses `ApiDashboardOverview`: versioned master search, up to 20 version-bound daily-bar samples, derived sample breadth, and saved API watchlist. | `securityMaster.ts` → `GET /api/v1/master`; `market.ts` → `POST /api/v1/bars` and calendar validation; `watchlist.ts` → `/api/v1/preferences`. | API snapshot is explicitly bounded and synthetic; it is not an index feed or full-market breadth. Industry heat, news, task and strategy notification APIs are not wired. | New current-branch browser test validates API snapshot requests, search, watchlist write and Demo-card isolation. |
| Market | `PrototypeMarketView`; explicit API mode uses versioned daily bars, fundamentals, master data, and watchlist; Demo mode uses `mockPrototypeAdapter`. A separate `ExperimentalMarketView` handles locally authorized TDX. API mode now links the selected security/version into API Research. | `market.ts`, `fundamentals.ts`, `securityMaster.ts`, `watchlist.ts` → `/api/v1/bars`, `/api/v1/calendar`, `/api/v1/query`, `/api/v1/master`, `/api/v1/preferences`; `market/api.py` → Center/repositories and immutable synthetic schema-v2 versions. | API has daily bars only; no persistent research-pool mutation endpoint exists. Intraday and full MA/EMA/MACD/RSI server consistency are incomplete. TDX is separate local-real non-PIT and not cloud test data. | Current API browser regression covers Dashboard selection → Market → Research with instrument ID and data version retention, plus watchlist mutation and API navigation. |
| Research | `PrototypeResearchView` runs and saves Demo screening. `ResearchApiWorkbench` is a separate API route selected by global mode; other legacy research panels cover screening, indicators and fundamentals. | `research.ts` → `/api/v1/pool`, `/api/v1/screen`, `/api/v1/screens`, `/api/v1/research-runs` and replay; backend research/screening services, SQLite snapshots and Center reads. | Main visible research workspace defaults to Demo. API research has bounded synthetic pool and screening/replay contracts; factor breadth, complete IC/diagnostics and full research project lifecycle are not established by this audit. | `research_workbench_http_test.mjs`, backend research/evidence tests and historical integration-run records. No current M3 browser run yet. |
| Strategy | `PrototypeStrategyView` is Demo-only; `StrategyApiWorkbench` exists in API mode; `DailyBacktestPanel` is a separate API backtest page. | `strategy.ts` → `/api/v1/backtest-runs` and replay; backend backtest engine, immutable run/ledger records and independent reconciliation. | Default page can simulate Demo progress. API route provides bounded single-instrument synthetic strategy/backtest slice; no complete strategy catalog/editor/versions or multi-asset production coverage. | `experimental_http_test.mjs`, backend backtest/research suites, daily-backtest evidence; historic and scope-limited. |
| QC | `PrototypeQcView` creates simulated checks in browser. API mode `DataApiWorkspace` now reads synthetic version metadata and exposes the existing calendar quality report lifecycle. | `qc.ts` → `POST/GET /api/v1/data-center/quality/reports` and `GET /api/v1/data-center/calendars`; backend `quality_reports.py`, Center, calendar catalog, and append-only SQLite report store. | Existing API runs daily quality rules against admitted synthetic Center data; it does not provide broad independent QC execution for arbitrary Raw/provider data. Reports can retain UNDETERMINED/BLOCKED states. The Demo mode remains simulated. | New current-branch API QC workspace browser regression covers execution, report history/detail, undetermined state, and API failure isolation; synthetic only. |
| Data | `PrototypeDataView` local CSV preview plus simulated import. API mode `DataApiWorkspace` lists versions; `DataOperationsView` is the substantive operational API view. | `dataManagement.ts` → `/api/v1/data-center/*`, `/api/v1/preview`, `/api/v1/imports`, `/api/v1/data-center/provider-imports`, worker/tasks; datasets Center/catalog/manifest and worker queue. | Separate paths cause hidden API capability; actual providers are not implied by Worker infrastructure. Cloud accepts synthetic fixtures only. TDX local files are local-only and keep candidate evidence gates. | `import_http_browser_test.mjs`, data operations backend suites and historical M1.2/M2.x evidence. Full source automation and all-data-source acceptance are not present. |

## Shared context, platforms, and cross-cutting findings

- Workspace UI state (tabs, selected security, mode, preferences) is partly in React state and partly in localStorage. API preferences persist a subset through `/api/v1/preferences`; immutable research/backtest snapshots live server-side. Mode and selected context can diverge, and not all transitions preserve API identity/version/as-of.
- Web and Tauri share `apps/web`; `apps/desktop` is a thin Tauri 2 shell. Rust is absent in this environment at audit time. This prevents native build verification until the project toolchain is installed; macOS/Windows-specific validation still needs those operating systems.
- Backend domains already cover market, screening, factors, research runs/replay, backtest runs/replay, evidence/QC, data operations, providers, versions, tasks/workers. The present issue is workspace wiring and incomplete domain breadth, not absence of a unified API foundation.
- API contracts are not globally identical: older workspace demo shapes and real API envelopes coexist; services individually validate important version, PIT, quality and completeness fields. Error handling is explicit in API workbenches, but Demo fallback remains a product-mode choice rather than a recovery path.
- Data records carry version/source/license/quality and time semantics in the bounded synthetic paths. TDX candidates retain source fingerprints and candidate semantics. No cloud result establishes real data licensing, complete PIT, standard admission or production market coverage.

## Existing trace anchors

This audit reuses the existing backlog and issue records; it creates no duplicate tasks.

| Workspace | Existing anchor(s) | Current acceptance boundary |
|---|---|---|
| Dashboard | `TASK-PRODUCT-0001` / `REQ-PRODUCT-0001`; `TASK-PRODUCT-0005` / `REQ-PRODUCT-0005` | `TC-PRODUCT-0001` and `TC-PRODUCT-0005` are templates, not accepted M3 closures |
| Market | `TASK-PRODUCT-0004`; `TASK-IND-0015`; `TASK-SCREEN-0002` | bounded daily synthetic bars, limited indicator AST and synthetic watchlist persistence only |
| Research | `TASK-RESEARCH-0004`; `TASK-SCREEN-0001` | `TC-RESEARCH-0004` and `TC-SCREEN-0001` record bounded synthetic slices; parent requirements remain open |
| Strategy | `TASK-BACKTEST-0001` | `TC-BACKTEST-0001` covers a fixed-cost, next-open, single-instrument synthetic slice |
| QC | `TASK-QUALITY-0056`, `TASK-QUALITY-0057`, `TASK-DATA-0128` | existing records are broader than the current API evidence-read subset; no formal M3 QC acceptance |
| Data | Issue `#15`; `TASK-UI-0004`; `TASK-DATA-0033`, `TASK-DATA-0044` | synthetic import/version and worker operational subsets; source automation and data-source authorization remain separate |

Issue `#17` (providers) and `#18` (research) remain relevant shared constraints. Existing formal acceptance templates are not changed to PASS by this integration work.

## Priority findings

1. **P1 integration defect (fixed in this branch):** the global market navigation callback unconditionally opened the Demo adapter even with API mode selected. It now queries the versioned API security master, surfaces empty/error results, never falls back to Demo, and labels API mode as synthetic validation. Browser regression covers the transition.
2. **P1 integration gap:** three primary workspaces expose simulation flows by default while API-backed counterparts require a separate mode/route. This obscures the actual business path and makes cross-workspace mode consistency hard to audit.
3. **P1 scope gap:** Dashboard overview/activity, broader QC execution across Raw/provider data, research breadth and strategy catalog/version workflows have no demonstrated complete real API closure in current code. The existing synthetic Center QC report API is now wired into the API QC workspace; this is a bounded slice, not broad QC acceptance.
4. **P2 platform gap:** Tauri packaging/runtime lifecycle and macOS/Windows user acceptance are not proven by a Linux Web build.

The first implementation checkpoint fixed the reproducible market-mode routing defect. The next checkpoint wires the existing synthetic Center quality report lifecycle into the API QC workspace and verifies it. Wider missing domain capabilities remain open and will be tackled only where existing requirements and APIs provide a safe, testable bounded slice.
