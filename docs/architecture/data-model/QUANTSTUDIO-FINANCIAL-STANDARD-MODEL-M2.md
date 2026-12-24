# QuantStudio 金融数据标准模型（M2）

- 状态：M2 契约候选，待独立评审；不是供应商接入规范的最终批准版。
- 模型契约实现：`backend/src/pfrt/datasets/standard_model.py`，`SCHEMA_VERSION = 1`。
- 契约测试：`backend/tests/center/test_standard_model.py`。只含固定合成值。
- 范围：领域实体、显式单位、来源血缘、修订、严格 PIT、冲突裁决表示、复权标识及保守 Schema 兼容。
- 不含：供应商 Adapter、真实数据导入、生产 Center migration、授权结论、公司行动/复权公式认定。

## 1. 设计原则与当前代码边界

现有 `pfrt.master` 和 `datasets.center_model` 是可复用的实现：稳定 instrument id、市场代码 alias 有效期、上市退市、交易会话、Decimal 字符串、OHLC、合成日线、公司行动、复权因子、available_at、Center 不可变版本和 PIT 查询均已有实现。`datasets.reconcile` 已将来源冲突保留为冲突结果，不覆盖原始候选。

现有 Center schema v2 仍是受限合成子集：只支持 CN/XSHG/XSHE、equity、Asia/Shanghai、日线、CNY、整数股数；数据包有单一 source；没有价格/成交量/成交额独立单位，没有供应商原始记录 id 和完整转换血缘，财务表/行动类型也有限。不得把它称作完整跨资产标准。M2 契约以新模块表达目标语义，Center v2 读写与 Level 2A/2B 均不变。

## 2. 实体关系

```mermaid
erDiagram
  MARKET ||--o{ INSTRUMENT : classifies
  MARKET ||--o{ TRADING_CALENDAR_DAY : schedules
  INSTRUMENT ||--o{ INSTRUMENT_ALIAS : identifies
  INSTRUMENT ||--o{ INSTRUMENT_NAME : named_as
  DATA_SOURCE ||--o{ DATA_PROVENANCE : produces
  RAW_OBSERVATION ||--|| DATA_PROVENANCE : referenced_by
  DATA_PROVENANCE ||--o{ OBSERVATION_REVISION : traces
  INSTRUMENT ||--o{ OBSERVATION_REVISION : subject
  OBSERVATION_REVISION ||--o{ ADJUDICATION_CANDIDATE : considered
  ADJUDICATION ||--o{ ADJUDICATION_CANDIDATE : records
  INSTRUMENT ||--o{ CORPORATE_ACTION : affected
  CORPORATE_ACTION ||--o{ ADJUSTMENT_FACTOR : derives
  INSTRUMENT ||--o{ FINANCIAL_STATEMENT : reports
```

原始记录、标准化观测和裁决结果是三个不同对象。`RawObservation` 保存 JSON-compatible immutable payload 和 SHA-256；标准记录通过 `DataProvenance` 指向原始记录身份/批次/schema/转换版本；不在标准事实内覆写源记录。一个逻辑事实可有多个来源候选和多个不可变 revision。裁决对象只引用候选，不改变候选。

## 3. 字段和身份规则

