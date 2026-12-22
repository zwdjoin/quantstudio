# TDX candidate field mapping

## Evidence boundary

Existing `backend/src/pfrt/datasets/tdx.py` uses `struct.Struct("<5IfII")`; `backend/src/pfrt/datasets/day_audit.py` uses it for local structural checks; `backend/tests/market/test_day_import.py` exercises only fixed synthetic records. These files establish a project contract, not an official TDX specification or proof of a real record's unit and semantics.

The online TDX help portal was reachable, but the captured page did not expose an official `.day` binary layout or a machine API/data license. The current project parser's divide-by-100 for prices, `amount` as float, and field label “shares” must not be promoted as real-source unit evidence.

## Candidate record layout

| Offset | Project raw field | Project type | Candidate M2 mapping | Raw preservation | Evidence state / conversion |
|---:|---|---|---|---|---|
| 0–3 | `date` | little-endian uint32 | `DailyBar.trading_date` (date label only) | keep uint32 and source row identity | `INTERNAL_TESTED` synthetic layout; does not set `event_time`/`available_at` |
| 4–7 | `open_raw` | little-endian uint32 | `DailyBar.open` candidate | retain exact integer; standardized value stays null | scale `/100` exists in current synthetic parser only; real scale/unit/precision `UNKNOWN` |
| 8–11 | `high_raw` | little-endian uint32 | `DailyBar.high` candidate | same | same |
| 12–15 | `low_raw` | little-endian uint32 | `DailyBar.low` candidate | same | same |
| 16–19 | `close_raw` | little-endian uint32 | `DailyBar.close` candidate | same | same |
| 20–23 | `amount_raw` | IEEE-754 binary32 | `DailyBar.amount` candidate | preserve raw numeric value | currency, scale, rounding and semantic scope `UNKNOWN`; no conversion |
| 24–27 | `volume_raw` | little-endian uint32 | `DailyBar.volume` candidate | preserve raw integer | share/lot/board-lot scope `UNKNOWN`; no conversion |
| 28–31 | `reserved_raw` | little-endian uint32 | unassigned extension field | retain opaque raw value | no semantics; do not drop |

The filename prefixes `sh/sz/bj` are currently mapped inside project code. They are candidates for exchange-scoped aliases only; actual instrument identity must be resolved using effective-dated `InstrumentAlias`, not treated as a global key. Synthetic parser naming is not a verified vendor code specification.

## Standard intermediate contract

`map_synthetic_tdx_record()` reuses the project's `DAY` struct, consumes one synthetic bytes object (it does not open files), and outputs:

- synthetic-only envelope and `tdx-candidate-map-v1` transformation version;
- `source_id`, opaque synthetic `source_record_id` and original date value;
- raw values for every candidate field, plus explicit unit/precision states;
- no normalized OHLC/volume/amount values while unit or scale is unknown;
- no fabricated `available_at` and `strict_pit_eligible=false`;
- reserved field retained.

For the actual local tool, a source record locator must be an opaque ID/hash and row ordinal, never a user absolute path. The local reader remains local and user-authorized. Existing `day_audit` and `day_store` own file discovery/storage; this M2.2 mapping does not scan or move files.

## Synthetic test contract

Tests use a hand-built `struct.pack` record with synthetic values. They assert byte-layout mapping, date decoding, raw value retention, unknown units/precision, unchanged reserved bytes, no availability time/PIT eligibility, malformed length rejection and path-shaped locator rejection. Passing these tests means only that the internal mapping contract behaves as specified; it is not real `.day` validation.
