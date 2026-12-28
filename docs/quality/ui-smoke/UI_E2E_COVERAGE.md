# UI Business E2E Coverage

Level 2 extends the deterministic Playwright Test suite without duplicating the 12 Level 1 workspace/mode/layout smoke cases. Run locally with `npm run test:ui-business --prefix apps/web`.

## Coverage map

| Workspace / flow | User operation | Playwright test | API exercised | Test data and evidence | Status / boundary |
|---|---|---|---|---|---|
| Dashboard | Search a security, add it to watchlist, open Market | `Dashboard search, watchlist persistence request, and Market PIT bars use selected version` | `GET /api/v1/master`, `GET/PUT /api/v1/preferences`, `POST /api/v1/bars` | Isolated deterministic API route fixture; asserts persisted preference response and instrument/market/version/PIT in shell and bars request | Covered as UI/API contract; preference is fixture state, not server storage |
| Dashboard | Render Worker and task summary | `Dashboard operational summary exposes Worker and task state from API` | `GET /api/v1/data-operations` | Deterministic Worker/task payload; asserts visible counts and state | Covered as UI/API contract; real Worker operations are exercised by `test:import:http` in CI |
| Cross-workspace | Carry selected security through Market, Research, Strategy and QC | `Dashboard → Market → Research → Strategy → QC keeps the selected PIT context` | Master, bars, screens, research runs, backtests, ledger audit, quality reports | One deterministic synthetic API fixture; asserts instrument, version, PIT and linked run IDs through all five pages | Covered as UI/API contract; fixture writes are not backend persistence evidence |
| Market | Search/select security and request bars for adjusted date range | `Market date-range update sends selected instrument, version and PIT to API` | `GET /api/v1/master`, `POST /api/v1/bars`, `GET /api/v1/calendar`, indicator service | Deterministic versioned bars; asserts request carries instrument, version, date and PIT | Covered as UI/API contract; synthetic backend bars and import/restart are separately checked in CI |
| Research | Execute filter, save configuration, create run and retain its reference | `Research screen configuration and run history round-trip through API responses` | `GET/POST /api/v1/screens`, `GET/POST /api/v1/research-runs` | Deterministic version/PIT and result fixture; asserts POST bodies and refreshed UI state | Covered as UI/API contract; actual backend Research persistence/restart is checked by `test:research:http` in CI |
| Research | Define, save and reload factor | `Factor definition is validated, saved, and loaded from the API catalog` | `POST /api/v1/factor-research/evaluate`, `GET/POST /api/v1/factor-research/factors` | Deterministic content-addressed factor fixture; asserts API catalog reload and version UI | UI flow covered; fixture does not prove backend database persistence. Backend FactorCatalog CAS tests run in the acceptance suite; end-to-end restart persistence of this exact UI action remains open |
| Strategy | Submit backtest and request independent ledger audit | `Strategy backtest result and ledger audit preserve data and instrument context` | `GET/POST /api/v1/backtest-runs`, `GET /api/v1/backtest-runs/{id}/ledger-audit` | Synthetic result fixture; asserts request version/instrument and displayed result/audit | Covered as UI/API contract; real backtest and ledger backend regressions are separately run in CI |
| QC | Run report, then open its history/detail | `QC report run appears in history and opens the persisted detail response` | `GET /api/v1/versions`, `GET /api/v1/data-center/calendars`, `POST/GET /api/v1/data-center/quality/reports` | Synthetic Center QC fixture; asserts version/PIT/instrument submission and report detail | Center QC UI path covered; does not represent LocalDay Raw or Provider Raw QC |
| Data Center | Load version and calendar directory | `Data Center loads version and calendar directory through its API service` | `GET /api/v1/versions`, `GET /api/v1/data-center/calendars` | Deterministic synthetic Center version/calendar fixtures | Covered as UI/API contract; real import/Worker/version operations remain in CI HTTP tests |
| Data Center (real synthetic backend) | Preview/import a synthetic source; run Worker jobs; inspect published version, QC and lineage; backup/restore | `apps/web/tests/import_http_browser_test.mjs` Worker branch (`PFRT_TEST_LOCAL_WORKER=1`) | Authenticated Data Center, Raw, task, Worker, version, quality and lineage APIs | Isolated temporary backend/DayStore/source; test inserts generated synthetic files only, queries persisted states and cleans its temporary root | Real HTTP + browser persistence path covered in CI/local regression; no external Provider or user data |

## Cross-workspace evidence

The new cross-workspace Playwright test follows Dashboard→Market→Research→Strategy→QC and asserts `instrument_id`, `market`, `data_version`, `as_of`, the research run ID, backtest run ID and related requests. The existing `apps/web/tests/security_master_api_browser_test.mjs` also traverses this chain with an isolated fixture. The existing `apps/web/tests/research_workbench_http_test.mjs` runs the synthetic HTTP Research/Strategy APIs and checks persisted histories/results across API restart. The existing `apps/web/tests/import_http_browser_test.mjs` checks import, idempotent retry, published version and PIT bars across restart; its Worker mode exercises Data Center preview/import, real isolated Worker execution, published version, QC report and lineage, then backup/restore. This is genuine service persistence using only generated synthetic data, distinct from browser route-fixture assertions.

No test contacts TDX or an external Provider. Synthetic outcomes are not real financial-data or research-evidence validation. Center QC evidence is not reported as Raw/Provider QC coverage.

## Execution tier

| Tier | Trigger | Command / workflow behavior |
|---|---|---|
| Level 1 UI Smoke | Every PR, main push, schedule, manual | Existing `npm run test:ui-smoke --prefix apps/web` (12 cases) |
| Level 2 Business E2E | PRs touching web source, business tests/config/package files or this workflow; all main pushes, schedule, manual | `npm run test:ui-business --prefix apps/web` (9 cases) |
| Existing synthetic HTTP/API regression | Current workflow triggers | Research, Strategy/Backtest, QC, Import/Worker and related suites; see `UI_SMOKE_ACCEPTANCE.md` |
| Level 3 Native Desktop | Current workflow triggers | Locked Tauri build and Xvfb visible-window geometry/close/exit checks; not Playwright coverage |
