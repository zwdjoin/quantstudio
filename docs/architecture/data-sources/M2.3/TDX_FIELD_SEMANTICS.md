# TDX `.day` field semantics evidence (M2.3)

## Evidence boundary

The official TDX vendor portal, download center and help portal were fetched on 2026-12-22. Their response hashes are in the shared Evidence Registry as `M23.TDX.VENDOR.PORTAL`, `M23.TDX.DOWNLOAD.CENTER` and `M22.TDX.HELP.PORTAL`. They prove that vendor product/help pages exist, but expose no normative `.day` record specification, licensing terms for extraction/retention, or field-unit contract.

An independent MAEF read-only research task checked the official pages. No authoritative page was found for byte order, offsets, OHLC scale, volume or amount units, tail-word meaning, tick/precision, or format-version history. Community parser code is reverse-engineered evidence and cannot establish financial correctness or authorization.

## Candidate structure and current status

The repository uses `struct.Struct("<5IfII")` (little-endian candidate): a date-like `uint32`, four `uint32` OHLC candidates, a `float32` amount candidate, a `uint32` volume candidate and a final `uint32` opaque word. This is an **internal synthetic parser contract** (`M22.TDX.PROJECT.SYNTHETIC.CONTRACT`), not an official specification. The existing importer’s divide-by-100 conversion is likewise not promoted as real-source truth.

| Candidate field | Parser-level observation | Financial meaning / unit / precision | M2.3 conclusion |
|---|---|---|---|
| Date | Project parser attempts YYYYMMDD | Real format/date semantics and effective version not established | `UNKNOWN`; basic calendar-date syntax may be checked, but not exchange-session validity |
| Open/high/low/close | Four integer slots | Price scale, currency, tick size, precision and history applicability not established | `UNKNOWN`; preserve raw integers, emit no standard prices |
| Volume | Integer slot | Shares, lots, board-lot scope and historical changes not established | `UNKNOWN`; no conversion |
| Amount | Float32 slot | Currency, scale, rounding and precise definition not established | `UNKNOWN`; retain raw only |
| Tail | Final integer slot | Reserved/flag/other semantics not established | `UNKNOWN`; preserve opaque raw value |
| Byte order/layout | Little-endian 32-byte project structure | No vendor normative document or real-file cross-check in this environment | Internal/synthetic candidate only |

Parsing a record-sized byte string and validating date/OHLC relations cannot prove that offsets are correct for every historical file version or that financial units are correct. A field remains UNKNOWN unless both the relevant authoritative format rule and a permitted local cross-check exist. No real row was inspected in this cloud work.

## Local cross-check prerequisite

The user authorized a read-only audit on the local Mac path. The current execution environment is Linux and has no mount/transport to that Mac directory. No fallback path, copy, upload or remote access was attempted. The local tool’s aggregate output is not a substitute for a field-by-field authorized terminal/vendor comparison. Until that comparison and applicable permission are evidenced, all real TDX field semantics remain UNKNOWN.
