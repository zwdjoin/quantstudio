# quantstudio

# PFRT 需求登记及总体架构评审包

入口：PRD.md → COVERAGE_AUDIT.md → MVP_SCOPE.md → SYSTEM_ARCHITECTURE.md → OPEN_QUESTIONS.md。

CSV均为UTF-8 BOM，可用Excel或其他表格工具读取。SOURCE_REQUIREMENTS.csv是来源登记（不是原始聊天导出），REQUIREMENTS.csv是规范候选，TRACEABILITY.csv是双向可查询关系，TASK_BACKLOG.csv及TEST_ACCEPTANCE.csv为未实施/未执行的任务与测试占位。groups.txt为转录数据，build.py为生成及内部结构检查脚本。AUDIT_COUNTS.json是生成时检查结果。

不要把本包当冻结的开发范围：01–05早期原文不可见；06–11人工转录未独立核对；助手建议部分以摘要保留；语义归并仅有限；条目优先级是初始候选标签；具体验收仍需逐条设计。架构仅供评审及技术验证，未创建金融业务代码。见COVERAGE_AUDIT.md。

## V0.10 增量入口
先读 AUDIT_V0.10.md 与 POC_REPORT.md，再读原 V0.9 需求及架构。新增 CSV 为审计覆盖层，原登记库未重写。运行 python audit_upgrade.py 及 python poc_checks.py 复核。未通过目标平台及完整PoC前不得宣称可正式上线。
