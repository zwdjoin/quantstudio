# 数据供应商架构基线

本阶段仅设计，未启用任何真实 Provider。许可条件见 [许可矩阵](DATA_LICENSE_MATRIX.md)。

## 现状

`backend/src/pfrt/datasets/provider.py` 已定义 Provider 协议和 Authorization，未授权实现拒绝获取。现有 Store 使用 SQLite catalog、Parquet 快照及 DuckDB 查询，包含校验和、引用与恢复；现有模型限制 synthetic-m11 / project-test-only，不能直接作为生产接入。部分市场、主数据模块仍为本地 PoC 契约。现有权限字段和测试不能证明已获真实授权。

## 目标与职责

业务 Service → Provider Interface → Vendor Adapter → Normalization → QC → Immutable Dataset → Research / Backtest。

- MasterProvider、MarketProvider、FundamentalsProvider、CorporateActionProvider、CalendarProvider 各自声明能力、范围、版本和权限。复用现有协议的授权门禁，按需扩展，不复制金融计算。
- Adapter 负责认证、分页、限流、重试、原始语义及时间记录。凭证只从安全运行环境读取，不写日志。授权未核实或到期时拒绝请求。
- Normalization 显式转换单位和标识并保留来源；QC 独立检查质量，不掩盖缺失和修订。失败批次进入隔离区，不发布。
- SQLite 保存目录、许可引用、版本和研究引用。Parquet 保存不可变分区数据；DuckDB 只读查询。批量转换可评估 Polars，按性能测试决定是否引入依赖。
- 发布先写 staging、校验、持久化后原子提升，再登记目录；中断后核查孤立文件。保留版本及引用，恢复不得自动删除历史数据。
- 研究只接受固定版本与 PIT 参数，返回来源和质量状态。授权终止必须阻止访问，按合同处理原始数据、备份和派生品；许可要求与不可变设计冲突时停止发布并走经批准的处置流程。

## 接入边界

不改变现有 API、历史数据或存储。生产实现须隔离合成与授权数据，记录许可证据、适用数据域、有效期、留存与备份策略。仅在获得批准后开展有限样本质量比较。供应商切换需保留映射、差异报告和复现所需元数据；禁止静默回退或混合来源。
