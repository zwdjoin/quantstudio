# Provider 上游血缘与单位映射

## 血缘判断

| Provider | 代码中声明的上游 | 独立性状态 | 依据/限制 |
|---|---|---|---|
| Tushare Pro | 未验证 | UNVERIFIED | 不因产品名/接口名推断上游独立 |
| AKShare | Sina | NOT_INDEPENDENT | 当前适配器调用 AKShare `stock_zh_a_hist_sina` 包装路径 |
| 新浪财经 | Sina | BASELINE | 基准路径；与 AKShare 包装同源 |
| BaoStock | 未验证 | UNVERIFIED | 本轮登录失败，无数据血缘可验证 |
| 东方财富 | 未验证 | UNVERIFIED | 本轮 HTTP 503，无数据血缘可验证 |
| 雪球 | 未验证 | UNVERIFIED | 本轮无凭据，不连接 |

当前已证明的独立来源数量为 0。`lineage_summary` 只把显式标为 `VERIFIED_INDEPENDENT` 的审查后上游计数；包装层或响应行自称独立不能升级状态。

## 字段映射与单位证据

| Provider | 原生 OHLC/日期 | 成交量 | 成交额 | canonical 处理 |
|---|---|---|---|---|
| Tushare Pro | `trade_date/open/high/low/close` | `vol`，provider-native 标签“手” | `amount`，provider-native 标签“千元” | `M24.TUSHARE.DAILY.DOC` 只支持原生字段标签；缺少转股以及金额币种/精度换算证据，canonical 数值为空 |
| AKShare | `date/open/high/low/close` | `volume` | `amount` | 单位 UNKNOWN，保留原值，不换算、不比较 |
| BaoStock | `date/open/high/low/close` | `volume` | `amount` | 单位 UNKNOWN，保留原值，不换算、不比较 |
| 新浪财经 | `day/open/high/low/close` | `volume` | 不提供 | 成交量单位 UNKNOWN；成交额为空并标记 UNAVAILABLE |
| 东方财富 | K 线日期、开高低收；成交量 `f56`、成交额 `f57` | `f56` | `f57` | 单位 UNKNOWN，保留原值，不换算、不比较 |
| 雪球 | K 线日期/OHLC/volume/amount | `volume` | `amount` | 单位 UNKNOWN，保留原值，不换算、不比较 |

上述未知并非断言供应商没有单位规格，而是当前代码库缺少可审查且适用于该具体接口/版本的单位依据。Tushare 的 provider-specific 原生标签有文档来源，但这不证明 canonical 换算；目前六个来源都没有成交量/成交额的 evidence-backed canonical 转换。字段名或既有代码注释不作为规格证据。所有来源的价格按 A 股市场约定记作 CNY/股，若未来发现接口返回非该价格单位，必须以具体规格另行修订。复权必须按行携带明确口径；跨口径不比较。

## 独立性和质量计分

同 upstream 的 AKShare/Sina 只能算一个来源组，且该组还不等于已验证独立来源。来源数量、包装层数量、完整性、异常率、更新时间、稳定性分别记录；没有证据的项目保持未验证，不折算成多数票。
