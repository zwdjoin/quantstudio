# M3 UI/API contract test evidence

This file records existing and newly executed tests; it does not imply that every API route has an individual browser test. Route schemas and behavior are source-reviewed in [M3_API_CONTRACTS.md](M3_API_CONTRACTS.md). Capability-level UI traceability is in [M3_UI_API_TRACEABILITY.md](M3_UI_API_TRACEABILITY.md).

## Executed in this review

| Command | Result | Evidence and limits |
|---|---|---|
| `cd apps/web && npm run build` | PASS | TypeScript and Vite build. Existing large-entry-chunk warning only. |
| `PFRT_PYTHON=/workspace/quantstudio/.venv/bin/python npm run test:import:http` | PASS | Synthetic import HTTP and browser workflow; injected `GET /data-center/provider-versions` 503 is rendered as an error (not successful empty catalog), retry is exercised, and a subsequent disabled-store response is displayed explicitly. |
| `TMPDIR=/dev/shm PFRT_TEST_LOCAL_WORKER=1 PFRT_PYTHON=/workspace/quantstudio/.venv/bin/python npm run test:import:http` | PASS | Generated fixture only: Data Center overview 503 clears stale catalog state and recovers on retry; configured source is paused/re-enabled through settings; provider preview/import runs through the Worker; LocalDay increment publishes a second version and UI activation succeeds; quality, backup and restore are exercised. `/dev/shm` is needed because repository-path safety rejects this sandbox's `/tmp` fixture path; no safety check was changed. |
| `TMPDIR=/dev/shm PYTHONPATH=backend/src:backend/tests/market:backend/tests/center .venv/bin/python -m pytest backend/tests/market/test_api.py backend/tests/research/test_research_api.py backend/tests/center/test_local_day_api.py backend/tests/acceptance/test_m22_factor_research.py backend/tests/market/test_backtest_ledger_audit.py -q` | PASS, 52 passed | Core API/auth/schema/domain responses, research/factor/strategy/backtest and ledger, Center QC and LocalDay API test modules. Existing FastAPI deprecation warnings remain. |
| `PFRT_PYTHON=/workspace/quantstudio/.venv/bin/python npm run test:qc:workspace` | PASS | Synthetic browser fixture: Center report execution, history/detail, undetermined evidence and failure isolation. |
| `PFRT_PYTHON=/workspace/quantstudio/.venv/bin/python npm run test:security-master:api` | PASS | Synthetic browser contract fixture: Dashboard → Market → Research → Strategy → QC, stable security/version/PIT/date context, watchlist persistence, API error isolation, refresh and mode switching. Not live-market validation. |
| `TMPDIR=/dev/shm PFRT_PYTHON=/workspace/quantstudio/.venv/bin/python npm run test:experimental:http` | PASS | Experimental workflow plus injected `GET /api/v1/data-operations` 503; Data Operations removes the stale status snapshot and the explicit retry loads the service. Synthetic fixture; not live-provider validation. |
| `PFRT_PYTHON=/workspace/quantstudio/.venv/bin/python npm run test:research:http` | PASS (serial rerun) | Research pool/screen/formula/run/replay over HTTP, Research UI save/snapshot and persistence across API restart. An earlier concurrent run hit connection refusal during reload; serial rerun passed. |
| `TMPDIR=/dev/shm PFRT_PYTHON=/workspace/quantstudio/.venv/bin/python npm run test:experimental:http` | PASS | Generated experimental fixture: Local mode, research BLOCKED behavior, snapshots, evidence, Raw lineage, operations task and mode/context UI checks. Initial attempts with default `/tmp` failed at fixture startup due this environment's repository-path fence; rerun with `/dev/shm` passed. |

No tests were deleted or weakened. Generated fixtures are synthetic even where the fixture exercises authorization-shaped workflows; they are not real financial-data evidence.

## Contract outcome coverage

| Outcome | Where verified |
|---|---|
| Successful responses and persisted reads | `test_api.py`, `test_research_api.py`, `test_local_day_api.py`, factor acceptance, Research HTTP, QC workspace, import HTTP and Worker variant. |
| Invalid request/schema/domain parameters | Core API and Research API tests; factor/backtest acceptance tests. FastAPI model errors use `{detail:[...]}`; domain validation commonly uses `{code}` with 422. |
| Missing/invalid authentication and local boundary behavior | Core API tests and browser HTTP checks; missing auth is 401 `{code:AUTH_REQUIRED}`. Host/origin restrictions are enforced by the common API boundary. |
| Missing resource/version and data gaps | Route tests cover absent versions/resources and empty historical results; empty bars are a successful empty response and are not synthesized. |
| Version conflicts | Preference/import/formula/screen/factor/strategy head conflict tests in API/domain suites; conflict envelope is 409 `{code:...}`. |
| Failed async tasks and controls | Data Operations and LocalDay Worker suites exercise durable task states, error reporting and control paths. A task failure is an HTTP-successful task representation with failed state/error details, not a fabricated result. |
| UI transport failure and retry | Import HTTP browser test injects provider-version 503 and verifies visible error plus retry; API failure is not silently converted to Demo or a successful empty collection. |

## Coverage not claimed

- There is no Provider-specific broad Raw QC report route/UI contract in the current surface. Center QC reports and LocalDay Raw `LOCAL_QUALITY` are separate capabilities; provider `/check` is an access/connection check.
- Real Provider data, actual TDX authorization, real-data PIT qualification and live financial-data research have not been verified. No external/user dataset was read.
- Not every optional Experimental or Data Operations route has a dedicated UI E2E assertion. Their request/response models and route implementation are described in the contract inventory; route-backed does not mean independently browser-verified.
- The `experimental_http` and Research HTTP scripts should be run serially here: their temporary API/Vite subprocesses can interfere under concurrent startup. `experimental_http` also needs `TMPDIR=/dev/shm` in this sandbox because the repository path fence rejects the default `/tmp` test root.

## Final revision evidence

- The previous review checkpoint was implementation commit `8012102acb65e5930d26d9ad69ebcb657f8fea47`, CI `52246159377` PASS. The current close-out includes additional Data Operations error recovery, Raw version activation and LocalDay source-setting regression evidence; final commit and CI are recorded in the latest progress/QA checkpoint after push.
