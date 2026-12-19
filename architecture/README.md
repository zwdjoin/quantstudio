# QuantStudio 正式总体架构基线 V1.0

**候选 · 待独立评审**。面向长期本地多资产研究，允许按边界拆任务。未批准发布、实盘或任何外部数据接入。仅新增架构资料，不改变原需求、工程运行、门禁或历史验收。

## 阅读路线

1. [证据与冲突](SYSTEM_OVERVIEW.md) → [系统上下文](SYSTEM_CONTEXT.md) → [逻辑架构与五张图](LOGICAL_ARCHITECTURE.md)
2. [技术权衡](TECHNICAL_ARCHITECTURE.md) · [16 项决策](ARCHITECTURE_DECISIONS.md) · [模块边界](MODULE_ARCHITECTURE.md) · [接口](INTERFACE_CONTRACTS.md)
3. [金融数据](DATA_ARCHITECTURE.md) · [数据库与发布](DATABASE_DESIGN.md) · [计算及公式](FINANCIAL_COMPUTING_ARCHITECTURE.md) · [量化研究](QUANT_RESEARCH_ARCHITECTURE.md)
4. [交易](TRADING_ARCHITECTURE.md) · [AI](AI_ARCHITECTURE.md) · [UI](UI_ARCHITECTURE.md)
5. [部署恢复](DEPLOYMENT_ARCHITECTURE.md) · [安全与质量](SECURITY_ARCHITECTURE.md) · [性能](PERFORMANCE_ARCHITECTURE.md) · [风险及待决](ARCHITECTURE_RISKS.md)
6. [MVP 工作包](MVP.md) · [追踪覆盖层](TRACEABILITY.csv) · [结构检查](check.py)

## 后续开发约定

先查原 [来源](../SOURCE_REQUIREMENTS.csv)、[规范候选](../REQUIREMENTS.csv)、[映射](../TRACEABILITY.csv)、[任务](../TASK_BACKLOG.csv) 和 [测试验收](../TEST_ACCEPTANCE.csv)。覆盖层按原 owner 映射主责任域，QUANT 拆因子和策略，PORT 拆账本与交易，工具归 UI 入口、计算归定义域。CONTRACT 指责任端口族，具体操作详设时再分。跨域需求须在任务中列出调用方和依赖，不能据此认定语义已逐条确认。

2642 条来源关联 2606 条候选，按规范状态分为用户确认转录待复核 1724、摘要待核 544、助手建议 241、安全候选 97。混合来源保留全部标签。结果列继承原 AC 登记，历史局部测试另见证据对照。RELEASE 为 UNASSIGNED，实际发布时以 AC、run_id、源码指纹、证据路径及 release_id 追加独立记录。未指派不代表需求取消。

仓库根运行 `python3 architecture/check.py`（Python 3.9+）。检查来源双向关系、归属、任务测试验收编号、追踪再生成一致性、模块依赖无环、图边、ADR 与本地链接。仅在复核映射后用 `--generate` 更新覆盖层。此检查不执行产品测试或 Mermaid 渲染。
