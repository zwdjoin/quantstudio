# M2.2 implementation and validation report

**Snapshot date:** 2026-12-22
**Base:** `main` at `ef337b4c31cb93d49521e26eb866e5a96c331fe0`
**Working branch:** `feature/18-m2.2-provider-evidence`
**Scope:** public documentation, repository structure and deterministic synthetic fixtures only.

## Result

- Provider/authorization evidence, A-share daily field dictionary, calendar/PIT evidence and TDX candidate mapping are documented in this directory.
- The executable capability checker resolves verified claims against the Evidence Registry. Unknown evidence IDs and verified claims without valid IDs fail closed.
- Candidate TDX mapping reuses the existing `DAY` struct but emits only raw candidate values; OHLC/volume/amount standardized values stay null, units and precision stay `UNKNOWN`, and `available_at` stays null.
- All providers remain `NOT_ADMITTED` for a production A-share daily-bar Adapter. M2.2 does not implement a supplier Adapter or claim real-data acceptance.
- PR #58 was rechecked on 2026-12-22: open, non-draft, base `main`, head `4460e09e448895e38a9cba50c9d9ca9a75ff341d`, no submitted reviews or inline review threads. Its Actions result was reported as passed in PR metadata/body; it has not merged. This branch does not depend on M2.1 being merged.

## Validation executed

| Check | Result |
|---|---|
| `PYTHONPATH=backend/src:/tmp/qs-m21-deps python -m unittest backend.tests.center.test_admission backend.tests.center.test_standard_model backend.tests.center.test_registry backend.tests.market.test_day_import` | 50 passed |
| `TMPDIR=/dev/shm/qs-m22-tmp PYTHONPATH=backend/src:/tmp/qs-m21-deps python scripts/financial_test_driver.py /tmp/m22-financial.json` | 127 passed |
| Admission CLI with capability matrix and Evidence Registry | Completed; every candidate `NOT_ADMITTED` |
| JSON parsing for evidence registry, capability matrix and TDX mapping schema | Passed |
| `git diff --check` | Passed after preserving the repository CSV files unchanged |

Tests use synthetic bytes and metadata fixtures. The financial test driver's existing suite is a regression test, not a real-provider or real-market data acceptance.

## Independent review

An independent read-only review identified two issues before this report was finalized:

1. **High, fixed:** verified evidence references were checked for presence but not existence. The checker now requires nonempty string-list references and resolves verified claims against the registry at load/evaluation time. `evaluate_matrix()` requires a registry, and unresolved gate/field claims cannot produce publishable or strict-PIT fields. A tampered-ID regression test was added.
2. **Medium, fixed:** arbitrary input bytes could be labelled synthetic by the mapper. The mapper now requires an explicit caller assertion and states that byte origin is not authenticated. It still cannot distinguish synthetic bytes from real bytes; callers must only pass test fixtures, and this function does not read files or publish normalized values.

The independent reviewer re-reviewed the fixes and found no remaining blocker in the requested scope. Registry resolution proves reference integrity, not the truth, current validity, market scope or legal sufficiency of a cited source. A human must review those claims.

## Outstanding evidence and gate state

- No candidate has demonstrated all required rights (`read`, local retention, internal normalization, local display and local backup).
- TDX real binary semantics, units, precision, instrument mapping and per-record availability remain unverified.
- Complete versioned SSE/XSHE/BSE calendars, special sessions and per-record historical PIT availability remain pending.
- Tushare field labels are provider-specific and cannot be generalized to market-wide units or precise tick rules.
- This work does not contact suppliers, create accounts, buy services, access credentials, read real `.day` files, inspect databases/backups or upload financial records.

## Review/merge boundary

This report records an internal independent code review, not a GitHub approval. PR #58 still requires a maintainer review under its normal repository rules. The M2.2 PR is a separate proposal against `main`; its CI and repository review requirements apply independently.
