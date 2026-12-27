# 存储设计与实体差距

逻辑实体映射到现有实现，优先扩展契约。以下为代码中的物理对象或内存配置，不能视为已对用户在线数据库做迁移。

| 逻辑实体 | 当前归属 | 差距 |
| --- | --- | --- |
| DataProvider / ProviderCapability | Registry 内存注册及本地配置 | 没有统一持久化能力目录 |
| ProviderConfiguration | 本地操作员配置 | 版本化配置与变更审计待补 |
| Provider Credential Reference | Registry 的 credential_ref 别名 | 没有远程凭据解析器 |
| DataSourceSchedule | 队列库 ops_schedules | 仅每日 TDX，非多源计划 |
| IngestionJob / IngestionRun | tasks、task_events、day_import_runs、day_import_events | 通过任务和导入记录关联 |
| IngestionCheckpoint | provider_checkpoints、provider_pages、provider_page_keys | 仅支持稳定游标的 Provider |
| IngestionFileLedger | DayStore Manifest 文件指纹及分区 | 文件级变化存在，统一修订差异待补 |
| DatasetVersion | day_versions、day_parts、day_active_version、task_publications；provider_raw_versions、provider_raw_heads | 两条发布路径需明确引用边界 |
| DataQualityRun / Issue / Quarantine | DayStore 质量标记、quality_reports、既有隔离记录 | 全域统一问题目录待补 |
| ProviderFieldMapping | TDX 候选映射与独立语义证据模型 | 缺统一版本化映射契约 |
| ProviderAuthorization | Authorization、UsagePolicy、独立证据注册 | 各用途及证据可信度需分别检查 |

SQLite 事务和存储锁保护目录头，内容寻址 Parquet 不覆盖旧版本。Manifest 引用为应用层关系，不能当作物理外键。DuckDB 用于查询和批量写分区，不作为多个进程共享写库。结构工具见[Schema 工具](../database/SCHEMA_TOOLING.md)。

不为逻辑实体一次性建表。若后续确需持久化新字段，先给出迁移、兼容、回退与备份方案并完成授权。当前方案不改变真实 Raw、现有版本或物理数据库。
