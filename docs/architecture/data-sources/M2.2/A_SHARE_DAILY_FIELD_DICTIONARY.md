# 沪深 A 股日线字段字典（证据状态）

目标标准由 M2 `DailyBar` 提供；本文件是来源字段证据映射，不声明已经部署真实 Adapter。标准字段必须同时携带来源、原记录标识、批次、raw schema/转换版本、事件/可用/接收/入库时间和单位状态。跨来源原始值不合并覆盖。

## 标准字段及目前可证明的范围

| 标准字段 | Tushare `daily` 文档 | TDX `.day` 项目结构合同 | 交易所官方资料 | 规范化结论 |
|---|---|---|---|---|
| `instrument_id` | `ts_code` 是供应商代码，不是 QuantStudio 全局 ID | 文件名/市场代码候选，合成 decoder 只接受 `SYNxxxxx` | 本轮没有取得版本化全量标的和历史代码映射文件 | 必须通过 market/source/effective date 范围的 `InstrumentAlias` 映射；不能直接把 `symbol` 当主键；PENDING |
| `trading_date` | `trade_date` 字段是供应商交易日 | 32-byte 合成记录第一个 uint32 被解为 YYYYMMDD | 完整节假日、临时安排与按日有效日历尚未取得 | 可以在来源记录层保留日期标签；日期不是事件时间或可用时间 |
| `open/high/low/close` | 字段名存在，类型展示为 float；来源页面没有固定十进制精度/历史 tick 规则 | 字段为四个整数；现有合成 parser 候选除以 100 | 本轮未获得沪深规则针对适用证券/日期的精度表 | 语义仅对 Tushare endpoint 达 provider-specific；价格 currency、原始 scale、精度、tick date range 均不能推广，未核验前不得转换 |
| `pre_close` | 文档描述为昨收；同时对 `pct_chg` 解释基于除权后昨收 | 文件内不存在 | 逐日期前收盘口径/复权处理尚未核验 | 保留 vendor field 和 provider definition；不可静默认作 raw yesterday close |
| `volume` | `vol` 标作“手”，不含盘后成交量 | 第 25–28 字节是 uint32；`day_store` 将其原值保存 | 本轮没有采集适用日期和资产的官方 lot/股数规则 | Tushare raw unit 是供应商特定的 `hand`；无证据换为 shares。TDX real unit 为 UNKNOWN |
| `amount` | `amount` 标作“千元”，不含盘后成交额 | 第 21–24 字节是 float32；真实币种/scale/精度/语义未证实 | 本轮没有取得完整官方字段和金额单位目录 | Tushare label 可作为原始 provider-specific 值保留；其币种和精度需单独确认。TDX currency/scale UNKNOWN |
| `turnover_rate` | 不在所引用 `daily` endpoint 字段表，需另一个每日指标接口 | 不存在于 `.day` record | 未核验 | 不能混进 `DailyBar`; 独立 dataset/source evidence |
| `change_percent` | `pct_chg` 存在；文档说明依赖除权昨收 | 不存在于 `.day` record | 全市场同口径未核验 | 独立 derived/provider field，复权基准和官方规则未齐时不作为通用标准字段 |
| `adjustment_factor` | 通过另一个复权因子接口，而不是 `daily` 里的 raw bar 字段 | `.day` 没有该字段 | 官方计算口径/因子服务权限未核验 | 保留为独立、有 provider/method/basis/version 的派生 dataset；不得覆盖 raw bar |
| `event_time` | 更新时段文案不是每行事件时间 | record date 不是事件时刻 | 完整交易时段/按日特殊安排未核验 | UNKNOWN/PENDING，不从 `trading_date` 造 UTC close timestamp |
| `available_at` | 文档写交易日约 15:00–16:00 入库，但没有给出每行当时可得时间、延迟或修订窗口 | 文件内容无可用时间；文件 mtime 不作可用时间 | 公告发布/修订时间需按源和证券事件取证 | 严格 PIT 未核验；不得把日线日期、交易收盘或抓取时间直接当 `available_at` |
| `ingested_at` | QuantStudio 自己首次收到时间 | 只能由本地工具安全记录 | 非供应商行情时间 | 由本地接入时写入；不等于源可用时间 |
| `revised_at` / `revision` | 本轮未核验 endpoint 的历史更正契约 | 文件是状态快照，没有 revision history contract | 需供应商逐行修订/公告证据 | UNKNOWN/PENDING；append-only 系统 revision 不伪装成供应商历史 revision |

## 单位、精度和适用日期

| 来源/字段 | 原始单位/精度证据 | 标准化候选 | 状态 |
|---|---|---|---|
| Tushare `vol` | 页面明确“手”；未证明 lot-to-share conversion 的历史范围 | 保留 provider raw unit `hand`; 只有单位换算表和适用期经确认后才转 | 原单位 `VERIFIED_PROVIDER_SPECIFIC`; shares conversion `PENDING` |
| Tushare `amount` | 页面标“千元”；被截取的字段说明未独立证明 currency、precision/rounding | 保留源值 + 字符串标签；目前不乘 1000 进入标准金额 | 完整 `amount_unit` `UNKNOWN` |
| Tushare OHLC | schema 显示 float；没有十进制位数、tick/scale有效期 | 原始 float 载荷保留；不以显示位数推导 tick | unit/precision/tick `UNKNOWN` |
| TDX OHLC/amount/volume | 仅项目合成记录合同 | 候选字段映射文档中保留 raw field，不写 standardized value | real units/precision `UNKNOWN` |

没有找到可核对的“每种 A 股资产 + 生效区间 + source field + unit + precision/tick + conversion”官方表，因此不得用股票通常按 100 股一手、CNY 成交额或市场 tick 常识填充字段。每个具体供应商的规则必须带自己的 evidence ID 和有效范围。

## PIT 与质量处理约束

- unknown unit / precision 保留 raw observation，禁止换算、正式标准化发布或自动跨源裁决。
- `available_at` unknown 直接不具严格 PIT 资格；可能提供一个当前更新窗也不等于逐行历史可用时间。
- `trading_date` 按市场本地日表示，不推导 bar 的 `event_time`。
- OHLC 关系、正价格、交易日/上市区间、重复 revision、缺失与来源冲突可以用固定合成测试验证代码契约；这不能证明真实 provider 正确性。
- `pre_close`, `pct_chg`, `adjustment_factor` 和 raw OHLC 分开保留；不要用调整前收盘或因子覆盖 raw close。
