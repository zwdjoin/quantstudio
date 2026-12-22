# M2.3 evidence and validation report

**Working branch:** `feature/18-m2.3-evidence-closure`
**Base:** M2.2 PR #59 head `a9ac11668b2842ad4b853fb03f877d308d40b162`
**As-of:** 2026-12-22

## Evidence research

Four independent read-only MAEF research tasks returned scoped findings:

- `provider_license_research`: Tushare's reviewed ordinary service agreement is personal/non-transferable/non-commercial/personal-viewing; durable retention, derivation and redistribution are not established. Tongdaxin and Tonghuashun terms were not reviewable enough to establish data reuse rights. AKShare MIT is software-code licensing, not upstream data licensing. BaoStock and other commercial vendor rights remain pending.
- `tdx_public_spec_review`: official TDX vendor portal/download/help pages were reviewed, but no normative `.day` format or use-right specification was found. OHLC scaling/currency/precision, volume, amount, tail word, byte order for real versions and historical format changes remain unknown. Existing `<5IfII` is an internal synthetic contract only.
- `exchange_calendar_evidence`: exact SSE 2026 current-rule page, archived 2023 rule, SSE holiday notices for 2024/2025/2026 and SZSE 2026 rule PDF were captured in the shared Evidence Registry with response hashes. They establish only their written scopes and effective dates. No complete all-years or full temporary-closure calendar was established; annual SSE notices are not SZSE evidence.
- `pit_history_evidence`: Tushare's general insert window is not per-row historical `available_at`; TDX has no source timestamp/revision fields in the current project contract; exchange portals do not establish row-level PIT. Historical backfills stay non-PIT/UNKNOWN. A prospective receipt can record `ingested_at` only.

Public sources were fetched without accounts or API calls. No financial records, local files, databases, credentials or private paths were opened.

## Local tool change

The existing `pfrt.datasets.day_audit` remains the owner. Its aggregate report labels every real TDX field UNKNOWN, does not normalize values, leaves calendar gaps UNKNOWN and strict PIT disabled. It checks syntax/order and adjacent duplicate dates and provides follow-up tasks. `--output` only creates a new mode-0600 report outside the source/repository; it does not overwrite existing output. Aggregates are flagged as potentially fingerprinting and not approved for external release.

The existing audit’s structural read remains read-only, streaming, and symlink-resistant. Tests verify duplicate detection, synthetic special-open/holiday/temporary-closure schema behavior, private report creation and unchanged source bytes. They do not constitute market-calendar or real-data acceptance.

## Validation

```text
TMPDIR=/dev/shm/qs-m23-tests PYTHONPATH=backend/src python -m unittest \
  backend.tests.center.test_day_audit backend.tests.center.test_admission \
  backend.tests.center.test_standard_model backend.tests.center.test_registry
Ran 52 tests — OK (initial focused run before the Center calendar-version regression was added)

TMPDIR=/dev/shm/qs-m23-final PYTHONPATH=/tmp/qs-m23-deps:backend/src \
  python -m unittest backend.tests.center.test_day_audit \
  backend.tests.center.test_admission backend.tests.center.test_standard_model \
  backend.tests.center.test_registry backend.tests.center.test_center \
  backend.tests.market.test_day_import backend.tests.center.test_local_day_api
Ran 85 tests — OK

TMPDIR=/dev/shm/qs-m23-final PYTHONPATH=/tmp/qs-m23-deps:backend/src \
  python scripts/financial_test_driver.py /tmp/m23-financial-pinned.json
Ran 131 tests — OK (with pinned FastAPI 0.128.8, Pydantic 2.13.5 and DuckDB 1.4.2)

PYTHONPATH=backend/src python -m pfrt.datasets.admission \
  docs/architecture/data-sources/M2.2/provider-capability-matrix.json \
  --evidence-registry docs/architecture/data-sources/M2.2/EVIDENCE_REGISTRY.json
14 results — all NOT_ADMITTED

python -m json.tool Evidence Registry / Capability Matrix — passed
git diff --check — passed (after edits)
```

The new synthetic Center calendar revision regression publishes a revised calendar as a separate Center version and verifies that the old version still returns the old calendar and bars while the new version reflects the closure. This tests existing Center snapshot/version behavior; it does not claim a dedicated calendar-revision service.

PR #59's GitHub Actions run `51071855905` passed all its M2.2 baseline checks. This is not CI evidence for the M2.3 head. The M2.3 PR must run the target repository's checks after push.

## Adapter gate and missing local execution

**First A-share daily Adapter: `NOT_ADMITTED`.** Provider use rights do not cover all required storage/derivation/display/backup uses, TDX real fields are unverified, the full historical calendar is not available, and historical row-level PIT/revision evidence is absent. No fields are conditionally admitted under the present selected-source state.

The user authorized read-only validation on a local Mac. This task runtime is Linux and does not expose that Mac directory. No attempt was made to inspect, copy, mount, upload or remotely access it. Consequently, no real TDX field was verified against the local source, and no local audit report was generated. The public repo contains only synthetic test data and report schema behavior.

Formal GitHub Reviews for PRs #58 and #59 were rechecked and are empty as of this report. Their open state is not an approval or merge. The independent MAEF review of exact HEAD `dfcf16e89fb3895ee2de271a1ef1634beb2d53e3` found no code blocker and confirmed the synthetic historical calendar-version gap is addressed. It identified and corrected a documentation-only test module path typo; the corrected focused command ran 85 tests successfully. The review also confirms local Mac cross-check remains unavailable in this Linux runtime, so M2.3 evidence closure is partial.
