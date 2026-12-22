# Level 2B：500 万行合成分区原型实施设计

状态：原型开发中；尚未实现、尚未验收  
基线：Level 2A 合并提交 `cb8b4c808e27e576f8792c58655531c814156d98`  
关联：Issue #54、Issue #32、总入口 #15

## 1. Level 2A 的关键工程发现

Level 2A 的 1m 单分区 Center 导入中位数约 71 秒，峰值 RSS 约 3.74 GB。当前 `build_payload` 和 `Center.publish_request` 使用大规模 Python dict/list 载荷，不能直接用于 5m 原型；简单将五个 1m payload 依次调用现有发布方法会生成五个逻辑版本，无法提供一个全局原子版本。

因此 Level 2B 必须验证两个新能力：
- **有界内存分区生成/导入**：不能先构造完整 5m Python 对象；固定 seed 可按分区和行范围重放。
- **全局版本协调器**：多个不可变分区归属于一个逻辑版本，只有全部验证通过才在目录事务中对查询可见。

本原型与现有 Center 正式单数据集 API 隔离，不改变 `MAX_ROWS` / 每 dataset 1,000,000 行门禁。

## 2. 目标架构

```text
Fixed-seed generator
  -> package manifest (PREPARING)
  -> partition writer (<= 1,000,000 rows each)
  -> per-partition immutable Parquet + SHA-256
  -> partition validator
  -> global key/quality validator (bounded-memory external sort/index)
  -> group coordinator
  -> one SQLite catalog transaction:
       global version + group manifest + all partition references
  -> query resolves global version -> verified partition set
```

建议在独立模块/临时 catalog 中先实现 `PartitionGroupCoordinator`，不要先侵入现有 `Center.publish_request`。若证明可行，再设计向 Center 的兼容接入和迁移方案。

## 3. 身份与 Manifest

全局 manifest 至少包括：
- `format_version`、`package_id`、`global_version_id`、`request_id`。
- `source_commit`、`schema_version`、`schema_fingerprint`。
- `classification=synthetic`、generator version、seed、生成参数。
- `expected_rows=5_000_000`、`partition_count`、每分区最大行数。
- 分区有序列表：`partition_id`、`sequence`、`row_count`、`primary_key_min/max`、`sha256`、`bytes`、质量统计、生成器起止 ordinal。
- 全局质量汇总及每个计数的对账规则。
- 状态与校验记录。

`package_id` 应由规范化的逻辑数据描述和固定生成参数确定；`global_version_id` 是发布后不可变的逻辑版本标识。不得将运行时间或随机 UUID 混入可复现 package identity；运行请求 ID 与数据身份分离。

## 4. 有界内存生成与分区

- 以固定 seed + 全局 ordinal 计算每条合成记录；分区可以独立生成并可重放。
- 生成器输出迭代器/批次，不返回 5m Python list。
- 每分区最多 1,000,000 行，默认 5 个分区；分区边界按稳定 ordinal 定义。
- 使用 Arrow RecordBatch / ParquetWriter 或等价流式写入；控制 row-group 大小和压缩策略。
- 生成期间记录精确 row_count、主键边界、哈希、字节数和质量计数。
- 每个分区写入临时目录，fsync 后原子提升为不可变对象；失败分区不被 manifest 标记为 VALIDATED。

## 5. 全局校验

分区局部检查：
- 行数、schema fingerprint、hash、字节数。
- 分区内完整主键唯一。
- 主键范围与声明范围一致。
- 来源分类固定为 synthetic。

跨分区检查：
- partition sequence 恰好覆盖 `1..N`，无缺失/重复/混包。
- 所有分区 schema fingerprint 一致。
- 全局总行数等于分区行数之和并等于 5m。
- 全局主键唯一：必须通过外部排序或磁盘索引实际验证，不能只用 min/max 推断。
- 质量计数逐项相加并与全局记录数对账；unknown unit / unknown PIT 不可升级。
- 分区哈希在验证和提交前复核，避免 TOCTOU。

外部排序/索引必须限制内存、临时磁盘并可中断恢复；记录其资源成本。

## 6. 原子发布与故障语义

建议独立 SQLite 表（具体 DDL 由实现确认）：
- `partition_groups`：package/version/request、expected_count、expected_rows、state、manifest_digest、lease/fencing generation。
- `partitions`：partition_id、group_id、sequence、path、hash、rows、schema fingerprint、state、attempt/error。
- `published_versions`：global_version_id、group_id、manifest、published_at。
- `active_versions`：可选的 dataset -> global_version 指针。

状态机：
`PREPARING -> PARTITIONS_VALIDATED -> GLOBAL_VALIDATED -> PUBLISHED`；
失败可进入 `FAILED` 或 `ABORTED`，但绝不变成可查询版本。

原子性要求：
- 分区文件可先独立持久化，但未发布的 group 不可被普通查询解析。
- 全部校验后，在一个 SQLite 事务内再次核对 group 状态、分区集合、hash/row counts、fencing generation，并插入 published version 与所有引用。
- 查询只通过 `published_versions` 的已提交记录解析全局版本。
- commit 前崩溃：无可见版本，可校验并续跑。
- commit 后应答前崩溃：幂等重试返回同一个 global_version_id。
- 并发/过期 worker：使用 compare-and-swap 状态与 fencing token；只检查 lease 时间不足以阻止 stale worker 提交。

## 7. 查询与 PIT

- 查询必须绑定单一 global_version_id，不能跨版本拼接。
- 从全局 manifest 得到已验证分区集合，按日期/证券元数据选择候选分区。
- 对候选分区执行相同 PIT cutoff、revision 选择和主键排序；合并结果必须有全局确定性顺序。
- 分区裁剪只用于减少 I/O，不得漏行；用无裁剪参考查询对比结果。
- 未知 available_at 的记录在严格 PIT 查询中 fail closed。
- 初期可先实现扫描所有分区的正确性版本，再实现基于 manifest 的裁剪优化。

## 8. 备份、恢复与回滚

备份单位是完整 global version closure：global manifest、所有分区对象、schema fingerprint、hash、质量摘要及目录引用。恢复到隔离新目录，先验证所有分区和全局唯一性，再在单一事务内发布恢复版本。回滚只原子切换 active version pointer；不得修改旧分区或旧 manifest。

## 9. 最小可运行原型顺序

1. 生成 5m 流式合成记录并写出五个 <=1m Parquet 分区；证明内存上限稳定。
2. 生成/验证 manifest、哈希、schema 和分区状态。
3. 实现全局外部排序/去重和质量对账。
4. 实现 SQLite group coordinator 和原子可见性。
5. 实现故障注入、重启恢复、幂等和 fencing。
6. 实现全局查询与 PIT 对照。
7. 实现完整备份、恢复、回滚。
8. 三次独立 benchmark 和独立审查。

每一步先在独立临时目录和合成数据上通过，再扩大测试范围。禁止通过放宽现有 Center 上限绕过分区协调问题。

## 10. 完成定义

本文件仅为实施设计，不表示功能完成。只有 Issue #54 中全部验收项通过、CI 成功、独立安全/数据正确性审查通过，并形成性能报告后，才能声称 Level 2B 原型完成。正式 Center 多分区支持仍需另行设计、迁移兼容评审和产品验收。
