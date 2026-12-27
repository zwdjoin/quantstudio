# M3 API and service mapping

Baseline `45b6930c93e1cdd6d4acae25a3e3c85f0c7abe8e`; synthetic cloud validation only.

| Domain | Web service / view | API surface | Backend owner and persistence | M3 status |
|---|---|---|---|---|
| Securities | `securityMaster.ts`, `ApiDashboardOverview`, `ResearchApiWorkbench` | `GET /api/v1/master`, `/api/v1/pool` | `market/api.py`, master candidate/model and versioned Center | API Dashboard searches version-bound master; complete market master not established |
| Market / indicators | `market.ts`, `PrototypeMarketView`; legacy `MarketChart` | `POST /api/v1/bars`, `/api/v1/indicators/evaluate`, `GET /api/v1/calendar` | market execution, Center snapshot and indicator engine | Versioned daily synthetic bars; supported periods and indicators are bounded |
| Fundamentals | `fundamentals.ts`, market detail | `POST /api/v1/query` | Center read and financial evidence services | Synthetic PIT facts only |
| Watchlist / preferences | `watchlist.ts`, Dashboard and market | `GET/PUT /api/v1/preferences` | persisted workspace preferences in backend store | Persistence exists; transitions must retain API context and version |
| Research / screening / factors | `research.ts`, `ResearchApiWorkbench`, `FactorResearchView` | `/pool`, `/screen`, `/screens`, `/research-runs` (+ replay) and factor endpoints | research execution, screening snapshots, SQLite run/ledger services | Bounded synthetic screening/replay; market-selected instrument and version now prefill API research; no claim of full research feature set |
| Strategy / backtest | `strategy.ts`, `StrategyApiWorkbench`, `DailyBacktestPanel` | `/backtest-runs` (+ replay), strategy/factor service endpoints | existing backtest engine, immutable run results and ledger reconciliation | Market → Research → Strategy now carries stable instrument/version to existing workbench; single-instrument synthetic subset; not a second front-end engine |
| Datasets / imports / versions | `dataManagement.ts`, `DataApiWorkspace`, `DataOperationsView` | `/data-center/*`, `/preview`, `/imports`, `/provider-imports`, versions/lineage | datasets Center, manifest/catalog, staged import and worker queue | Synthetic import/version and operational subsets; provider availability is separate |
| QC / evidence | `qc.ts`, `DataApiWorkspace`, `EvidenceCenterView` | `POST/GET /data-center/quality/reports`, `/data-center/calendars`, version evidence, diagnostics/evidence APIs | `quality_reports.py`, Center/calendar catalogs, evidence registry and research scope services | Synthetic Center report execution/history is wired; Strategy handoff prefills its instrument/version. Broad Raw/provider QC and independent admission remain unestablished |
| Tasks / workers | `DataOperationsView` and task API clients | `/local-day/tasks*`, provider checkpoints, `/data-center/worker` | durable task queue and managed worker processes | Existing operational APIs; each source's actual acquisition support remains explicit |

Errors are surfaced by API services and views; API failures must stay failures and must not select Demo data silently. Identifiers and timestamps must remain bound to version and as-of context. API mode is synthetic validation and does not imply production authorization.
