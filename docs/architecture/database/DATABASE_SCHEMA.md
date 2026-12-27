# 数据库与存储结构档案

基线：fd82559f7e7992e8757f97fc9f17c5a114bccb65。2026-12-27。以下为源码核验的核心存储结构，不是本机数据库完整导出。代码与迁移为事实来源；未核验的模块不得视为不存在。总体资产和运行设计见 [资产档案](../data-operations/DATA_ASSET_BASELINE.md) 与 [运营设计](../data-operations/DATA_OPERATIONS_DESIGN.md)。

## 物理存储
- Raw：外部根目录 tdx-raw/catalog.sqlite、versions（内容哈希命名 Parquet）、staging、writer.lock。
- 通用 Store：应用 root/data/catalog.sqlite、versions/<version>/manifest.json 与 facts/actions.parquet（具体子类可扩展）。
- 实验行情：独立 experimental.sqlite，不等于正式 Standard。
- preferences.sqlite、local-day-tasks.sqlite 位于应用根目录；quality-reports.sqlite 位于 data 目录。
- 私有批量导入 ledger.sqlite、历史身份、事件、授权及研究快照单独管理。实际绝对路径、现存表和数据量须本机只读核验。

## SQLite 核心表字典
记号：PK 主键，UQ 唯一，NN 非空，FK 物理外键。未标 NN 不表示业务允许空。T=TEXT，I=INTEGER，R=REAL。JSON 载荷仍为 TEXT，不能误认为关系表。

### Raw Catalog（day_store.py）
|表|字段与约束|
|---|---|
|day_versions|version T PK, manifest T|
|day_parts|id T PK, metadata T|
|task_publications|task_id T PK, version T NN|
|day_active_version|id I PK CHECK(id=1), version T NN|
|day_version_events|event_id I PK AUTOINCREMENT, version T NN, task_id T, action T NN, at T NN|
|day_import_runs|run_id T PK, task_id T, execution_id T NN, generation I, worker_id T, state T NN, started_at T NN, updated_at T NN, source_fingerprint T, version T, details T NN|
|day_import_events|event_id I PK AUTOINCREMENT, run_id T NN, task_id T, execution_id T NN, generation I, worker_id T, state T NN, occurred_at T NN, details T NN|

### Provider Raw（provider_ingestion.py / provider_checkpoint.py）
|表|字段与约束|
|---|---|
|provider_raw_versions|version T PK, manifest T NN|
|provider_raw_heads|scope T PK, version T NN, watermark T NN|
|provider_raw_tasks|task_id T PK, version T NN, execution T NN|
|provider_raw_requests|request_key T PK, version T NN|
|provider_checkpoints|operation_id T PK, state T NN, seal T NN|
|provider_page_keys|operation_id T, row_key T, sequence I NN, PK(operation_id,row_key), index(operation_id,sequence)|
|provider_pages|operation_id T, sequence I, version T NN, cursor_hash T, PK(operation_id,sequence), UQ(operation_id,cursor_hash)|

### 通用 Store 与 Center（store.py / center.py）
|表|字段与约束|
|---|---|
|snapshots|id T PK, manifest T NN|
|refs|owner T, version T FK snapshots.id, PK(owner,version)|
|visible_versions|version T PK, kind T NN, created_at T NN DEFAULT CURRENT_TIMESTAMP|
|requests|id T PK, input_hash T NN, state T NN, version T|
|center_groups|global_version_id T PK, package_id T NN UQ, request_id T NN UQ, input_hash T NN, manifest T NN|
|center_group_members|global_version_id T NN FK center_groups, sequence I NN, version_id T NN UQ FK snapshots, PK(global_version_id,sequence)|
|center_group_requests|request_id T PK, input_hash T NN, global_version_id T NN, state T NN|
|center_group_reservations|package_id T PK, request_id T NN UQ, token I NN, lease_until R NN|
|center_group_refs|owner T NN, global_version_id T NN FK center_groups, PK(owner,global_version_id)|
|center_active_version|slot I PK CHECK(slot=1), version T NN, updated_at T NN DEFAULT CURRENT_TIMESTAMP|
|center_meta|key T PK, value T NN|

