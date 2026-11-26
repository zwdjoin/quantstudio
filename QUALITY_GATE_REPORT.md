# 第二轮质量门禁
M0.2-A：PASS，证据round2/results/M02A_GATE_AFTER_LOCKS.json及M02A_AFTER_LOCKS_EXIT.json（退出0）；旧阻塞快照保留。
8项治理自测与63项基线最终复核均通过，见FINAL_GOVERNANCE_TESTS.json及FINAL_BASELINE_VERIFY.json。
完整POC-01：BLOCKED/退出2，见POC01_GATE.json/POC01_GATE_EXIT.json；完整POC-03：BLOCKED/退出2，见POC03_GATE.json/POC03_GATE_EXIT.json。局部PASS不代表完整PoC通过。
退出码0=所有必需项PASS，1=FAIL，2=BLOCKED/缺项/NOT_RUN，3=非法/重复证据。原始历史run.py未修改，第二轮使用独立gate.py。
Python完整依赖版本/SHA256锁、Node package-lock、Rust1.100工具链锁及Cargo.lock已保存。环境、缓存、真实数据/凭证类文件由.gitignore排除。
输入、预期、实际及REQ/TASK/TC/AC关联均有独立证据；不自动修改正式登记库或产品状态。
失败及阻塞证据永久保留；无失败用例被改成PASS，修复后生成独立运行结果。合成脱敏测试只证明覆盖样例，不证明任意秘密均可识别。