| 实体 | 主键与关键字段 | 契约语义 |
|---|---|---|
| Market | `market_id`, `exchange_id`, `timezone`, `currency` | `market_id` 是本系统市场身份；时区必须是 IANA zone；货币使用 ISO 4217 三字母格式。具体市场代码目录待批准。 |
| Instrument | `instrument_id`, `market_id`, `security_type`, `currency`, 上市/退市、状态、name/name history、aliases | `instrument_id` 不由 symbol 派生；证券类型为股票、指数、ETF、基金、债券、期货等枚举。Symbol 是有市场范围及有效期的别名，不是全局键。退市状态要求有退市日期；名称用互不重叠有效期历史表示。 |
| InstrumentAlias | symbol、market、valid_from/to、可选 source_id | 代码复用/变更通过不重叠有效区间表达。不同市场可同码。供应商原生代码应另有 source-scoped alias，不得抢占 Instrument 身份。 |
| TradingCalendarDay | calendar/market/date、交易日标志、sessions、exception_code | 每个 session 使用带偏移的时间戳和显式时区。特殊开市/休市有异常标识。完整节假日来源、跨午夜/竞价会话约定仍待确认。 |
| DailyBar | instrument/date, OHLC, volume, amount, currency, 三个 Unit, provenance | OHLC Decimal；必须满足 `low <= min(open,close) <= max(open,close) <= high`。不得隐含成交量/金额单位。 |
| IntradayBar | 区间起止、频率秒数、complete、IANA timezone、bar | 边界为左闭右开 `[start,end)`，时间必须带时区且 offset 与 zone 一致；频率与区间长度一致，证券与 bar 一致。该边界是 M2 契约约定，待按研究使用方复核。 |
| CorporateAction | action_id, instrument, type, announced/event/available/revised times, record/ex/effective/pay dates, revision, ratio + ratio_semantics, cash/currency/subscription_price, provenance | 记录日、除权日、生效日、付款日和时间分别留存。`ratio_semantics`区分 rights/bonus/split 口径；旧缺失语义记录可读，但 `calculation_terms_explicit` 为 false，严格计算 fail closed。`available_at` 独立作为 PIT 可用时刻；市场日期关系仍待证据。 |
| FinancialStatement | instrument, period start/end, statement/scope/accounting, currency/unit/value, event/published/available, revision | 报告期不是披露/可用时间。`available_at` 未知时不具 PIT 资格。币种单位不从字段名推断。 |
| DataSource | source_id, source_type, authorization_state, capabilities | 授权状态与数据质量独立；未核实、过期或撤销来源不得自动晋升。 |
| DataSourceCapability | source, market/type/dataset 范围、历史起止、更新频率、授权范围 | 描述声明能力；声明不能替代实际授权凭证/权限核验。 |
| RawObservation | source/source_record/batch/raw_schema/ingested/payload/hash | 原始 JSON 载荷不可变并哈希；只存合成内容于云端测试。 |
| DataProvenance | source/source_record/batch/raw schema/transform/ingested/raw locator | locator 只接受 `raw://batch/<opaque-id>`，且 repr 不显示 locator；拒绝本机路径/凭据形状。受限原始内容不得写入云端。 |
| ObservationRevision | logical_key, revision, 事件/可用/接收/修订时间, valid interval, value, units, quality, provenance | 追加式记录；历史版本不覆盖。所有事件时间和已知时间为带时区时间。 |
| Adjudication | logical_key, as_of, candidates, selected source, state, reason, rule_version | 冲突/隔离/未决态禁止写 selected source。裁决必须可复算并引用规则版本。 |
| AdjustmentFactor | instrument, effective date, basis date, mode, factor, method_version, source, input_revision_ids, precision, rounding_mode | 复权因子是可追溯派生值，记录计算方法、输入修订、精度和舍入。M2.1 的 `synthetic-terp-v1` 仅是合成内部政策，不是市场/供应商公式；原始未复权行情只读保留。 |

## 4. 单位与精度

每个数值分别携带 Unit `{state, code, scale, precision}`。`VERIFIED` 必须给出规范单位、正 scale 和 0–18 位 precision；`UNKNOWN` 只能为空声明，不得附带猜测值、scale 或精度。价格、成交量、成交额是三个独立单位。未知单位可留存为原始/隔离观测，但 `ObservationRevision.pit_eligible` 为 false；不能参与正式标准查询或自动裁决。

模型暂不声明所有资产的精度上限，也不内置供应商的手数/股数、金额缩放或债券报价惯例。单位转换必须由带版本的显式转换规则完成，来源原始数值/单位仍应可追踪。具体资产单位目录需金融语义评审批准后冻结。

## 5. 时间与 PIT

- `event_time`：金融事件发生时间；`trading_time`/`trading_date`：交易会话内时间/当地交易日。
- `published_at`：信息公开发布时点；`available_at`：策略系统实际可获得的最早时点；两者不能由报告期或采集时间推导。
- `ingested_at`：QuantStudio 接收时点；`revised_at`：系统知道发生修订的时间；`valid_from/to`：事实适用区间，与可用时点不同。
- 所有时刻需时区，内部比较转换 UTC；交易日仍是市场本地日期。
- `pit_select(as_of)` 对每个 `logical_key + source_id` 只从 `available_at <= as_of` 的记录选取最高可见修订；`pit_select_statements` 按证券、报告维度及来源选择财报修订；`pit_select_actions` 按证券、行动和来源选择行动修订。它们都不会在不同来源间裁决。相同来源记录的修订序号与可用时间必须严格递增，校验覆盖全历史；晚到公告/修订不得回灌旧时点。
- 对任一传入候选若 `available_at` 未知，严格 PIT 整次请求 fail closed。可见候选若任一所需单位未知，标准 PIT 同样 fail closed；未知值留在原始层，不能升级为已验证，也不具 `pit_eligible`。
- 公司行动和财报的报告/生效/公告/可用时间分别存储；不能把 `period_end`、`effective_date` 或 `ingested_at` 当作 `available_at`。

