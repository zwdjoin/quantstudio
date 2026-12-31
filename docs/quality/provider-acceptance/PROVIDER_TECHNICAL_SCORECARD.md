# Provider 技术选型评分卡（阶段 2）

## 评分解释

本卡按质量、稳定性、字段/历史完整性、集成维护、安全边界和上游独立性组织现有证据；**不计算缺样本的数值总分**。`O`=已有真实请求当次观测，`M`=离线 Mock，`S`=静态代码/文档，`N/E`=无证据。SDK/API 一次失败既不证明永久不可用，也不能由 Mock 成功替代真实可用性。数据使用授权是独立硬门槛，不是评分项。

| Provider/候选 | 数据质量 | 稳定性/异常 | 字段和历史范围 | 集成/维护成本 | 数据独立性 | 选型决策 |
|---|---|---|---|---|---|---|
| Tushare Pro HTTP | N/E：无凭据/live 样本；单位仅部分有 source label | M/S：自研 HTTP 失败/限速边界；live N/E | S：`daily` field docs 与窗口约束可查；完整历史和 revision 未证 | 低依赖；凭据、错误和分页边界由 QS 控制 | N/E：不能仅凭 SDK/HTTP 两实现计两源 | **保留自研**；等待 SDK/HTTP 同请求离线或获准小样本对照 |
| Tushare Python SDK | N/E | S：reviewed GitHub checkout 较旧；PyPI wheel 未在本轮运行 | S：`pro_bar` 提供复权辅助，但不是独立数据产品 | 增 SDK 依赖，方便函数封装；与直连仍需同源 contract | 与 Tushare HTTP 同源 | 不替换；仅作备选实现参考 |
| AKShare `stock_zh_a_hist_sina` + Sina direct | O：上一轮两个标的各 10 行，初步 OHLC/日期检查；未认证量单位/长期质量 | O：当次成功；文档提示 Sina 大量抓取会封 IP；长期稳定性 N/E | S/O：AKShare wrapper field docs 给量股/额元及 raw/qfq/hfq；QS direct Sina 不给 amount | AKShare 依赖范围较广；direct Sina 依赖轻 | 已确定同 Sina upstream，不是两票 | **保留双实现**；AKShare 当前版本未 evidence-bind，不把文档 unit 提升成 QS canonical |
| Tencent candidate (AKShare/Ashare) | N/E：无 QS 样本 | S：AKShare 源码有按年窗口和单次 count；Ashare failure fallback 与维护/授权未知 | S：AKShare 文档列 qfq/hfq、volume 股、amount 元；真实完整性未验证 | 新 adapter/Provider/lineage 和 mock mapping 成本中等 | Tencent 被包装源码标为另一 source；真正独立性尚未由数据验证 | **新增接口（候选）**；暂不联网，先离线契约、版本绑定、许可和独立 lineage 决策 |
| BaoStock SDK + QS adapter | N/E：无真实 bars | O：一次 `10002007/BROKEN_PIPE`; M：login/query/logout and timeout paths | S：daily query exists；volume/amount units & history range unknown | SDK 生命周期较复杂；QS isolates spawn process and serializes global socket state | N/E | **保留自研 adapter**，继续用当前 SDK；macOS compatibility 尚无测试证据 |
| Sina direct HTTP | O：上一轮公开请求成功、短窗 OHLC初检；volume unit 未证，amount absent | O：当次成功；long-term rate/stability N/E | S/O：日期范围有限、接口返回短窗口；完整历史不承诺 | 低依赖、错误路径较轻 | Baseline for same Sina group only | **保留自研**；保持 baseline role，不和 AKShare-Sina 双计 |
| Eastmoney direct HTTP | N/E：无 HTTP 200 sample | O：one 503 and stopped; M: 200/503/shape branches | S：field indexes/request params statically visible; unit mapping not endpoint-verified | Direct path low dependency; third-party wrappers add behavior | AKShare EM/efinance share endpoint group | **保留自研**；不以换 wrapper 处理 503、不带入 `verify=False`/automatic retries |
| OpenStockData | N/E | N/E: live tests not run | S: reviewed source snapshot did not expose equivalent Eastmoney daily K-line route | New dependency/alpha-stage maintenance | No comparable upstream established | **暂缓** as Eastmoney replacement; current scope lacks matching path |
| efinance | N/E | S: reviewed source uses same Eastmoney `push2his` endpoint and `verify=False`; no QS candidate tests run | S: Eastmoney daily K-line wrapper available; no independent field/quality evidence | More dependencies and retry/concurrency surface | Same Eastmoney upstream | **暂缓替换**; same source and weaker TLS behavior do not improve this adapter |
| Xueqiu | N/E | N/E: no credentialed connection | S: adapter expects K-line column names; unit, `type=normal` basis and coverage unknown | Cookie and authorization lifecycle to maintain | N/E | **暂缓**; do not connect before usage-specific authorization/evidence |
| Local TDX `.day` / mootdx / pytdx | M/S: synthetic candidate parser only; no same-file comparison against real authorized bytes | mootdx/pytdx runtime not tested here; pytdx repo archived | QS parser structure candidate; real units/basis/identity unknown; pytdx network client is not local parser equivalent | Keep one local parser; candidate library integration raises mixed local/network scope | TDX local file lineage separate from public APIs | **保留自研** local parser and TDX-primary policy; no replacement or network path |

## 阶段性决策

1. **不设统一“开源优先”或“自研优先”规则。** 当前 adapter review shows source-boundary controls are valuable; adoption decisions are interface-specific.
2. **只有匹配接口和上游才可比较。** `stock_zh_a_hist_em` wrapper and direct Eastmoney are one upstream; Tushare SDK and Tushare HTTP are one service; AKShare-Sina and Sina direct are one upstream.
3. **Tencent 是唯一值得进入独立 Connector 设计的候选**，因为 reviewed AKShare source labels it as Tencent and uses a distinct endpoint; it remains an unverified candidate, not an accepted independent source.
4. **TDX selection is separate from public-provider choices.** `.day` local read remains the user-confirmed TDX research-primary route. A network protocol package cannot stand in for local file semantics.
5. **No commercial/persistence approval follows from source code or a unit document.** All authorization and retention settings remain as-is.

Detailed source facts and limits: [`PROVIDER_FIELD_SPECIFICATION.md`](PROVIDER_FIELD_SPECIFICATION.md), [`PROVIDER_IMPLEMENTATION_COMPARISON.md`](PROVIDER_IMPLEMENTATION_COMPARISON.md), and [`OPEN_SOURCE_PROVIDER_RESEARCH.md`](OPEN_SOURCE_PROVIDER_RESEARCH.md).