### 任务与其他独立数据库
|表|字段与约束|
|---|---|
|tasks|task_id T PK, idempotency_key T NN UQ, kind/payload/state/created_at/updated_at/next_attempt_at T NN, attempts I NN DEFAULT 0, lease_until T, cancel_requested I NN DEFAULT 0, error_code/result/progress/started_at/finished_at T, commit_started I NN DEFAULT 0, retry_of T|
|task_events|event_id I PK AUTOINCREMENT, task_id T NN, at T NN, state T NN, code T|
|source_settings|source_id T PK, display_name T NN, accept_new_tasks I NN, updated_at T NN|
|source_setting_events|event_id I PK AUTOINCREMENT, source_id/display_name T NN, accept_new_tasks I NN, at T NN|
|preferences|id I PK CHECK(id=1), revision I, body T|
|reports|id T PK, version/created_at/body T NN|
|experimental.versions|id T PK, manifest T NN|
|experimental.bars|version T NN FK versions.id, symbol/day/payload T NN, PK(version,symbol,day)|
|experimental.active|id I PK CHECK(id=1), version T FK versions.id|

任务索引 tasks_created_order(created_at DESC,task_id DESC)、tasks_state_lease(state,lease_until)。批量私有 ledger 有 meta、files、batches、verifications、quality_reviews、quality_files；其详细列由 tdx_bulk.py 管理。其他信任锚、时间凭证、访问审计、历史证据及研究存储尚需完整盘点。

## Parquet 数据字典
TDX Raw 固定列（DuckDB 逻辑类型，按顺序）：

|列|类型|语义|
|---|---|---|
|symbol|VARCHAR|文件证券标识，不等于稳定证券 ID|
|source_row|BIGINT|源记录位置|
|trade_date|UINTEGER|原始日期编码|
|open_raw|UINTEGER|原始开盘价|
|high_raw|UINTEGER|原始最高价|
|low_raw|UINTEGER|原始最低价|
|close_raw|UINTEGER|原始收盘价|
|amount_raw|FLOAT|原始成交额，单位未确认|
|volume_raw|UINTEGER|原始成交量，单位未确认|
|tail_raw|UINTEGER|尾部原始字段，不推断含义|
|quality|VARCHAR|质量标记，不等于正式准入|

分桶函数为 symbol 前两字符加数字部分 mod 64；ZSTD 压缩，分区文件以内容哈希标识。价格缩放须按证据和证券范围确认，不能全局默认。Provider 页使用 row_key VARCHAR、payload VARCHAR；字段语义不能由原始 JSON 自动推定。

通用 Store 基础 facts/actions 由 model.py 校验，Parquet revision 为 BIGINT，其余列 VARCHAR，保留十进制字符串及 ISO 时间。该基础模型只接受 synthetic-m11/project-test-only，不是正式真实财务数据许可。
- facts：instrument_id, period_end, statement, scope, field, value, currency, unit, source, published_at, available_at, revision。业务键为 instrument_id/period_end/statement/scope/field/source/currency/unit，revision 区分修订。基础字段 revenue、net_income、assets、liabilities、operating_cashflow；CNY，consolidated。
- actions：action_id, instrument_id, effective_date, available_at, source, currency, split_ratio, cash_per_share。action_id 与 instrument_id/effective_date/source 业务键分别唯一；有效日须在日历内。
- 查询按 available_at 截止，facts 选最新可用 revision；时间带时区并归一 UTC。历史首次可用时间证据仍需独立验证。

## 实体关系与血缘
```mermaid
erDiagram
  SNAPSHOTS ||--o{ REFS : FK
  CENTER_GROUPS ||--o{ CENTER_GROUP_MEMBERS : FK
  SNAPSHOTS ||--o| CENTER_GROUP_MEMBERS : FK
  CENTER_GROUPS ||--o{ CENTER_GROUP_REFS : FK
  EXPERIMENTAL_VERSIONS ||--o{ EXPERIMENTAL_BARS : FK
```
Raw manifest 到 day_parts/Parquet、task 到 publication、import run 到 events、provider scope 到 version 是应用层逻辑关联，不宣称存在 SQL 外键。数据血缘：源文件及指纹 → 导入批次/解析器 → Raw manifest/分区 → 证据与标准版本 → 研究范围快照 → 回测输入与结果。最后一段的实际覆盖需后续核验。

