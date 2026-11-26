# 依赖与公共归属
核心依赖方向：平台/安全/质量 → 标的与数据 → 行情及基本面 → 统一指标与规则 → 筛选/因子/回测 → 组合/绩效/专业工具 → 自动化、知识、AI、报告；交易依赖账户、规则、授权、审计、风控，独立上线。
公共能力不重复建设：标的标识及日历归master；采集/版本/质量/PIT/查询/导入归datasets；指标归indicators；因子/实验归research；交易规则及成本归rules；绩效归performance；资金及持仓归portfolio；任务归jobs；事件/告警归events_alerts；知识检索归knowledge；报告归reports；AI模型及权限归ai/platform；备份、配置、日志、升级归platform。详细边界参见SYSTEM_ARCHITECTURE.md。CSV dependency_group 是领域归属提示，不是完整逐条依赖图。
