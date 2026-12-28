# UI Smoke Automation Acceptance

## Executable checks

| Check | Coverage | Evidence |
|---|---|---|
| Playwright Test | Six primary workspace entries; API mode 503 isolation; Local unsupported mode; recovery; narrow viewport; reload restoration; uncaught page exceptions | `apps/web/tests/ui-smoke/workspaces.spec.ts` |
| Existing synthetic HTTP/browser checks | Dashboard/security-master, market contracts, Research runs/history, QC report lifecycle, Data import/Worker, experimental data | Existing `apps/web/tests/*.mjs` scripts invoked by `quantstudio-mvp.yml` |
| Linux Tauri | Locked Rust build, Xvfb launch, visible PFRT window, minimum geometry, Alt+F4 close | `quantstudio-mvp.yml` Tauri steps |
| Level 2 business UI | 9 focused Playwright cases for Dashboard, Market, Research configuration/run and factor UI, Strategy backtest/ledger, QC report lifecycle, Data Center version/calendar directory and Dashboard→Market→Research→Strategy→QC context | `apps/web/tests/ui-business/workspaces.spec.ts`; endpoint/test-data limits are recorded in `UI_E2E_COVERAGE.md` |

All UI fixtures are synthetic and deterministic. No real Provider or TDX dataset is required. A green browser suite does not establish real financial-data correctness or Tauri runtime compatibility on a developer's machine.

## CI triggers and artifacts

The workflow runs for pull requests, `main` pushes, daily at 06:17 UTC, and manual dispatch. On failure it uploads the Playwright HTML report, failure trace and screenshot, JUnit output, and JSON diagnostics with a 21-day retention period.

## Current local execution

| Command / check | Result | Notes |
|---|---|---|
| `npm run build --prefix apps/web` | PASS | TypeScript check and Vite production bundle. Existing >500 kB chunk warning remains. |
| `CHROMIUM_EXECUTABLE=/usr/bin/chromium npm run test:ui-smoke --prefix apps/web -- --workers=1` | PASS, 12/12 | All six workspace entries, API isolation, retry, Local unsupported, narrow viewport, no uncaught exception, mode/workspace reload restoration. |
| `npm run test:preview:browser --prefix apps/web` | PASS | Synthetic preview, Raw Dataset lifecycle, storage UI. |
| `npm run test:qc:workspace --prefix apps/web` | PASS | Report run, history/detail, undetermined evidence, API failure isolation. |
| `npm run test:dashboard:api --prefix apps/web` | PASS | Versioned security search, bounded samples, watchlist and Demo-card isolation. |
| `npm run test:security-master:api --prefix apps/web` | PASS | Dashboard → Market → Research → Strategy → QC context handoff; fixture based, not live backend. |
| `PFRT_PYTHON=/tmp/quantstudio-ui-smoke-venv/bin/python npm run test:import:http --prefix apps/web` | PASS | Synthetic import, idempotent retry, persisted version and PIT bars across restart. |
| `TMPDIR=/dev/shm PFRT_PYTHON=/tmp/quantstudio-ui-smoke-venv/bin/python PFRT_TEST_LOCAL_WORKER=1 npm run test:import:http --prefix apps/web` | PASS | Worker, LocalDay publication, backup/restore and three-market raw archive; generated fixtures only. |
| `TMPDIR=/dev/shm PFRT_PYTHON=/tmp/quantstudio-ui-smoke-venv/bin/python npm run test:experimental:http --prefix apps/web` | PASS | Synthetic Experimental HTTP browser regression. |
| `PFRT_PYTHON=/tmp/quantstudio-ui-smoke-venv/bin/python npm run test:research:http --prefix apps/web` | PASS | Synthetic Research run/replay, saved configuration and persistence across API restart. |
| Local Linux Tauri build/window | NOT RUN | `cargo`/`rustc` and native GTK/WebKit development packages are unavailable in this environment. The workflow retains the locked Cargo build and Xvfb window/geometry/exit check; final evidence must come from GitHub CI. |
| First CI attempt | FAIL BEFORE TEST EXECUTION | Run `52271951761` on `410cd16549df89d56787690e3d09b351dd1fb8d1` installed `chromium` through `playwright-core`, but Playwright Test required `chromium_headless_shell`. All 12 cases failed at browser launch before any test body ran; the report/trace artifacts were uploaded. Workflow install now uses the Playwright Test CLI so its matching browser shell is installed. |
| Second CI attempt | FAIL DURING BROWSER INSTALL | Run `52272267585` on `9e9f48dc7937c186ecf552bb201846b6da1346cc` reached browser install, where Playwright 1.56.1 `--with-deps` rejected the runner's Ubuntu 26.0 package mapping before test execution. Workflow now retains the successful core browser/dependency install and separately downloads the matching `chromium-headless-shell` without the unsupported dependency-manager pass. |
| Third CI attempt | FAIL AFTER SHELL DOWNLOAD | Run `52272523131` on `b1bc75cd4ec5d38299f8186ac8dc16d1a035ae30` downloaded the headless shell, then Playwright rejected that browser target on Ubuntu 26. The runner configuration now explicitly selects `playwright-core`'s installed Chromium executable (or system Chromium locally); the workflow returns to the core install that completed successfully. |
| Fourth CI attempt | UI SMOKE PASS; TAURI EXIT CHECK FAILED | Run `52272954511` on `17d8791` passed browser installation, all 12 Playwright tests, the full backend/Level 2 suites, Web build, and Tauri Cargo build. Tauri window appeared and geometry passed, but Alt+F4 was not delivered because Xvfb had no window manager (`XGetInputFocus` warning). Workflow now starts Openbox under Xvfb, verifies the WM, activates the PFRT window, then checks window and process exit. Full post-fix CI is pending. |
| Final implementation CI | PASS | Run `52274070972`, Head `6a7742a`: Playwright 12/12, M1.2, Research/Backtest, Financial/Data, Level 2/2B, experimental/provider acceptance, Web production build, Linux Tauri locked build, Openbox/Xvfb window geometry and close/process-exit, Preview, Import/Worker, QC, Dashboard, security-master, Experimental, and Research HTTP regressions all passed. Workflow artifact upload step passed. |
| Final evidence-document Head | PASS | Run `52275418429`, Head `1af55d8d1cbd1b465b929d7b1ad016d661af7101`: same complete workflow passed after recording final acceptance evidence. |