## 事务、迁移、恢复
Store 开启 foreign_keys 和 synchronous=FULL，先 staging 写入并 fsync，再 rename、目录 fsync、SQLite 提交；失败留下的未登记文件不得视为可见版本。TaskQueue 使用 WAL、FULL、busy_timeout、BEGIN IMMEDIATE、租约恢复及提交守卫。Center 以 center_meta.visible_versions_v1 迁移可见性索引；TaskQueue 用 PRAGMA table_info 检查并增补列。不能据此声称存在统一迁移框架或所有库共享 schema_version。备份应包含一致性目录和引用的不可变文件，恢复到独立新目录并核对哈希、完整性和查询；禁止直接复制活跃 WAL 数据库作为一致备份。实际恢复演练需本机完成。

## 自动维护
后续增加只读 Schema 导出：显式指定数据库和 Parquet 文件，SQLite mode=ro，提取 sqlite_schema、table_xinfo、foreign_key_list、index_list/index_xinfo、user_version；Parquet 仅提取 schema/footer，不扫描行情。默认不输出数据行、路径、凭据、私有指纹或可能包含敏感常量的 DDL；公开报告需审查。用合成库验证只读、缺失文件失败、复合键、索引、视图、迁移差异。程序已实现，见 [结构导出与比较手册](SCHEMA_TOOLING.md)。实际库有未提交 WAL 时拒绝检查，须使用授权备份得到的离线副本。

## 源码索引
以下链接固定在核验基线：
- [datasets/day_store.py](https://github.com/zwdjoin/quantstudio/blob/fd82559f7e7992e8757f97fc9f17c5a114bccb65/backend/src/pfrt/datasets/day_store.py)
- [datasets/provider_ingestion.py](https://github.com/zwdjoin/quantstudio/blob/fd82559f7e7992e8757f97fc9f17c5a114bccb65/backend/src/pfrt/datasets/provider_ingestion.py)
- [datasets/provider_checkpoint.py](https://github.com/zwdjoin/quantstudio/blob/fd82559f7e7992e8757f97fc9f17c5a114bccb65/backend/src/pfrt/datasets/provider_checkpoint.py)
- [datasets/store.py](https://github.com/zwdjoin/quantstudio/blob/fd82559f7e7992e8757f97fc9f17c5a114bccb65/backend/src/pfrt/datasets/store.py)
- [datasets/center.py](https://github.com/zwdjoin/quantstudio/blob/fd82559f7e7992e8757f97fc9f17c5a114bccb65/backend/src/pfrt/datasets/center.py)
- [datasets/model.py](https://github.com/zwdjoin/quantstudio/blob/fd82559f7e7992e8757f97fc9f17c5a114bccb65/backend/src/pfrt/datasets/model.py)
- [datasets/experimental_real.py](https://github.com/zwdjoin/quantstudio/blob/fd82559f7e7992e8757f97fc9f17c5a114bccb65/backend/src/pfrt/datasets/experimental_real.py)
- [datasets/tdx_bulk.py](https://github.com/zwdjoin/quantstudio/blob/fd82559f7e7992e8757f97fc9f17c5a114bccb65/backend/src/pfrt/datasets/tdx_bulk.py)
- [datasets/quality_reports.py](https://github.com/zwdjoin/quantstudio/blob/fd82559f7e7992e8757f97fc9f17c5a114bccb65/backend/src/pfrt/datasets/quality_reports.py)
- [market/task_queue.py](https://github.com/zwdjoin/quantstudio/blob/fd82559f7e7992e8757f97fc9f17c5a114bccb65/backend/src/pfrt/market/task_queue.py)
- [market/configuration.py](https://github.com/zwdjoin/quantstudio/blob/fd82559f7e7992e8757f97fc9f17c5a114bccb65/backend/src/pfrt/market/configuration.py)
- [market/serve.py](https://github.com/zwdjoin/quantstudio/blob/fd82559f7e7992e8757f97fc9f17c5a114bccb65/backend/src/pfrt/market/serve.py)
- [market/api.py](https://github.com/zwdjoin/quantstudio/blob/fd82559f7e7992e8757f97fc9f17c5a114bccb65/backend/src/pfrt/market/api.py)
