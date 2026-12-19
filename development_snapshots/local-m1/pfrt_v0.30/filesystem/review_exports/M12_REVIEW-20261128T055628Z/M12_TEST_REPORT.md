# M1.2测试报告（独立评审稿）

阶段状态：FAIL。没有授予新的正式模块验收。

正式新回归：15项，状态PASS；原39项：{'PASS': 38, 'ERROR': 1}。原退市夹具与新增因子期间契约冲突，原测试及断言绑定未改。当前有效数据验收已失效，旧验收事件和CENTER-20261128T043102Z-739be36f证据继续保留。

|检查|实际状态|
|---|---|
|m12_trace_governance|PASS|
|formal_new_15|PASS|
|decimal_display_order|PASS|
|original_39|FAIL|
|governance|PASS|
|history_protection|PASS|
|locked_builds|PASS|
|browser_built_artifact|PASS|
|native_webview_dom_interactions|PASS|
|evidence_source_binding|PASS|
|native_hardware_pointer_acceptance|NOT_RUN|
|native_exhaustive_process_attribution|PARTIAL_PASS|
|synthetic_terminal_independent_acceptance|BLOCKED|
|real_financial_quotes|BLOCKED|
|full_financial_correctness|NOT_RUN|
|product_release|NOT_RUN|

新测试绑定M12_REQUIRED_TESTS.json中的ID、AST定义哈希及执行断言数。源码指纹与当前树一致：True；原生二进制与构建证据一致：True。

浏览器完整交互断言：
- served built index exactly matches current dist (same frontend as Tauri)
- 10000 persisted instruments; 49994 persisted bars; two actual 10000-bar histories
- virtual rows bounded
- all 10000 rows ascending/descending sorting
- multi-column sorting full order
- exact filtering and selection/chart linkage
- SQLite watchlist/workspace restores after page restart
- watchlist group create/delete and member add/remove/reorder
- field configuration preserves independent code/name search
- 1000/10000 history range control and raw/anchor-adjusted views
- light/dark theme toggle
- crosshair callback and chart zoom range assertion
- real pointer drag moves visible chart range
- rapid selection and 3/10000-bar histories
- late response cannot replace current instrument
- network outage and authenticated reconnect
- actual backend process restart; browser must explicitly re-pair; SQLite workspace survives

原生WebView断言（受控DOM事件，不等同硬件指针验收）：
- authenticated native API; 10000 persisted instruments; actual 10000-bar Kline
- virtualized DOM
- all-row sorting
- filter and chart linkage
- transactional watchlist/workspace save
- native 3/10000-bar switching
- native chart zoom range
- native WebView crosshair callback (DOM events, not hardware pointer)

原生采样30次；环境macOS-26.6.2-arm64-arm-64bit，arm64，CPU逻辑数10。新出现的非子进程WebKit为时间关联，不能证明独占、穷尽归属，性能验收保持PARTIAL_PASS。

持久化规模：10000标的/49994日线/49994因子，2只各10000日线，其余9998只各3条。不是万只各万根或真实全市场数据。合成weekday日历不是真实历史交易所日历。
批量发布14.908秒；单条修订全快照重建17.227秒。独立数据查询每类15次；P95用nearest rank。无吞吐SLO或全市场性能通过宣称。

证据：
- trace_governance: docs/quality/m12-runs/M12-TRACE-1e5ef69ec424497ea24b1ee9a7a2b3e7/result.json
- current_source: 936c6a2fadfa8f014569e23790a3cf63194bd2fc51d8bd69bdb238f2133e0f51
- local_check: docs/quality/m12-runs/M12-CHECK-20261128T055029Z-81c04e5b/result.json
- browser: docs/quality/m12-runs/M12-20261128T051309Z-f52e829b/browser-2026-11-28T05-48-24-090Z/browser.json
- native: docs/quality/m12-runs/M12-20261128T051309Z-f52e829b/native-20261128T055035Z-30bae3/native.json
- build: docs/quality/m12-runs/M12-20261128T051309Z-f52e829b/build-0e78b797/build.json
- data_benchmark: docs/quality/m12-runs/M12-20261128T051309Z-f52e829b/data-bench-ea6ee8a1/benchmark.json
- data_regression: docs/quality/m11-center-runs/CENTER-20261128T055030Z-eb7a9c4f/result.json

原生图像：docs/quality/m12-runs/M12-20261128T051309Z-f52e829b/native-20261128T055035Z-30bae3/native.png

质量限制及迁移：新发布会拒绝原先允许的退市后因子；旧不可变版本仍可读取，未静默删除或改写历史数据。个人配置新建独立SQLite，不迁移至金融快照。Web后端重启需重新配对，原生凭证仅用于受控运行生命周期。

保留16项历史缺陷，不实现M1.3指标、估值或M1.5回测。真实供应商无授权BLOCKED；跨平台、签名安装、正式远程认证和产品发布未验收。全部失败与NOT_RUN保留；详见M12_QUALITY_FINDINGS.md。
