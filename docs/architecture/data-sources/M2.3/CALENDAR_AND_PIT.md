# Exchange calendar and historical PIT evidence (M2.3)

## Trading calendar

M2.3 added exact first-party sources to the shared registry:

- Current SSE rule `M23.SSE.RULES.2026`, published 2026-04-24 and effective 2026-07-06. For the covered auction-trading scope it specifies Mon-Fri trading days, 09:15–09:25 opening auction, 09:30–11:30 and 13:00–14:57 continuous auction, and 14:57–15:00 closing auction. The rule says trading time stopped for a cause is not extended.
- SZSE rule `M23.SZSE.RULES.2026`, same published/effective dates and normal auction schedule; it says statutory holidays and exchange-announced closure dates are closed.
- SSE annual notices `M23.SSE.CALENDAR.2024.NOTICE`, `.2025.NOTICE` and `.2026.NOTICE`, each scoped to the named year’s holiday/weekend closures. The notices state some Spring Festival/National Day details may follow separately.
- `M23.SSE.RULES.2023.REPEALED` preserves the archived rule as historical evidence. Its exact initial effective date was not verified here.

These sources support the specific rule intervals and annual notices cited. They do not provide a complete, all-years, versioned exchange calendar or full history of ad hoc closures. Annual SSE notices are not reused as SZSE evidence. `M22.SSE.DAILY.OVERVIEW` remains a whole-market overview, not per-security history.

The review has not established a complete, machine-readable historical SSE/XSHE calendar with every effective date, temporary closure and revision. M2.3 can cite the 2024–2026 SSE notice scope and the 2026 rule interval, but must still mark whole-history completeness `PENDING`. No synthetic calendar is made to look official. Days not present in a local file cannot be called missing without the applicable market calendar plus instrument listing/suspension scope. M2.3 local audit reports “missing sessions UNKNOWN” because no verified per-instrument effective calendar is supplied.

The current rules apply only to the rule-stated auction trading scope; do not extend these hours to funds, after-hours trading, block trades, all boards or all historical rule periods. No official annual SZSE notice for each year or non-holiday temporary closure history was established.

## Point-in-time availability

| Timestamp | Evidence/result |
|---|---|
| `trading_date` | Date label is not an instant and does not establish when a row was knowable. |
| `event_time` | No real TDX source timestamp or complete historical session contract is established. |
| `available_at` | Tushare’s general daily insertion window is not row-specific historical availability. TDX records contain no such source field in the project contract. Unknown fails closed. |
| `ingested_at` | A future/local process can record its own receipt time, but this does not prove source availability. |
| `revised_at` | No source-specific per-record historical revision chain is evidenced for the candidates. |

Therefore historical TDX files and backfilled daily snapshots cannot currently be admitted to strict PIT. Future live capture may establish system receipt time; strict PIT still requires a trustworthy provider/publication time and immutable revision history. Financial report period end, date-only announcement labels, close time, file mtime and time of a later backfill are not substitutes for `available_at`.

## Synthetic calendar contract

M2.3 tests use only synthetic `TradingCalendarDay` records for a normal open day, holiday, temporary closure and a special open day, with session/no-session consistency. A Center regression publishes a synthetic revised calendar in a new immutable Center version, then verifies old-version and new-version calendar adjacency and bar queries separately. This exercises existing Center snapshot/version semantics; it does not establish an official real-world calendar or add a dedicated calendar-revision service. The local audit tests verify date syntax, duplicate dates and ordering on generated temporary records. These tests validate schema and version behavior, not the real dates above. Whole-history official calendar reconstruction remains pending.
