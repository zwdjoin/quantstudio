# M0.3 首批技术评审报告

本包为局部技术证据，完整门禁 **BLOCKED**；不是产品交付，不冻结架构。

## 需求、任务及修改
本轮授权M0.2收尾、M0.3-A准备、B专业组件、C指标；映射见TRACEABILITY_OVERLAY.csv，沿用原始REQ/TASK/TC/AC，不改原验收库。九份design草案供详细设计讨论，D仅设计。
M0.2收尾提交6ee8652，M0.3分支poc/m0.3-financial-core。原始V0.10及v0.20未写入。完整历史保存在继承仓库与review_exports。
修改：round3/core、ui、design、audit、results及阶段文档；round2/m02c的common/install_test/mixed_store/real_backup_validation/storage_extended/file_hash迁移分块哈希。

## 真实结果
- Python金融/安全/PIT/hash 15项通过；M0.2验收逻辑10项回归通过；Python编译通过。独立预期黄金值涵盖九类指标。
- TypeScript检查及Vite生产构建通过。候选组件版本固定于package-lock.json；安装审计0漏洞（当次npm结果）。
- Headless Chrome：PASS；10,000行31字段；1Hz更新1,000行；排序10次观测P95 184.95616700000028ms；筛选得到1行，workspace恢复 True。双RAF为调度观测，不是物理绘制时延。排序全量数据正确性和所有字段筛选组合尚无独立断言。截图ui.png可检查K线/MA叠加/十字光标；滚轮已触发但缩放倍率未独立断言。
- 原生启动：{'pid': 47157, 'alive_at_observation_end': True, 'metrics_observed': True, 'scope': 'native synthetic; no focus elevation; harness terminates owned process'}；原生遥测：LOCAL_OBSERVED。仅短时合成更新观测，不是全部交互/性能验收。
- 失败完整保留：默认npm缓存权限失败、初次缺依赖构建、Chrome沙箱启动失败、叠层canvas定位超时、原生缺图标构建失败。修正定位及图标后重跑，未删历史失败日志。

## 金融语义和兼容性限制
MA/EMA/REF/SUM/HHV/LLV可由受限AST解析；MACD/RSI/BOLL目前通过calc API。RSI简单窗口，不兼容通达信平滑RSI；EMA缺失重置。只声明INDICATOR_CONTRACT列明的子集。
前缀重算一致性已测；有状态增量未实现，未声称高效流式指标。合成PIT仅单业务键，不能取代真实供应商的可用时间/修订验证。公式资源预算/超长序列压力仍待补。

## 架构建议、迁移与未完成
沿用既定单体、后台、共享前端、Tauri候选和存储方向。新增代码均PoC，没有核心数据schema迁移、没有真实数据导入；哈希口径仍SHA-256。旧DMG与大规模存储端到端测试未重跑，分块迁移不可直接视为完整安装/备份回归通过。
继续验证：真实五类金融数据授权、跨平台、原生排序筛选/CPU/RSS/延迟、任务fencing租约与恢复、普通Web/原生认证分离实现、OS脚本隔离、升级后新增数据保护。未经隔离不启用研究脚本。真实交易禁用。

## 证据及复现
core测试：python3 -m unittest discover -s round3/core -v；UI：npm ci --prefix round3/ui（使用任务缓存），npm run build --prefix round3/ui；node round3/ui/test.mjs（独立临时Chrome profile）。实际脚本均保留audit和ui/test.mjs；输出/results。门禁以GATE.json为准。
仅项目内写文件和公开文档/依赖网络读取；权限登记见PERMISSION_REGISTER.md。技术依据：[Lightweight Charts](https://tradingview.github.io/lightweight-charts/docs/5.0)、[TanStack v8排序](https://tanstack.com/table/v8/docs/guide/sorting)、[RQData](https://www.ricequant.com/doc/rqdata/cli/manual)。公开API文档不构成数据授权。
