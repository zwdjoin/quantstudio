# M2.9.1 Provider Raw ingestion

关联研发入口为 Issue #15。范围限于用户确认的本地 Raw 采集，不改变标准模型、PIT 或供应商授权状态。

## 代码与依赖

- ProviderRegistry / ProviderAccess 校验能力、read_local 和 retain_local；授权还要求 raw_retention_allowed。启停由本地设置控制。
- POST /api/v1/data-center/provider-imports 创建持久化任务；operation_id 是一次操作的幂等标识，网络重试应复用。UI 仅创建任务。
- Worker 调用 ProviderIngestHandler，复用 TaskQueue 的租约、取消、提交 fencing。
- DayStore 的 tdx-raw/catalog.sqlite 和 versions/ 保存独立的 Provider Raw 清单和不可变 Parquet。现有 TDX 活跃版本不改变。
- 清单记录请求、来源 SHA-256、授权证据摘要、分区哈希、前版本和水位。任务回执保存执行代次。备份、恢复和存储盘点包含这些分区。
- GET /api/v1/data-center/provider-versions 和 /{version}/lineage 提供版本与任务追踪。

## 范围和恢复

本地 CSV 与 SQLite 实现分页、独立行数核对和源指纹检查。拒绝重复业务键、重复游标、空的非末页、范围外记录、源文件变化和不支持完整性验证的 Provider。每页最多 16 MiB，最多 1000 页。原始字段以 JSON 保存在 Parquet 中，不自动映射金融字段。

首次全量创建范围基线。增量从上一水位的下一自然日开始，补缺以已覆盖范围的前一自然日为结束日期。这里的连续性仅表示请求区间连续，不代表交易日覆盖。空结果不推进水位。数据分区先落盘，清单、水位及任务回执在同一 SQLite 事务和队列提交守卫内更新。失败重试从头采集；提交后崩溃通过任务回执恢复。未引用分区仅报告，不自动删除。

## 使用

通过本地操作员配置启用 Provider，并显式配置本地 Raw 存储和 Worker。源配置须授权本地读取及原始保存。示例参数为 `--local-provider-config`、`--local-day-root` 和 `--enable-local-worker`。无需配置 TDX 来源即可运行 Provider Worker。配置文件和真实数据留在仓库之外。

## 限制

当前完整性验证适用于受信任的本地 CSV/SQLite 实现。其他 Provider 必须实现独立完整性和源指纹契约后才能导入。采集期间持有 DayStore 写锁，其他写任务串行等待或返回忙。尚无页级断点续采；失败重试重新读取。空结果不能证明无交易。所有金融单位及字段语义保持 UNKNOWN，标准发布和严格 PIT 关闭。测试使用合成数据，未验证真实供应商授权或真实行情。
