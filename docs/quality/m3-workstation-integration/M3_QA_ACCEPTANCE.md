# M3 QA and acceptance ledger

This ledger distinguishes code checks from formal requirement acceptance. Only synthetic, `project-test-only` data may be used in cloud.

| Area | Required evidence | Current state |
|---|---|---|
| Audit / traceability | Six-workspace call-chain inventory and API mapping | Completed in this branch |
| Web | TypeScript/Vite build, targeted component or service checks, existing HTTP browser regression for touched workflows | Build passed; market service/API master routing and research real HTTP browser passed; workspace shell/geometry, data status/retry, market chart/indicator, mode matrix, visual target, watchlist/fundamentals and strategy service checks passed. |
| Backend/API | Existing relevant unit/integration suites and contract/browser regression | Market suite passed 32/32; research API real HTTP browser passed. Backend suite coverage passed in two environment-corrected runs: 651 passed plus 71 subtests (all except trusted-time module under `/dev/shm`) and trusted-time module 12 passed under approved executable `/var/tmp`. No backend failures remain in these runs. |
| Business closures | Search/detail, bars/indicators, watchlist persistence, fundamentals, research/screening/run replay, backtest/ledger, QC evidence, import/version/worker/error flows | Existing code and historical evidence cover bounded subsets; current-branch M3 end-to-end not accepted |
| Data trust | Explicit source, license, quality, version, as-of and failure state; no Demo fallback after API failure | Must be checked per workflow |
| Tauri | Rust build and runtime smoke check | Rust/Cargo 1.101 installed in workspace; `cargo check --locked` blocked because GLib/GTK/WebKit development libraries are absent and the environment has no sudo; desktop OS acceptance still requires native hosts |
| Security / permissions | Loopback authentication, authorization, safe local file boundary, logging and provider/license gates | Existing controls must be preserved; no broad security re-acceptance claimed |
| PR / CI | Pushed branch, formal review, required CI and protected merge state | Not yet created or verified |

For each new run, record exact command, exit status, environment, fixture scope and result here. Do not reuse historical PASS as current branch evidence. A synthetic pass does not accept real-data, complete PIT, Standard, production, macOS or Windows requirements.
