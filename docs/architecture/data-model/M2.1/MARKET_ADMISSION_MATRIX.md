# M2.1 market/data-set admission matrix

Status applies to each row's stated market, dataset and product scope. `VERIFIED` is limited to the evidence item cited; it does not mean a complete market adapter is ready. Dates absent from a live page are recorded as unknown, not inferred.

| Market / dataset | Official schedule evidence | Effective-time coverage | Units/tick coverage | Corporate action / PIT | Tests | Adapter admission |
|---|---|---|---|---|---|---|
| XSHG / Main Board A-share daily bars | SSE public regular session schedule: `SESSION.SSE.EQUITY.MAINBOARD.PUBLIC_SCHEDULE` VERIFIED_OFFICIAL | Page gives local clock times, no effective date; date-specific holidays/special sessions PENDING | ISO currency code only VERIFIED_STANDARD; price tick/lot/volume/turnover conversion by product/date PENDING | M2 PIT contract passes; official date relations PENDING; `synthetic-terp-v1` INTERNAL_POLICY only | M2/M2.1 synthetic contracts and Center regression pass | **NOT READY**: complete calendar, units/ticks, source authorization and scoped action rule missing |
| XSHE / A-share daily bars | SZSE public regular schedule: `SESSION.SZSE.EQUITY.PUBLIC_SCHEDULE` VERIFIED_OFFICIAL | Page labels a 2023 revision; no rule effective date or full exception calendar | Same pending product/field-specific tick, lot and volume units | Same pending official action semantics; internal arithmetic cannot qualify | Same synthetic contract/regression coverage | **NOT READY** |
| XHKG / securities daily bars | HKEX session type/CAS scope: `SESSION.HKEX.SECURITIES.SESSION_TYPES` VERIFIED_OFFICIAL | Exact instrument schedules, selected CAS membership, calendar exceptions PENDING | HKD currency code separately; board lot/tick tables and historical applicability PENDING | Market/product action rules and provider factor conventions PENDING | Generic schema/PIT only; no exact HKEX schedule test | **NOT READY** |
| XNYS / listed equity daily bars | NYSE core ET schedule: `SESSION.NYSE.CORE.ET` VERIFIED_OFFICIAL | IANA DST resolution tested; holiday/special dates and full product calendars PENDING | Currency code separate; SEC Rule 612 numeric mapping PENDING; no universal tick inference | Official action rule applicability and provider factor differences PENDING | DST and generic PIT synthetic tests pass | **NOT READY** |

## First Adapter admission checklist: XSHG/XSHE A-share daily bars

No vendor is selected or authorized by this checklist. Each item is a hard gate for the future Adapter; no item is implicitly approved by M2.1.

- [ ] Named data source and contract/license permit storage, normalization, research and test use.
- [ ] Instrument mapping is market-scoped, effective-dated, handles code changes/delisting and ambiguous symbols.
- [ ] Official date-specific trading calendar and special sessions are available with effective versions.
- [ ] Daily-bar event timestamp, trading date, OHLC, volume and turnover source semantics are specified.
- [ ] Price currency, price tick/precision, volume unit/lot and turnover denomination are sourced and date-scoped.
- [ ] Corporate action type, terms, announcement/availability/revision times and applicable market dates are sourced.
- [ ] Adjustment method is pinned to either the provider rule or a reviewed market-scoped QuantStudio method; raw bars remain unchanged.
- [ ] PIT, source conflict, revision and historical re-computation tests pass with fixed synthetic fixtures.
- [ ] Quality gates include OHLC, duplicates, missing sessions, units, source lineage and cross-field checks.
- [ ] Full synthetic end-to-end import/query/backup/recovery and Center regression pass.
- [ ] User separately authorizes access to the selected real source and local real-data acceptance environment.

Current result: **NOT ADMITTED**. No supplier authorization, licensed sample, official full calendar, or complete A-share unit/action rule set is established in this PR.
