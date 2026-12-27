# QuantStudio 金融数据资产档案

日期：2026-12-27。代码核查基线：fd82559f7e7992e8757f97fc9f17c5a114bccb65（PR #108）。本文是历史成果索引，不替代本地验收回执、授权证据或运行时资产清单。

## 历史盘点
此前会话报告 TDX DAY 文件 12,285 个，导入 12,282 个，Raw 记录 30,108,169 条，分区 192 个，隔离记录 430,013 条；身份候选 7,720 个。上述数字为历史汇报值，本次未读取本地回执复核，不作为当前库存或正式验收依据。M1.9 汇报的 7 组研究范围、10 个证券区间均未通过准入；不得将 Raw 发布等同于 Standard 或严格 PIT 准入。

## 存储和程序索引
|资产|存储/入口|状态|
|---|---|---|
|TDX 原始文件|--local-day-source|本地授权范围，源文件不修改|
|Raw 行情|--local-day-root/tdx-raw/versions/*.parquet|内容寻址、不可变分区|
|Raw 元数据|同目录 catalog.sqlite|版本、分区、指纹、激活版本、导入事件|
|标准数据框架|--root/data，catalog.sqlite 与 versions/|框架存在，真实数据准入另行验证|
|用户配置|--root/preferences.sqlite|独立于行情|
|身份与事件|--local-historical-identity-store、--local-historical-event-dir|候选与证据需核验|
|研究快照|--local-research-snapshot-dir|独立目录|
|授权与日历|--local-source-authorization、--local-provider-config、--local-calendar-config、证据 bundle|私有配置|
|备份恢复|--local-backup-root、--local-restore-root|独立目录，实际备份需核验|

SQLite 管理元数据，Parquet 保存行情，DuckDB 执行分析。Raw 目录有 writer.lock、staging、versions；采用事务发布、哈希验证、单写者保护。孤立 Raw 分区只盘点，不自动删除。实际 Mac 绝对路径、当前激活版本、容量、备份日期、恢复验证、Worker 启用状态均待本机盘点，不猜测、不提交私有路径或行情。

## 必须登记的信息
|类别|字段及要求|现状|
|---|---|---|
|来源授权|source_id、提供者、获取方式、许可、允许用途、留存/分发权限、证据引用|部分实现；本地同意不等于供应商许可|
|原始文件|标识、大小、SHA256、获取时间、解析器版本、批次、结果|指纹和版本已有实现；逐字段完整性待查|
|字段语义|类型、偏移、单位、精度、缩放、证券类型、有效区间、验证证据|价格、量额、复权仍需验证|
|证券身份|稳定 ID、交易所、代码、类型、历史名称、上市退市、有效期及证据|候选不等于确认|
|时间|trade_date、event_time、published_at、received_at、ingested_at、revised_at、available_at|历史首次可用时间未闭环；禁止以导入时间替代|
|质量|记录数、重复、缺失、隔离原因、规则版本、核验结果|已有 Raw 质量机制|
|版本血缘|原始指纹、解析器、分区、数据版本、身份、日历、复权、研究快照|部分实现|
|研究准入|策略依赖、逐证券逐区间证据、许可、PIT、阻断原因|M1.9 已有框架，真实准入仍受阻|

## 恢复检查点
本机执行只读资产盘点，记录实际配置、版本、覆盖范围、行数、质量、磁盘占用、授权引用、最近成功任务、备份及恢复证据。缺失值明确 UNKNOWN，不补造。私有清单留在授权本地目录，Git 只保留脱敏架构与状态索引。复用现有目录和证据注册表，不另建重复事实源。

## 代码与既有文档
- [Raw 生命周期](../data-sources/M2.5/RAW_DATASET_LIFECYCLE.md)
- [本地真实 Raw 验证](../data-sources/M2.9/LOCAL_RAW_VALIDATION.md)
- [批量 Raw 导入](../data-sources/M2.9/TDX_BULK_RAW.md)
- [集成记录](../data-sources/M2.9/POST_MERGE_INTEGRATION.md)
- [DayStore](../../../backend/src/pfrt/datasets/day_store.py)
- [Store](../../../backend/src/pfrt/datasets/store.py)
- [服务入口](../../../backend/src/pfrt/market/serve.py)

后续设计见 [Data Operations](DATA_OPERATIONS_DESIGN.md)。
