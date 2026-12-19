# M1.2收尾报告

自动收尾检查PASS；整体PARTIAL_PASS。DATA已恢复当前有效验收，合成行情终端独立验收仍等待人工原生记录与评审。未进入M1.3。

执行源码指纹：9d87ea39c99289f15a06dcafcb6b0cc1bb5169c2ab2fbce9be759f040e2f89cc。测试契约：M12-FINANCIAL-CONTRACT-2。Git前序基线865408a，当前收尾分支codex/m1.2-closeout。

迁移保留原39项目标及所有既有金融断言；同步清理退市后行情与因子。v1的38 PASS/1 ERROR、旧绑定、旧源码、历史验收没有覆盖。v2金融51项PASS，原15项行情全保留，扩展后20项PASS（与金融套件重叠8项）。独立负向、旧版本哈希、PIT聚合、精确上限/显式分页、总时限及验收失效策略均有真实执行证据。

DATA独立验收：CENTER-20261128T070501Z-40fed102，accepted_at=2026-11-28T07:06:03.506321+00:00，当前指纹=f27259a7f1f8ec389457b7e2f6bc3aa4bfcc9b8c430d3d76cb6df893608d6d6d。这是新事件，不是沿用旧记录。

|门禁|状态|
|---|---|
|data_center_current_acceptance|PASS|
|financial_data_v2|PASS|
|formal_api_and_market_tests|PASS|
|production_browser_interactions|PASS|
|review_browser_interactions|PASS|
|native_webview_interactions|PASS|
|native_manual_acceptance|NOT_RUN|
|performance_comparison|PASS|
|resource_observation|PARTIAL_PASS|
|synthetic_terminal_independent_acceptance|BLOCKED|
|real_data_authorization|BLOCKED|
|full_financial_correctness|NOT_RUN|
|product_release|NOT_RUN|

实现与验证：
- Decimal精确键预计算并缓存；完整排序结果和独立大数/小数黄金值一致。
- DuckDB执行历史时点/修订选择、计数和最新历史报价聚合，完整结果与原Python方法一致；保留完整性缓存失效及文件变更拒绝。
- 正式构建无__PFRT；独立正式构建交互通过。review构建仅为附加观测，原生DOM事件不冒充人工硬件。
- 八次导航离开/返回验证图表恢复与活动实例归零/恢复；迟到请求测试等待真正的请求发出后再切换。
- 自选/工作空间事务、原始/复权绘图值、停牌空价与缺失无记录、后台进程重启及Web重新配对都有实际断言。

本轮新增失败均保留：时限测试短sleep/None替身不稳定，改为受控阻塞及有效返回，并增加响应发送前的总时限检查；公司行动PIT更正在LIMIT后过滤造成漏记录，已加独立复现及修复；新不可变版本测试首次人工计数12应为13；首次迟到请求测试前置状态未切换导致没有待取消请求，调整驱动后重新执行；没有删除断言或改FACTOR_LISTING_PERIOD。

数据规模：10000标的、49993条真实持久化合成日线、49994因子；两只各10000根；INS_SYN_00002含停牌及缺失专项夹具，其余标的大多3条。不是真实全市场历史。基准与派生版本均保留且旧文件哈希一致。

聚合P50：1648.967 → 113.846 ms；P95：2442.541 → 141.072 ms。
排序P50：61.700 → 4.750 ms；键构建另需27.283 ms。完整样本、RSS及限制见M12_BENCHMARK_DELTA.json。

原生30次采样；macOS-26.6.2-arm64-arm-64bit，arm64，逻辑CPU=10。XPC归属有局限，资源观察PARTIAL_PASS。人工NOT_RUN，操作说明在M12_MANUAL_ACCEPTANCE.md。

迁移影响：新发布拒绝不合法因子，旧不可变文件不自动改写，也不据此宣称旧契约的全部数据已按新契约重新验证。个人配置独立SQLite，金融快照不包含自选。真实提供商无授权BLOCKED；保持16项历史缺陷编号及复现记录，不关闭指标/回测等后续缺陷。

已停止扩展。分区不可变文件与增量发布仍是正式后续任务；未取消原始需求，未冻结全产品架构。

证据索引：
- local_check: docs/quality/m12-runs/M12-CHECK-20261128T070459Z-71c31c5d/result.json
- production_browser: docs/quality/m12-runs/M12-CLOSEOUT-20261128T064349Z-6aa6b3a3/production-1795849627326/production.json
- review_browser: docs/quality/m12-runs/M12-CLOSEOUT-20261128T064349Z-6aa6b3a3/browser-2026-11-28T07-08-06-427Z/browser.json
- native: docs/quality/m12-runs/M12-CLOSEOUT-20261128T064349Z-6aa6b3a3/native-20261128T070932Z-1c8f0f/native.json
- build: docs/quality/m12-runs/M12-CLOSEOUT-20261128T064349Z-6aa6b3a3/build-19be98a2/build.json
- aggregate_benchmark: docs/quality/m12-runs/M12-CLOSEOUT-20261128T064349Z-6aa6b3a3/bench-final-f897c82f/aggregation-benchmark.json
- sort_benchmark: docs/quality/m12-runs/M12-CLOSEOUT-20261128T064349Z-6aa6b3a3/bench-final-f897c82f/sort-benchmark.json
- data_regression: docs/quality/m11-center-runs/CENTER-20261128T070501Z-40fed102/result.json
- trace: docs/quality/m12-runs/M12-TRACE-3d2c7c33ac3a40c68d777e9475374e2e/result.json
- native_snapshot: docs/quality/m12-runs/M12-CLOSEOUT-20261128T064349Z-6aa6b3a3/native-20261128T070932Z-1c8f0f/native.png
- production_snapshot: docs/quality/m12-runs/M12-CLOSEOUT-20261128T064349Z-6aa6b3a3/production-1795849627326/production.png
- browser_snapshot: docs/quality/m12-runs/M12-CLOSEOUT-20261128T064349Z-6aa6b3a3/browser-2026-11-28T07-08-06-427Z/browser.png
