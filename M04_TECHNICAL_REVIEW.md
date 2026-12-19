# M0.4 技术评审

继续v0.30/M0.3，未创建无关项目。独立运行M04-20261127T150048Z-877ff183；局部执行门禁PASS，总体BLOCKED，不作为产品验收或架构冻结。

本轮任务与原始REQ/TASK/TC/AC关联见M04_TRACEABILITY.csv；范围/依赖/验收见M04_PLAN.md。新增round4的统一指标状态机、数据发布、API、可配置回测、共享UI、独立Tauri构建/测试及唯一runs证据；round3指标入口转为兼容导入，历史实现及全部日志仍在Git/原目录。未改原始需求库和V0.10。

A实际运行A-20261127T150042Z-80551412：PASS，包含数值边界、M0.3黄金、M0.2门禁和流式hash相关存储/备份/恢复/损坏拒绝/新增版本保护。首次测试加载失败记录保留。完整DMG安装及千万行性能本轮NOT_RUN。

数据闭环为合成fixture→JSON标准化及质量校验→不可变Parquet→SQLite目录→DuckDB多业务键PIT→FastAPI→专业UI。合成标的包含报告期/修订/退市/停牌/缺价/复权与公司行动。真实数据供应商无授权BLOCKED。API独立断言：{'version': '097d6dbaff4f4de581edff1957c837dc', 'rows': 10000, 'fields': 31, 'ma': [None, None, 11.0, 12.0, 13.0, 14.0], 'final_nav': '1185.90', 'experiments': ['d9b4466fabde19e9379c3542', '834627bcde0dbf51bd05bc3a'], 'auth_rejected': True}。

逐项实际执行：{"core": "PASS", "indicator_benchmark": "PASS", "m03_regression": "PASS", "ui_build": "PASS", "api_contract": "PASS", "browser": "PASS", "native_build": "PASS", "native_run": "PASS"}。测试日志均在round4/runs/M04-20261127T150048Z-877ff183。指标性能、浏览器/原生原始采样与环境见M04_BENCHMARK_RESULTS.json，状态不是手填PASS。

浏览器：PASS；万行31字段、每秒后台1000行更新；全量排序、精确筛选、标的K线联动、后台MA、自选恢复、缩放逻辑区间、十字光标事件、断线重连和界面发起实验均由断言记录；排序10样本P95 175.42579200000046ms。RAF时延只代表调度观测，不是物理绘制。原生采样20，资源样本48，峰值宿主RSS 93929472字节；CPU/RSS环境/原始序列在结果中。原生完整鼠标/排序/筛选断言NOT_RUN，不能从Chrome外推。

最小回测接受配置与显式信号，无内置策略；下一交易日原始开盘成交，分离信号/成交时间，Decimal资金费用与持仓、停牌/上市/现金/整手/PIT/公司行动检查。独立人工参考：1000初始，Jan3买10@11费用1.10现金888.90；Jan8拆股成20股；Jan9卖20@15费用3，末值1185.90、收益18.59%、最大回撤0.11%。完整账本和锁定manifest/数据hash、指标/代码/规则版本保存在本次实验JSON，重复运行结果一致。实际市场涨跌停/复杂公司行动/完整PIT策略SDK不在已验收范围，未知规则拒绝。

缺陷和限制详见M04_QUALITY_FINDINGS.md；数据/API/指标/回测契约见round4/DESIGN_CONTRACTS.md；架构变更建议M04_ADR_PROPOSALS.md；权限见M04_PERMISSION_REGISTER.md。Chrome默认禁沙箱仅本地合成临时profile，不声明OS隔离通过。无真实账户、无不可信脚本、无实盘。

迁移影响：新增独立PoC数据目录，无生产schema迁移；旧calc/evaluate调用转统一m04.1语义，浮点路径变更需按版本重算，不能沿用旧指标缓存。历史研究依然锁定旧语义版本，未批量重写旧实验。所有已有失败/阻塞证据保留。当前闭环达到局部可评审后停止扩展，剩余项作为独立评审输入，不冻结架构。
