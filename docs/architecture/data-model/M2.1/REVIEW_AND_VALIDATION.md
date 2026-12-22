# M2.1 implementation review and validation

## Scope delivered

This increment adds an evidence registry and narrow contracts for:

- Published regular session facts for SSE, SZSE, NYSE, and HKEX session types, with explicit limitations on calendars and exact HKEX minute schedules.
- DST-aware conversion from local wall times, including DST gaps, folds, and explicitly flagged overnight intervals; resolved sessions adapt to the existing M2 `TradingSession` contract.
- Evidence- and market/asset/field-scoped unit conversions with effective dates, explicit currency identity, finite Decimal inputs, and deterministic rounding. Cross-currency conversion is rejected because no sourced FX rule exists.
- Corporate action date retention and PIT revision selection using the existing M2 model; no cross-market ordering is asserted without a scoped rule.
- M2 CorporateAction now distinguishes announcement, event, availability and revision times; ratio semantics are typed for rights, bonus/capitalization and split/consolidation, and rights subscription price is explicit.
- An explicitly internal `synthetic-terp-v1` factor for synthetic cash dividend, rights, bonus, capitalization, split and reverse split cases. Raw, forward-to-basis and backward-to-origin views have explicit direction, basis date, precision and rounding; PIT source/revision choice returns lineage.

All arithmetic examples are synthetic. No vendor adapter, real dataset, database migration, or production adjustment rule is added. The implementation now supplies reproducible cash, rights, bonus, capitalization, split, reverse-split, and composite-event arithmetic under an explicitly internal TERP policy. External market dates, provider-specific factor rules, and adapter readiness remain unresolved.

## Explicitly pending; not Adapter-ready

The evidence review did not establish official market-scoped corporate-action date ordering or market/provider adjustment formulas. The synthetic TERP factor is INTERNAL_POLICY only and omits tax, fees, fractional settlement and market rounding. Registry records remain `PENDING` where evidence/version/date mapping is absent. SEC Rule 612 is also `PENDING` for numeric tick validation until its applicable eCFR version, thresholds and eligibility inputs are pinned. HKEX precise session times, complete date calendars, special sessions, and futures overnight schedules remain pending. This increment does not satisfy adapter admission for any market/dataset that depends on those rules.

## Independent review

MAEF reviewers inspected the market evidence scope, DST/PIT behavior and unit conversion. Findings caught and were addressed:

1. ISO 4217 evidence was initially too broad for non-currency fields; field scoping now blocks it.
2. Unit effective dates and finite values were added to the conversion gate.
3. Cross-currency conversion was demonstrated to be unsafe; explicit currency identity is now mandatory for money/price units and conversion rejects currency mismatch.
4. Multiple visible revisions of one synthetic split event were initially multiplied; the calculation now chooses the latest visible revision per event and records only its revision ID.
5. SEC Rule 612's numeric mapping is pending rather than treated as implemented.
6. Same-ex-date components are required to be represented as a composite synthetic event to prevent double counting from multiple use of the same reference close.

Reviewers also noted that unresolved official action-date and adjustment semantics must remain out of Adapter readiness claims. No claim of full M2.1 financial-semantic coverage is made by this increment.

## Validation

Executed with synthetic fixtures and temporary directories only:

- Focused M2 + M2.1 model contracts: `PYTHONPATH=backend/src:/tmp/qs-m21-deps python -m unittest backend.tests.center.test_standard_model backend.tests.center.test_m21_semantics` — 46 passed.
- Financial/Center regression driver: `TMPDIR=/dev/shm/qs-m21-tmp PYTHONPATH=backend/src:/tmp/qs-m21-deps python scripts/financial_test_driver.py /tmp/m21-p0-final-financial.json` — 136 passed.
- Research API suite: 15 passed.
- Backtest suite: 7 passed.
- Level 2 suite, including Level 2A 100k/1m checks: 12 passed.
- Level 2B partition adapter/catalog/check suite: 25 passed. Cloud validation and partition contract suites: 13 passed. The partition process-crash test spawns Python with a narrowed `PYTHONPATH`; temporary DuckDB package and metadata symlinks were used for the local run and removed immediately afterward.
- GitHub Actions run [51063276997](https://github.com/zwdjoin/quantstudio/actions/runs/51063276997) — passed, including financial, Level 2/2B, Web build and HTTP browser checks.
- Market/data-set admission matrix and A-share Adapter checklist: [`MARKET_ADMISSION_MATRIX.md`](MARKET_ADMISSION_MATRIX.md).
- `git diff --check` — clean at report update; rerun before commit.

The environment's `/tmp/.git` sentinel caused pre-existing external-root protection to reject default temp paths. Tests were rerun with `TMPDIR=/dev/shm/qs-m21-tmp`, outside the repository. Dependencies were installed under `/tmp/qs-m21-deps`; no dependency files in the repository were changed.

## Public-source capture

The registry stores source URL, final URL and SHA-256 of the retrieved public HTML as retrieved on 2026-12-22. Pages without a displayed publication/effective date record null rather than an invented date. A later page change requires a new registry capture and review.
