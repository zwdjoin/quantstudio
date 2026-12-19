# PFRT 技术验证执行计划

范围：本次用户明确授权的 M0 合成数据 PoC；不实施 M1 业务、不修改原始需求库、不冻结 ADR。依据 AGENTS、PRD、SYSTEM_ARCHITECTURE、MVP_SCOPE、COVERAGE_AUDIT、OPEN_QUESTIONS、AUDIT_V0.10、两份需求追踪 CSV 及既有 PoC 证据。旧 Linux 结果保留，本次为 Mac 独立证据。

依赖：Apple Silicon 16GB、Python 3.9、Node、Chrome；Python 依赖固定在 poc/requirements.txt，JS 依赖由 package-lock.json 锁定。Cargo/Rust 缺失，Tauri 仅候选壳脚手架，不声称运行通过。无需真实数据凭证。

按 01→03→04→05→06→07→08→09 执行；02 无授权阻断。后端脚本按此编号登记，浏览器脚本单独补 01/04。测试仅临时合成数据；资源压力仅分配96MiB，守护阈值64MiB。可信隔离探针不得替换为第三方脚本。

|编号|输入与验收条件（局部探针）|依赖|
|---|---|---|
|01|React→HTTP→独立Python，schema=1；缺认证401、恶意Origin403|Node/Chrome/Python；原生门禁另测|
|03|100000行Parquet，4并发12查询；count100000,sum14950000；提交前进程退出目录不可见|DuckDB/SQLite/本地文件系统|
|04|10000行情、40可见行、最多500合成K线；60排序样本P95≤1000ms；120帧观测60fps目标|浏览器；非正式冻结负载|
|05|MA3预热与缺失均为空；黄金[空,空,2,空,空,空,6]；NumPy及逐点一致|NumPy；语义为PoC候选|
|06|披露前空，修订10→9，未知可用时间排除；两根K线手算现金889、净值1009|SQLite；合成规则版本|
|07|真实进程退出后重跑，4执行者同事务效果只记1次；内存超过64MiB终止|SQLite/进程RSS|
|08|可信探针对合成文件写入、网络绑定均拒绝；API越权拒绝|macOS sandbox-exec；未证明通用沙箱|
|09|目录恢复哈希及完整性相等，DDL中断回滚，升级后恢复旧快照|03输出；单写者静止备份|

完整关卡仍依照 SYSTEM_ARCHITECTURE 第11节；局部 PASS 不改变正式 TC/AC 状态。每个用例输入、预期、实际、耗时和采样RSS记录于 JSON；BLOCKED 无运行测量，以 null 表示，绝不补零。完整未覆盖项见 BLOCKERS。

复现：
```sh
python3 -m venv poc/.venv
poc/.venv/bin/python -m pip install -r poc/requirements.txt
npm ci --prefix poc
npm run --prefix poc build
poc/.venv/bin/python poc/run.py
node poc/browser-test.mjs
python3 poc/report.py
```
受限宿主可能禁止端口、进程枚举及嵌套sandbox；原始失败保存在 INITIAL_SANDBOX_RESULTS。运行需要允许 loopback 与可信负向隔离探针；不需要管理员、真实账户或密钥。脚本返回非零表示局部失败；返回零不代表全部门禁通过。浏览器脚本依赖 macOS Chrome 实际路径，Windows/Linux需显式适配。
