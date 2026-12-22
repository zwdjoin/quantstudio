# M2.3 first Adapter admission review

**Target:** SSE/SZSE A-share daily bars.
**Decision:** `NOT_ADMITTED`.

No source currently has documented rights covering the full intended lifecycle (read, local retention/history, internal normalization/derivation, local display and backup). No real TDX `.day` field is financially verified from an official format document or a permitted local cross-check. No complete effective-dated SSE/XSHE historical calendar or source row-level historical availability/revision chain is established.

| Admission dimension | Status | Reason |
|---|---|---|
| Authorization | `PENDING` | No source-specific grant covers all required use cases. Tushare’s reviewed ordinary terms are personal viewing/non-commercial; other provider rights require terms/entitlement. |
| Instrument mapping | `PENDING` | Provider/source code to stable ID with effective-date history is not proven for a selected licensed dataset. |
| OHLC semantics, currency, scale and precision | `UNKNOWN` for TDX; provider-scoped partial field names only for Tushare | Official TDX `.day` specification unavailable; no A-share-wide extrapolation. |
| Volume/amount units | `UNKNOWN` for TDX; Tushare labels are provider-specific only | No market-wide inference. |
| Exchange calendar | `PENDING` | Official portals exist, complete effective-dated historical calendar and special sessions not evidenced. |
| Strict PIT | Not supported for historical candidates | No per-row historical source availability and revision chronology. Unknown fails closed. |
| Provenance and local audit | Partial internal capability | Existing local read-only audit and raw store are reused. M2.3 aggregate report remains structural, and no real-data execution occurred. |
| Quality contract | Synthetic-only for this change | Date syntax/order, duplicates, OHLC relationships and byte structure are unit tested with generated records. This is not real-data acceptance. |

No field receives `CONDITIONALLY_ADMITTED`: there is no currently selected, licensed provider/data product that clears the core source authorization gate. All candidates remain `NOT_ADMITTED` in the shared capability matrix. This decision changes only when primary evidence and applicable authorization are available; it is not waived by a passing synthetic test or local parse.
