# M2.2 研发恢复记录

## 基线与集成

从 M2.1 合并提交 3a0542d 开始。数据库结构、因子策略、金融证据分别通过 [#112](https://github.com/zwdjoin/quantstudio/pull/112)、[#113](https://github.com/zwdjoin/quantstudio/pull/113)、[#114](https://github.com/zwdjoin/quantstudio/pull/114) 合并。集成分支补充运营任务依赖、超时与通知、结构查看、因子工作台和回测绩效分析。

## 验收边界

本机只读核验已有 Raw 资产和增量扫描。金融专项的有限真实研究范围仍被证据缺口阻断。未授权的真实备份未执行，备份恢复测试使用隔离数据。详细金融证据及指纹保存在仓库外。

## 恢复方法

先核对各 PR 与集成 PR 的 CI 和合并提交。运行后端 acceptance 测试及 Web 构建和 HTTP 测试。真实研究须重新按证券、日期和依赖评估证据，禁止据测试数据开放准入。运营任务恢复及限制见 [运行手册](../../architecture/data-operations/DATA_OPERATIONS_RUNBOOK.md)。
