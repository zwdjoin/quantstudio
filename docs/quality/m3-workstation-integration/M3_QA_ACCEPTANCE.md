# M3 QA and acceptance ledger

This ledger distinguishes code checks from formal requirement acceptance. Only synthetic, `project-test-only` data may be used in cloud.

| Area | Required evidence | Current state |
|---|---|---|
| Audit / traceability | Six-workspace call-chain inventory and API mapping | Completed in this branch |
| Web | TypeScript/Vite build, targeted component or service checks, existing HTTP browser regression for touched workflows | Build passed after QC and Dashboard wiring; `npm run test:qc:workspace`, `node tests/data_qc_contract_test.mjs`, and `npm run test:dashboard:api` passed with synthetic fixtures; earlier market service/API master routing, research real HTTP browser, shell/geometry, data status/retry, market chart/indicator, mode matrix, visual target, watchlist/fundamentals and strategy service checks passed. |
| Backend/API | Existing relevant unit/integration suites and contract/browser regression | Market suite passed 32/32; current synthetic Research/API and Data Center/Worker HTTP browser suites passed, including backtest replay/ledger and import/backup/restore; targeted QC API contract passed. Backend suite coverage passed in two environment-corrected runs: 651 passed plus 71 subtests (all except trusted-time module under `/dev/shm`) and trusted-time module 12 passed under approved executable `/var/tmp`. No backend failures remain in those full-suite runs. |
| Business closures | Search/detail, bars/indicators, watchlist persistence, fundamentals, research/screening/run replay, backtest/ledger, QC evidence, import/version/worker/error flows | API Dashboard master search, bounded daily bars, sample breadth and watchlist write are verified; Market → Research → Strategy → QC preserves stable instrument ID/version; current synthetic Research HTTP regression covers screening, the existing backtest engine, replay, and persisted ledger. QC Center report run/history/detail and failure path are verified. Data import/worker and research have bounded tests. Broader Raw/provider QC and full M3 closure remain unaccepted. |
| Data trust | Explicit source, license, quality, version, as-of and failure state; no Demo fallback after API failure | Must be checked per workflow |
| Tauri | Rust build and runtime smoke check | Rust/Cargo 1.101 installed in workspace; `cargo check --locked` blocked because GLib/GTK/WebKit development libraries are absent and the environment has no sudo; desktop OS acceptance still requires native hosts |
| Security / permissions | Loopback authentication, authorization, safe local file boundary, logging and provider/license gates | Existing controls must be preserved; no broad security re-acceptance claimed |
| PR / CI | Pushed branch, formal review, required CI and protected merge state | Draft PR #119 is open; the initial CI check was running at resume. New QC workspace check was added to workflow; updated CI result is pending. |

For each new run, record exact command, exit status, environment, fixture scope and result here. Do not reuse historical PASS as current branch evidence. A synthetic pass does not accept real-data, complete PIT, Standard, production, macOS or Windows requirements.
