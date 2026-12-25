# 金融数据标准 V1

状态为设计决策，尚未完成生产实现。范围为 CN/US 股票收盘数据。字段缺失使用 null 加原因，不填零。字段和枚举变更须升级 schema_version。

## 标识与日历

- instrument_id 为本地不可变标识，按市场、交易所、证券类别及发行生命周期分配。代码和名称可变，不用裸代码作主键。
- 映射表记录 provider、vendor_id、ticker、exchange、valid_from、valid_to、observed_at、映射版本。保留退市及代码复用记录，冲突进入隔离。
- 市场使用 ISO 货币代码，交易所保存 MIC 或明确的内部映射。CN 使用 Asia/Shanghai，US 使用 America/New_York。日历保存当地交易日、开闭市 UTC 时间、节假日、提前收市和版本。不得以工作日代替交易日。

## 日线及公司行动

|字段|语义|
|---|---|
|instrument_id, trade_date|唯一业务键的一部分，交易所当地日期|
|open, high, low, close|十进制定点价格，货币及价格精度随元数据记录|
|volume, volume_unit|成交数量及单位，明确股或手的换算来源|
|currency, adjustment|币种及 RAW / 指定复权方法|
|source, source_record_id, ingested_at|来源、可用的源标识、入库 UTC 时间|
|available_at, version_id, quality|可用时间、不可变版本、质量状态|

原始价格保留。复权数据单独派生，记录算法、基准日、行动版本和生成时间。不得用未来行动重算历史 PIT 视图。公司行动包含 action_id、证券、类型、公告及生效日、除权日、支付日、拆分比例或现金及币种、来源、可用时间和修订号。未知日期保留空值。

## 财务与 PIT

报告期末 period_end 表示会计期间，published_at 表示披露时间，available_at 表示该版本可用于研究的最早有证据时间，ingested_at 表示本地接收时间。保存报表类型、合并口径、单位、币种、字段、值、来源及 revision。公告仅有日期时记录时间精度并采用保守可用界限，不能假定开盘前已知。

PIT 查询要求 available_at <= as_of；对同一业务键选取该时点已可用的最新修订。缺乏披露证据的记录不能进入严格 PIT 查询。实际本地可见性研究还须限制 ingested_at。后续修订生成新版本，不覆盖旧事实。估值需记录价格时点、分母报告版本及计算规则。

## 版本与质量

不可变 manifest 包含版本 ID、父版本、schema、来源与许可引用、时间范围、证券与日历版本、复权口径、文件哈希、行数、质量报告和生成代码版本。研究固定 manifest、规则、公式、标的池及 as_of。检查重复键、OHLC 边界、价格单位、排序、日历、缺口及来源一致性。停牌缺行与缺失行情分别记录，零成交量不自动判错。失败记录隔离，不静默修复。
