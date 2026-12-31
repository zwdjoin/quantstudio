# Provider 技术选型与分 PR 计划

## 当前选型决策

每个 provider/connector 使用一个主决策；“独立性”是 upstream lineage 属性，不是包装库属性。

| Provider/connector | 当前决策 | 依据 | 成本/风险 | 转换或迁移触发条件 |
|---|---|---|---|---|
| Tushare Pro | **保留自研** | 直连 HTTP 与官方 SDK 指向同一 Pro service；现有实现控制 token reference、页窗、频率、错误边界；没有授权 sample 比较 | 维护 HTTP envelope 与 SDK 两种理解；SDK 当前 PyPI wheel 未静态/运行对照 | 同 service 对照证实 SDK 明显减少维护/错误且不改变安全、分页和权限边界；需要 scoped permission 和获准 sample |
| AKShare | **保留双实现** | 当前 wrapper 是 `stock_zh_a_hist_sina`，已有独立 direct Sina baseline；source lineage 已标同源；最新 reviewed docs 的单位信息尚未 bound 到 QS dependency version | wrapper API surface 较大；version range 未 pin；来源包装不可充当独立票 | 锁定 reviewed interface version、offline contract test、source-unit evidence linkage 和维护收益确认后再决定是否缩减/替换 |
| BaoStock | **保留自研** | 当前 BaoStock SDK 仍承担公开 login/query/logout；QS adapter controls process lifecycle, serialization, timeout and sanitized error | SDK global socket lifecycle, macOS spawn/socket runtime 未验证；一次 Broken pipe 不是平台结论 | 在普通受支持 macOS 环境做 bounded SDK lifecycle/compatibility test；不替换或绕过登录协议 |
| Sina direct | **保留自研** | 轻量 direct HTTP path had one bounded success; used as baseline for AKShare-Sina same upstream | Direct endpoint lacks reviewed volume-unit spec and amount is absent; long-term stability unknown | Only replace if same endpoint/source contract improves, not for an alternative source claim |
| Eastmoney direct | **保留自研** | One 503 recorded accurately; offline 200/503/invalid shape tests pass; AKShare and efinance target same endpoint family | Unit contract and actual successful response not verified; no repeated diagnostic | Only change after endpoint spec or parser evidence shows a concrete QS defect; do not evade 503 or inherit `verify=False` |
| Tencent daily | **新增接口（候选）** | AKShare source and docs identify Tencent endpoint, distinct from Sina/Eastmoney; Ashare also includes a Tencent retrieval path | No QS adapter, no runtime sample, no independently verified upstream/terms; Ashare license unclear | New provider ID/upstream, offline parser and authorization tests, review source terms; public request only after use scope is explicitly authorized |
| Xueqiu | **暂缓** | No credential in environment; no live sample; unit, adjustment, source terms and independence unknown | Secure cookie management and stable endpoint behavior unresolved | Usage-specific authorization and private credential reference plus source contract |
| Local TDX `.day` | **保留自研** | Local parser/Raw/Research bridge fit separate local source; code labels candidate-only and preserves file lineage; matches TDX-primary strategy | Real official binary spec, units, adjustment, identity/PIT evidence absent; no real-file differential in cloud | Only exact-scope authorized local file evidence and private same-file parser comparison; no switch to network protocol library |

No adapter decision changes `verified`, `license_id`, `raw_retention_allowed`, or formal source admission. A public endpoint or software license does not authorize data capture/retention.

## 已完成阶段

| 阶段 | 交付 | 当前证据 |
|---|---|---|
| 0. Provider implementation inventory | open-source/repo review and selection baseline | `OPEN_SOURCE_PROVIDER_RESEARCH.md`, `PROVIDER_IMPLEMENTATION_COMPARISON.md` |
| 1. Native/canonical unit evidence | separate native unit from conversion evidence; remove unsupported Tushare ×100/×1000; offline regression | committed `49632be`; provider quality tests and previous PR CI recorded in `PROVIDER_NEXT_PHASE_REPORT.md` |
| 2. Field specification and implementation comparison | seven-source + Tencent candidate specification table; unit state distinctions; lineage and selection decisions; same-instrument and same-adjustment comparison gates | This phase's implementation/docs/CI are being delivered on current feature branch; final SHA/commands/CI are recorded in report after verification |

## 下一阶段 PR 拆分计划

Do each PR from the reviewed feature branch head; no broad main merge and no UI/strategy/backtest changes. The remote `main` is substantially ahead in unrelated UI/test commits, so update/rebase should be its own integration decision rather than folded into provider work.

| Proposed PR | Scope | Tests/acceptance | Dependencies and gates |
|---|---|---|---|
| PR-A: Evidence-bind documented units | Pin/record AKShare interface version and connect the `stock_zh_a_hist_sina`/future `stock_zh_a_hist_tx` documented unit contract to provider spec; decide whether identity mapping can emit canonical in QA. Keep direct Sina/Eastmoney separate. | Offline exact-field mapping, units, invalid values, adjustment and version mismatch tests; no network | Do not promote current unknown QS contract until supported package/version is bound; no formal persistence |
| PR-B: Tencent provider offline connector | New provider/upstream identifier and adapter using existing ProviderRegistry, authorization, rate control and capture path. Implement parser/mock first; no live request in this PR. | Tencent endpoint request shape/parser mocks, page bounds, failure and access-denied tests, lineage test proving not Sina/Eastmoney | Code/license and data-use review required before live use; Ashare is reference-only unless license confirmed |
| PR-C: BaoStock platform diagnostic | SDK version inventory, supported Python/macOS info, spawn/global socket lifecycle diagnostic using public SDK; no custom protocol | Mock login/query/logout and a macOS offline lifecycle test; bounded public connection only if use is authorized | Must run on an actual supported macOS environment; do not infer compatibility from Linux CI |
| PR-D: TDX same-file differential | Compare QS parser with one candidate mootdx local `.day` reader on the exact same user-authorized file, keeping all outputs private; pytdx network client remains out of scope | Private diff of row count/date/OHLC/volume/amount/raw float precision; generated deterministic parser fixtures may be committed, real rows may not | Requires local authorized real file and user-approved local process; never upload real file/derived rows |
| PR-E: Credentialed-provider quality sample (optional) | Tushare or Xueqiu only, one scoped provider and dataset per PR | Offline tests plus bounded permitted request and unit/basis check; no raw-response persistence absent retention authorization | User-supplied secure credential reference and explicit use authorization; no secrets in Git/log |
| PR-F: Provider quality scoring | Independent upstream count, completeness, anomaly rate, freshness and stability as separate typed dimensions | Synthetic tests for group dedup, missing units, update timestamps, anomalies; no majority vote | Requires lineage/source evidence review; do not infer from names or identical output alone |

## 回滚和兼容边界

- Keep schema/model changes additive or versioned; do not reconstruct M2 data model.
- Unknown units, adjustment basis, upstream and permission remain explicit unknowns; no imputation or auto-correction.
- Never turn wrapper changes into silent upstream changes. New publisher gets a new provider/upstream mapping.
- Any new adapter is disabled by authorization/config unless independently admitted; turning a configuration on is not an authorization mechanism.
- Keep user-approved local TDX source policy and existing implementation; do not replace it with mootdx/pytdx network access.
