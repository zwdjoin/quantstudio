# 数据库结构维护与数据血缘

结构定义及已有业务表字典见 [DATABASE_SCHEMA.md](DATABASE_SCHEMA.md)，资产和运营边界见 [DATA_ASSET_BASELINE.md](../data-operations/DATA_ASSET_BASELINE.md) 与 [DATA_OPERATIONS_DESIGN.md](../data-operations/DATA_OPERATIONS_DESIGN.md)。本文描述工具覆盖范围和实际验证边界。

## 结构导出

独立运行 `scripts/export_database_schema.py`。Python 调用接口位于 `pfrt.datasets.database_schema`，包括 `inspect_sqlite`、`inspect_duckdb`、`inspect_parquet`、`inspect_parquet_root`、`inspect_manifest`、`source_schema`、`compare` 和 `render_markdown`。

```sh
python scripts/export_database_schema.py export --sqlite OFFLINE_SQLITE --format markdown
python scripts/export_database_schema.py export --duckdb OFFLINE_DUCKDB --output schema.json
python scripts/export_database_schema.py export --parquet-root PARQUET_DIRECTORY
python scripts/export_database_schema.py export --manifest MANIFEST_JSON
python scripts/export_database_schema.py source --model tdx-raw
python scripts/export_database_schema.py compare BEFORE_JSON AFTER_JSON --format markdown
python scripts/export_database_schema.py compare-source --model operations --sqlite OFFLINE_SQLITE
```

输出默认到标准输出。指定输出文件时只创建新文件，权限为 0600，不覆盖已有文件。JSON 文档包含格式版本和结构指纹，比较前校验指纹。指纹只覆盖脱敏后的结构，不是行情或文件指纹。导出文件本身仍应经人工检查后才公开。

SQLite 使用只读不可变连接、禁用受信任 schema，读取表、视图、索引、外键、列及 user_version。有非空 WAL 或 journal 时拒绝，以免忽略尚未检查点的内容或创建 sidecar。检测读取前后文件状态变化。DuckDB 使用只读连接并禁用外部访问；存在 WAL 时拒绝。在线数据库应由已有一致性备份流程产生授权离线副本。工具不会自动 checkpoint、迁移或修复数据库。

Parquet 仅检查 footer 和 schema，不查询行情行。目录检查分区键布局和不同 schema，分区值不输出，默认最多 10,000 文件。JSON Manifest 只输出结构及数据类型，动态键合并为通配符，嵌入记录标为不透明；数组及动态映射最多检查 32 个成员并标记抽样。单个 Manifest 上限 32 MiB。

SQL 原文、默认值和字符串字面量不输出。结构定义指纹也会去除字符串及双引号内容，所以不能依靠该指纹识别仅字面量变化的约束或视图。列、键、索引和类型变化仍可比较。未知或不安全的标识符拒绝导出。Schema 结构指纹和文件完整性校验各有不同用途。

## 源码对照

支持 `tdx-raw`、`store`、`task-queue`、`operations`。Raw 和通用 Store 从现有 DDL 常量生成内存参考库。任务队列及运营结构从对应初始化函数提取静态 CREATE 语句，在内存中生成参考结构。动态 ALTER 和旧版迁移不执行，其他模块尚不在源码比较范围内。输出的额外对象单独列出，必需对象缺失或变化时 `matches_required=false`。数据库整体版本升级须结合应用迁移记录审查。

## 关系和血缘

```mermaid
flowchart LR
  Source[本地源文件] --> Import[导入批次及事件]
  Import --> Raw[Raw 版本 Manifest]
  Raw --> Parts[不可变 Parquet 分区]
  Raw --> Catalog[SQLite Catalog]
  Catalog --> Publication[任务发布引用]
  Raw --> Evidence[授权与独立证据]
  Evidence --> Scope[研究范围快照]
  Raw --> Scope
  Scope --> Run[回测结果和交易记录]
```

SQLite 物理外键由工具按实际约束导出。Raw Manifest 与分区、任务与发布版本、证据与研究快照等属于应用层引用，不能当作数据库外键。研究快照、证据包和授权材料还可能以独立 JSON 文件保存。版本与有效期以其对应业务模型为准，不能用文件修改时间推导历史可用时间。

## 盘点分类

- 产品运行存储包括 Raw Catalog、任务队列、运营计划、质量报告、用户配置及研究结果。
- 通用 Store、Center 及实验行情各有自己的版本边界。实验和历史验证数据须依来源标识区分。
- 证据、信任锚、历史身份、公司行为、日历和 PIT 数据可能分散于 SQLite 或私有文件；是否存在及覆盖范围以本机授权目录的只读核验为准。
- 本工具不扫描用户目录寻找数据库。对每个获授权存储显式指定输入；原型和测试库不得混作真实产品资产。

## 一致性和恢复

数据库事务、写锁及版本发布沿用现有 Store 和 TaskQueue。数据库结构比较不改变任何数据，也不验证 Manifest 所引用文件的内容哈希。备份需覆盖 Catalog、Manifest、引用的不可变分区与证据，并遵守用途授权；恢复到独立目录核验引用和查询。导出结构不能替代备份、迁移或金融数据证据验收。
