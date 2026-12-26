# Historical Data Trust & PIT Certification — Acceptance 0.6

## Baseline and scope

Baseline: main commit `010d3639ee3d5f87da614017d7ae9818511f747e` (PR #96). Research instrument: sh600000. Existing public local audit evidence covers 6,452 original records and their Raw/experimental lineage for the specific archived versions described in `LOCAL-EVIDENCE-04.md` and `LOCAL-EVIDENCE-05.md`. This report does not extend those results to another instrument, source revision, market, or use license.

The reusable code contracts for timing receipts, PIT replay, calendar versioning, corporate actions, independent backtest checks and field-level admission already exist. This phase did not replace them and did not admit new real data. A complete real-data certification is **BLOCKED** by primary source/authorization and historical timing evidence.

## Final acceptance matrix

| Domain | State | Evidence / open condition |
|---|---|---|
| Data source identity | `NOT VERIFIED` | TDX product and download pages are identifiable; provenance of a complete independently licensed historical dataset for QuantStudio's lifecycle is not established. |
| Data authorization | `BLOCKED` | No provider-specific grant covering local retention, internal normalization, backup, display and research was provided. The source comparison and decision are in `SOURCE-AND-AUTHORIZATION-DECISION.md`. |
| Original file integrity | `PASS` (limited scope) | Existing audit reports a read-only structural check for the archived sh600000 source and no source mutation. Private file digest remains local. |
| Raw lineage | `PASS` (limited scope) | Existing audit: 6,452 source-to-Raw and 6,452 Raw-to-experimental records, zero row differences for the recorded versions. This is lineage, not semantics or authorization. |
| TDX binary layout and fields | `UNKNOWN` | No normative official DAY field/format document was found. Third-party parser descriptions and official formula/API units do not establish binary storage semantics. |
| Price, volume and turnover units | `FAIL` / `UNKNOWN` | Price scale is a candidate inference. Volume comparison is 6/8 on a search-index excerpt; turnover is 4/8 and one residual remains after the extra float32 diagnostic. Reference itself is not a qualifying raw historical file. |
| Independent licensed daily data | `NOT VERIFIED` | No qualifying archived dataset was acquired. The eight public index display excerpts are not used as an independent-source PASS. |
| Adjustment basis and factors | `NOT VERIFIED` | Existing sample path is raw-price hypothesis; there is no complete, sourced factor history and no verified all-period corporate-action adjustment. |
| Exchange calendar | `NOT VERIFIED` | Existing synthetic/versioned calendar contracts are reusable. Official rules/notices cover only their published scopes; no complete effective-dated SSE/SZSE/BSE history and revisions were established. |
| Security lifecycle / historical identity | `NOT VERIFIED` | No complete licensed historical listing, delisting, suspension/resumption and alias timeline was acquired for the target period. |
| Corporate actions | `NOT VERIFIED` | Existing event model and factor calculations are research-only. No complete source-covered event/revision history for sh600000 was acquired. |
| Historical availability and revision chain | `NOT VERIFIED` | Existing local imports record local ingestion, not vendor first-publication. There is no historical `published_at`/`received_at`/`revised_at` chain for the TDX records. |
| Strict PIT | `BLOCKED` | Existing timing receipt and replay validators fail closed; no real source receipts or independently verified archived attestations satisfy them. |
| Independent real backtest | `BLOCKED` | Existing independent backtest tests use synthetic fixtures. Real data cannot be used to claim a verified backtest before the data, calendar, actions and PIT gates pass. |
| Standard data | `BLOCKED` | Existing admission decisions require independent raw, format, semantics, source, authorization, calendar, action, availability and PIT dimensions. No release is enabled. |
| CI pre-merge process | `BLOCKED` | Added helper checks every current PR check, expected PR workflow, stable head SHA and exact-SHA merge request. Synthetic tests pass, but branch protection does not require CI and the process helper cannot enforce itself for every actor. |
| PR CI and main CI | `PASS` | PR #96 CI and post-merge main CI passed for their recorded SHAs. Their successful results do not retroactively change the merge timing or create a protection rule. |

## Data-level disposition

| Level | State | What the state means here |
|---|---|---|
| `RAW` | `PASS` (scoped version only) | Exact source-to-Raw lineage was previously checked for the recorded archived version. It does not certify license, units or time availability. |
| `LOCAL_REAL_NON_PIT` | `NOT VERIFIED` | The project has an experimental version labeled for local real-data research, but this label does not prove source reuse rights or a complete use scope. Historical availability remains unknown. |
| `VERIFIED_RESEARCH` | `BLOCKED` | No licensed independent source and no verified TDX volume/turnover semantics or complete target calendar/action coverage. |
| `PIT_VERIFIED` | `BLOCKED` | No real per-row publication/receipt/revision evidence accepted by the PIT timing validator. |
| `STANDARD` | `BLOCKED` | Multiple independent admission dimensions remain unknown or blocked; no release was attempted. |

## Engineering added in this phase

- Added `scripts/acceptance/pr_merge_gate.py` as a default read-only, fail-closed preflight. Auto Merge can only be requested after all current check records pass, the expected project PR workflow is present, and the head SHA is stable across the status lookup. The request is pinned with `--match-head-commit`.
- Added synthetic GitHub CLI response tests covering pass, pending, failure, cancellation/skipping, missing checks, unrelated events, head races, invalid PR state/base, and merge command failure.
- Added an official/public data source and use-rights comparison and a one-time user decision request. No accounts were opened, keys read, endpoints called, files downloaded, terms accepted or fees incurred.
- Added a provider-scoped Tushare daily API evidence record for its documented volume label (hands) and amount label (thousand CNY). The capability matrix keeps this evidence scoped to Tushare; TDX `.day` volume and amount units remain `UNKNOWN`, and amount precision/PIT remain `UNKNOWN` for Tushare as well.
- Reused the existing PIT, admission, calendar, action and independent backtest modules. No real data was promoted and no Standard/PIT capability was opened.

## Platform limitation and PR #96 correction

PR #96 was merged 10 seconds after its workflow began, about five minutes before the workflow completed. Read-only branch protection details showed no required status checks and zero required approvals. Auto Merge follows configured required conditions; it does not wait for arbitrary pending workflows.

The new helper makes the intended CI-before-Auto-Merge process reproducible when used, without changing protection rules. It cannot enforce itself for every actor while the platform has no required CI context. Changing the platform protection/ruleset would be a separate, explicitly prohibited action in this task and was not attempted.

## Decision and next evidence required

The one decision that unlocks an official Shanghai reference is whether to pursue an SSE Info quote/contract for sh600000 daily K-line data. The public schedule lists CNY 10,000/year for standalone daily K-line data. Before purchase, the provider must confirm individual eligibility, personal local research/backtest permission, retention, transformation, backup, display and comparison rights, exact units/price basis, coverage, and whether row revisions/first availability are available. This report requests no purchase and accepts no agreement.

Until a source-specific written grant and licensed file exist, keep the current Raw/experimental version at `LOCAL_REAL_NON_PIT`. TDX DAY semantics, independent reference, full calendars, corporate actions and historical availability remain at their statuses above.

## Test evidence

`PYTHONPATH=backend/src:. .venv311/bin/python -m pytest -q backend/tests/center/test_admission.py backend/tests/acceptance/test_pr_merge_gate.py` — 36 tests and 23 subtests passed. `PYTHONPATH=backend/src:. .venv311/bin/python -m pytest -q backend/tests/acceptance backend/tests/evidence` — 52 tests and 11 subtests passed. `.venv311/bin/python scripts/financial_test_driver.py /tmp/qs-cert-financial.json` — 380 tests passed; driver reports `complete=false`, `external_release_allowed=false` as expected. `npm run build --prefix apps/web -- --mode review` — passed with an existing >500 kB chunk warning. `npm run test:preview:browser --prefix apps/web` — passed; this is a mock API/synthetic preview check, not real data validation. `git diff --check` — clean. The final GitHub PR workflow remains the full CI acceptance gate.
