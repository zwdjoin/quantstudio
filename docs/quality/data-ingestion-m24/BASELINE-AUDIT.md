# M2.4.1 后端基线审计

审计基线 main `45b6930c93e1cdd6d4acae25a3e3c85f0c7abe8e`。通过 Git 远端引用和 GitHub main 提交核对。开放 PR 包含历史独立工作，未合并或引入其实现。审计读取源码、现有架构与测试；不重新扫描或写入真实行情。本次未验证本机常驻服务状态。

## 能力矩阵

| 能力 | 状态 | 实现与限制 |
| --- | --- | --- |
| Data Operations | 部分实现 | `datasets/data_operations.py`、`pfrt.data_operations` 提供独立 CLI，配置、任务、状态、计划与授权门禁。需外部进程管理保持运行 |
| Schema | 已实现工具 | `datasets/database_schema.py` 和导出脚本支持只读结构及比较；不自动迁移，不验证行情内容 |
| TDX 增量 | 已实现本地路径 | `day_store`、`update_handler` 按内容扫描，旧版本保留，写后核验；当前变化计划按位置统计修订 |
| Provider | 部分实现 | `registry`、`provider_access` 支持 CSV、SQLite 和交易所计划预览；无已运行的远程 API 或统一多源调度 |
| Provider 导入 | 已实现有限路径 | `provider_ingestion`、`provider_checkpoint` 对支持指纹及完整性验证的本地源发布 Raw；稳定游标才支持页级续传。API 任务入口与运营 CLI 调度尚未统一 |
| Worker | 已实现 | `market/worker`、`worker_process` 提供租约、重试、取消、超时及可信任务子进程；通用 Worker 隔离需调用方启用 |
| Scheduler | 部分实现 | `Scheduler.tick` 由 CLI Worker 调用，仅每日 TDX 同步与依赖质量任务；无文件事件、远程定时拉取或交易日历调度 |
| 质量和隔离 | 部分实现 | `day_quality`、`quality_reports` 和 Raw 标记覆盖结构与质量；缺口刷新不等于补证，金融语义和全域问题闭环仍需完善 |
| 证据和授权 | 部分实现 | `provider.py`、`UsagePolicy`、`evidence_registry`、`trust_registry` 分层使用；配置声明不等于独立签署证据 |
| 数据源配置 | 部分实现 | 本地操作员配置及引用，Provider 能力和用途分别核查；远程凭据安全解析、刷新及配置版本审计待建 |
| API | 已有受控入口 | `market/data_operations.py`、`market/api.py` 复用任务和目录；认证、来源权限及路径边界仍按现有接口执行 |
| Standard / PIT / 研究 | 独立门禁 | 现有研究范围和快照可评估，Raw 成功不开放标准或真实研究 |

## 运行验证与限制

现有自动测试覆盖本地 Provider 导入、检查点、任务恢复、增量和子进程。测试使用生成数据，不能证明远程供应商或当前真实资产已验收。历史 M2.3 的真实研究 8/8 BLOCKED 仅对应当时报告。真实 Raw 未写入，本轮不刷新历史统计。

## 缺口分类

- 可自主实施 只读 Provider 能力诊断、来源分层健康结果、变化计划和缺口报告，复用现有入口。
- 需要外部证据 远程 API 许可、用途授权、历史字段及时间证据。
- 需要用户决定 常驻服务安装方式、运行频率、凭据管理方案和任何真实库迁移或新增采购。
- 运行边界 不将公开计划认作实际开市；授权配置缺失时拒绝数据操作；当前任务不启动真实任务或常驻服务。

## 对照入口

[运营设计](../../architecture/data-operations/DATA_OPERATIONS_DESIGN.md)、
[运行手册](../../architecture/data-operations/DATA_OPERATIONS_RUNBOOK.md)、
[Schema 工具](../../architecture/database/SCHEMA_TOOLING.md)、
[Provider 适配](../../architecture/data-providers/PROVIDER_ADAPTERS.md)、
[数据生命周期](../../architecture/data-ingestion/DATA-LIFECYCLE.md)。

## 验证与恢复检查点

本地运行架构文档链接及阶段检查、M2.1 运营、M2.3 Provider 与 Worker、Provider 导入和检查点测试，47 项通过。FastAPI 生命周期弃用警告仍存在。未执行真实数据接入或启动常驻进程。

下一步在独立后端分支复用现有 Provider 诊断，保持只读、脱敏及独立用途授权。多源调度、远程 API 凭据、数据库迁移和常驻安装须按开发计划逐项评估。UI 由独立会话负责。