The initial runs of import/Research/Experimental failed to start because `duckdb` was absent; installing the repository's editable backend package in `/tmp/quantstudio-ui-smoke-venv` resolved that prerequisite. The Worker/Experimental temporary-root check first hit the repository-path fence under `/tmp`; `/var/tmp` is read-only here, so reruns used authorized writable `/dev/shm` and passed. These environment failures are preserved in this record rather than counted as test assertion failures.

CI status and the corresponding commit are recorded after GitHub Actions completes.

The Level 2 cases use synthetic route fixtures. They prove UI interactions and the requests/responses the UI consumes; they do not claim those fixture writes reached the backend. Existing CI HTTP tests separately verify backend persistence and restart behavior. Factor UI storage across a real API restart remains an identified coverage gap.

## Incremental Level 2 verification on `feature/ui-business-e2e`

| Command | Result | Evidence and boundary |
|---|---|---|
| `npm run build --prefix apps/web` | PASS | TypeScript and production Vite build; the existing 717 kB minified main chunk warning remains. |
| `CHROMIUM_EXECUTABLE=/usr/bin/chromium npm run test:ui-smoke --prefix apps/web -- --workers=1` | PASS, 12/12 | All existing Level 1 cases executed; no skipped cases. |
| `CHROMIUM_EXECUTABLE=/usr/bin/chromium npm run test:ui-business --prefix apps/web -- --workers=2 --retries=0` | PASS, 9/9 | Deterministic synthetic API route fixture; results and scope are itemized in `UI_E2E_COVERAGE.md`. It is not proof of backend persistence. |
| `PFRT_PYTHON=/tmp/quantstudio-ui-smoke-venv/bin/python npm run test:import:http --prefix apps/web` | PASS | Actual isolated synthetic backend and Chromium UI; import and persistence across API/Web restart. |
| `TMPDIR=/dev/shm PFRT_PYTHON=/tmp/quantstudio-ui-smoke-venv/bin/python PFRT_TEST_LOCAL_WORKER=1 npm run test:import:http --prefix apps/web` | PASS | Actual isolated Worker/LocalDay handler, data publication, backup/restore and raw archive; generated fixtures only. |

The first local import HTTP attempt failed because a leftover Vite child occupied port 5184 and served a non-review app instance: API bars and indicator requests returned successfully, but the review-only chart probe was absent. The harness now launches the Vite executable directly and rejects an already occupied Web port before attaching. Both regular import and Worker paths passed after this correction. This failure remains recorded here as a test-harness issue, not a product API failure.

The feature branch was fast-forwarded to current `origin/main` `e47bc788918b85e6edc0c7de87ae910a7a52e264` before commit; its main CI Run `52292932727` passed. The incremental code Head `37756d74c0d45749ee9c3e4bc43b7621e59cdea4` then passed PR #125 CI Run `52296175153` in 8m33s. CI executed Level 1 Smoke, the affected Level 2 suite, full existing backend/data regressions, Web build, Linux Tauri native build, Xvfb launch and window lifecycle, and the existing HTTP/browser acceptance scripts. All steps passed. Artifacts `ui-smoke-report-52296175153` (ID `18051455230`) and `ui-business-report-52296175153` (ID `18049183692`) were uploaded and are retained until 2027-01-18.

This CI result is tied to code Head `37756d7`; if a later documentation-only commit updates this acceptance record, its own PR CI result must be checked separately. No local Tauri result is claimed; the native evidence above is from Linux CI.
