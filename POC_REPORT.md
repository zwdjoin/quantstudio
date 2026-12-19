# 技术可行性验证 V0.10
状态：局部原型验证，非产品验收。参考设备仍为 Apple Silicon 16GB。实际测试环境见 POC_RESULTS.json，全部使用合成数据。

## 九项完整 PoC 状态
|项目|当前证据|状态|下一验收条件|
|---|---|---|---|
|01 跨平台|Tauri 官方前置条件文档|仅文档|macOS ARM64、Windows x64、Web本地、Linux服务端实际安装启动及API契约测试|
|02 数据源|官方目录及供应商文档|仅文档|授权确认、真实样本、历史深度、退市及修订版本、费用和限额核验|
|03 存储|SQLite事务中断、文件哈希检查通过|部分|安装DuckDB/PyArrow，验证Parquet分区、不可变版本、并发读及崩溃恢复；断电和全量备份另测|
|04 图表|无实际前端构建|未执行|1万行行情表、图表缩放、快捷键和多窗口，目标机测P95与帧率|
|05 公式|MA(3)参考计算通过|部分|通达信受控解析器、函数测试、缺失/复权/预热规则及跨语言对照|
|06 回测|PIT查询与独立算例通过|部分|实际两类引擎、成交时序、费用、停牌、公司行为、复现测试|
|07 后台|任务唯一键及过期租约恢复通过|部分|真实进程停止/重启、检查点、外部副作用幂等、16GB资源限制、72小时稳定性|
|08 权限|无安全隔离实测|未执行|OS级文件/网络/进程隔离及拒绝越权测试，外部AI权限、凭证日志脱敏|
|09 升级恢复|SQLite在线备份通过|部分|跨存储一致性备份、迁移失败注入、版本回退与跨平台恢复|
额外：FTS5 trigram 中文三字查询通过，短词和语义检索未验证。

DuckDB、PyArrow、Polars 在本环境未安装；安装 DuckDB/PyArrow 尝试返回 No matching distribution found。未将 SQLite 或普通二进制文件试验当作 Parquet/DuckDB 试验。

## 证据和重跑
`python poc_checks.py` 输出实际检查 JSON。`POC_TRACEABILITY.csv` 仅链接局部证据，不改变任何正式测试状态。七项检查通过，不代表九项完整PoC任何一项已通过。回测算例为参考夹具而非实际引擎。

## 文档证据（2026-11-26查阅）
- Tauri: https://v2.tauri.app/start/prerequisites/ ; https://tauri.app/reference/webview-versions/ 。系统 WebView 差异必须测试。
- DuckDB: https://duckdb.org/docs/stable/connect/concurrency.html 。本项目继续采用独立查询连接、不可变Parquet及单一目录发布者，不引入远程写协议。
- Tushare: https://tushare.pro/document/1 ; https://tushare.pro/document/2?doc_id=122 。积分、修订标记及复权口径需核验。
- AKShare: https://github.com/akfamily/akshare 。接口库并非上游数据授权。
- 上交所: https://www.sse.com.cn/market/publicdata/ 。公开数据目录不等于批量采集许可证。
- 巨潮: https://www.cninfo.com.cn/ 。公告参考来源。
- 中债: https://indices.chinabond.com.cn/cbweb-mn/val/val_query_list?locale=zh_CN 。估值字段及使用限制须确认。

## 决策门禁
目前保留 Python + React/TypeScript + Tauri候选 + SQLite/Parquet/DuckDB候选；未冻结。可启动非生产PoC工程，不启动真实交易、全量采集或未验证的插件/脚本运行。数据源凭证只由用户在本地安全配置，不进入仓库。
