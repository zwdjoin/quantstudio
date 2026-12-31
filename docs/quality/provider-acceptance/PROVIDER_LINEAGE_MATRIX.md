# Provider / Upstream 血缘与单位状态

## Upstream 关系

| Provider / interface | Upstream key | 关系状态 | 依据/限制 |
|---|---|---|---|
| Tushare Pro HTTP | `tushare-pro` (service identity) | UNVERIFIED relative to other vendors | HTTP Adapter and Python SDK call same Tushare service; do not count two implementations as two sources |
| AKShare `stock_zh_a_hist_sina` | `sina` | NOT_INDEPENDENT | QS implementation plus AKShare docs/source identify Sina route |
| Sina direct | `sina` | BASELINE | Same upstream group as AKShare-Sina |
| AKShare `stock_zh_a_hist_em` candidate | `eastmoney` | NOT_INDEPENDENT from direct Eastmoney | AKShare source registry labels Eastmoney; candidate is not current QS adapter |
| Eastmoney direct | `eastmoney` (endpoint family; provider contract still unverified) | UNVERIFIED relative to other vendors | Current QS endpoint matches same Eastmoney endpoint family; one 503 did not return data |
| efinance Eastmoney history | `eastmoney` | NOT_INDEPENDENT | Reviewed source requests same `push2his.../kline/get` URL |
| AKShare `stock_zh_a_hist_tx` candidate | `tencent` | UNVERIFIED | Public docs/source label Tencent as the upstream; no QS connector or runtime comparison yet |
| Ashare Tencent path | `tencent` (candidate) | UNVERIFIED | Source is a candidate implementation only; no live comparison or license confirmation |
| BaoStock SDK | `baostock-service` | UNVERIFIED relative to other vendors | Login failed once; no quote rows to test lineage |
| Xueqiu | `xueqiu-service` | UNVERIFIED | No cookie, no connection and no upstream/independence proof |
| Local TDX `.day` | `tdx-local` | LOCAL_SOURCE, not network independence evidence | Local file bytes and source version; do not mix with remote provider voting |

`lineage_summary` only counts reviewed `VERIFIED_INDEPENDENT` upstream keys. Current verified independent source count remains **0**. This is not a claim that all vendors share one upstream; unproven relationships remain unknown.

## Unit/conversion status

Stage 1 separates source-native unit evidence (`evidence_id`) from conversion evidence (`conversion_evidence_id`). Current QS canonical fields remain null unless a concrete conversion is represented in the contract. Public documentation may describe a wrapper's return units while the current QS adapter still has no version-bound unit evidence. See [`PROVIDER_FIELD_SPECIFICATION.md`](PROVIDER_FIELD_SPECIFICATION.md) for per-field states and source links.

| Current QS path | Native unit evidence | Canonical output today | Comparison rule |
|---|---|---|---|
| Tushare | `vol=手` provider-specific; `amount=千元` label but full amount unit incomplete | Volume and amount null; native source values retained | No quantity comparison |
| AKShare-Sina | Latest reviewed AKShare interface docs specify `volume=股`, `amount=元`; dependency version is not bound to reviewed docs in QS | Current provider quality contract remains UNKNOWN/null | No quantity comparison; same Sina group as direct Sina |
| BaoStock | Unknown | Volume/amount null | No quantity comparison |
| Sina direct | Volume unit unverified; amount unavailable in QS adapter | Volume/amount null | No quantity comparison |
| Eastmoney direct | Endpoint field indices known; direct endpoint units not independently verified | Volume/amount null | No quantity comparison; same group as AKShare-EM/efinance |
| Xueqiu | Unknown | Volume/amount null | No quantity comparison |
| Local TDX | Real unit/basis unverified; candidate formulas are hypotheses only | Candidate values only, no Standard publication | No comparison unless exact-source evidence validates unit, identity and basis |

## Comparison invariants

- Same exact `instrument_id` and trade date are required.
- Same explicit non-unknown adjustment basis is required before comparing any metric.
- Price comparisons require same currency and price unit; volume/amount each require matching non-null canonical units and valid numeric quality.
- Missing, unknown or native-only units are `NOT_COMPARABLE`; no conversion is guessed.
- Same upstream may be compared for diagnostic differences, but contributes at most one source group and never two independent votes.
- Differences are not automatically corrected, suppressed or overwritten.