## 6. 多来源冲突

来源优先级不是“最后写入胜出”。先分别验证授权、身份映射、单位、时间和质量；按每个来源内部的 PIT 修订选择候选；然后执行字段级对照。冲突时保留所有原始及标准候选，写 `CONFLICT`/`UNRESOLVED` 裁决并隔离该字段/记录；人工确认也必须写入操作者身份和规则/裁决版本。自动选择须限定在已批准、可验证且值一致的候选集合内，记录原因和规则版本。当前实现尚未统一 source-specific 多源存储与 Center；M2 不修改 Center v2 来伪装完成此能力。

## 7. 复权和公司行动

保留未复权原始行情。前复权、后复权、因子、基准日、输入 revision ids 和来源方法版本应形成派生版本/视图；不能用一个供应商的因子覆盖另一个供应商的口径。行动更正保留原行动修订及 available time。调整数学、现金分红税务/币种口径、送转/配股以及不同供应商因子的等价性在本轮不做事实假设；须以公开规则/供应商授权后资料和金融评审确认。

## 8. Schema fingerprint 与迁移

`schema_fingerprint` 对规范化 JSON schema 的 UTF-8 canonical JSON 求 SHA-256。相同 `schema_version` 若 fingerprint 不同，判 `VERSION_REUSE`；降级或无效版本直接拒绝。`compatibility` 仅将新增可选字段判为 `BACKWARD_COMPATIBLE`；字段删除、类型/语义变更或新增必填字段判为 `BREAKING`。历史 schema 不能因读入新代码被补写成单位已验证或 PIT 已验证。

Center v2/Store v1 的 SQLite/Parquet、manifest 和全局版本暂不迁移。未来迁移必须先提供新 schema 的 Center reader/writer、SQLite 显式迁移/回滚、旧 v1/v2 读取兼容、全局版本绑定、manifest fingerprint 与原始数据不变性测试；不得更改已发布历史快照。Level 2A/2B 回归门禁保持不变。

## 9. 安全与验证范围

契约测试使用测试代码内固定合成值，不读取供应商网络、真实行情、用户目录、数据库或凭据。RawObservation/ObservationRevision 仅接受 JSON-compatible payload 并递归冻结；对含常见 token/password/secret/credential key 及用户目录形状的 payload fail closed。DataProvenance 不接收路径 locator 且 repr 不包含 locator。ProviderRegistry、Center SQLite catalog 和 Level 2B 分区 catalog 都继续各自现有职责，本模块不是替代实现。

验证命令：

```bash
PYTHONPATH=backend/src python -m unittest backend.tests.center.test_standard_model -v
```

测试覆盖 stable ID/跨市场重码/代码变更/退市、OHLC、三个单位、市场时区/日历、行动/调整因子、多来源/裁决、修订/PIT/未知时点、schema fingerprint/兼容及 provenance。它验证标准模型契约，不是 Center v2 迁移或真实金融数据验收。

## 10. 待独立评审与待确认事项

需评审：跨市场 identity 与 alias source scope、session DST/跨午夜语义、间隔边界、单位目录/精度、source authorization 与字段置信度规则、revision tie/取消记录、财务报告 restatement/显式 revised_at、公司行动日期间关系和全市场字段、复权公式/税务口径、是否把未知 PIT 设为整次拒绝（当前实现如此）。

需后续批准或取得可靠证据：市场/交易所/货币代码权威目录、各资产标准单位精度、来源优先级、具体供应商许可和字段时间语义。以上不得由合成测试推导成金融事实。Adapter 开发准入仍需独立评审无阻断、Center/金融回归通过及供应商授权核验。
