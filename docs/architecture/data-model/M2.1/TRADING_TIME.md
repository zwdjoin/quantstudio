# M2.1 Trading time, calendars, and DST

## Evidence-backed scope

The evidence registry records published regular schedules for SSE Main Board stocks, SZSE equity trading, HKEX securities session types, and NYSE core trading. These rules are scoped to the named market/product and do not define holiday calendars or exceptional sessions. A daily static schedule must not be treated as proof that a particular date was open: an effective-dated calendar row is authoritative for a specific trading date.

SSE and SZSE pages list local clock times without an explicit timezone in the extracted schedule. QuantStudio's market registry must resolve these only through an explicit market timezone (`Asia/Shanghai`) plus a date-specific schedule. NYSE publishes ET; use IANA `America/New_York`, so its UTC offset can change across DST. Do not store `-05:00` or `-04:00` as the market's timeless zone.

HKEX evidence confirms session types and that CAS coverage is security-scoped. The exact schedules, holiday exceptions, and supported products remain calendar feed/configuration work and are not inferred here. Overnight futures sessions are outside this evidence scope and remain `PENDING`.

## Contract

A `TradingSession` is an absolute, timezone-aware UTC interval plus its market timezone and session classification. If constructing from local wall-clock times, conversion must require a date, IANA zone, and explicit fold choice where the time is ambiguous. A nonexistent local time is invalid. A session whose local end clock precedes its local start clock must explicitly declare an overnight session; trading-date attribution is carried independently from the UTC start date. DST gap/fold handling is internal contract behavior, not a statement about exchange schedules.

Session intervals are half-open `[utc_start, utc_end)`, nonempty, and ordered/non-overlapping within the applicable calendar day. Auction and continuous intervals are separate session types. Calendar versions and effective date ranges are immutable once published; special schedules are represented as date-specific overrides.

## Known limits

No live official holiday calendar has been embedded. Static schedule evidence is not enough for production adapter admission. Session endpoint boundary conventions for individual bar vendors remain provider-specific. HKEX precise wall-clock entries, overnight sessions, and market-wide DST claims remain pending.
