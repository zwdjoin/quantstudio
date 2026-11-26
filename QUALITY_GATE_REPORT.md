# 质量门禁
IN_PROGRESS：M0.2-A尚未全部通过；禁止运行M0.2-B。
局部测试与完整门禁分离：round2/gate.py，0=所有必需项PASS；1=FAIL；2=BLOCKED/NOT_RUN/缺项；3=证据格式错误。重复用例拒绝。
第一轮run.py忽略BLOCKED的旧退出行为保持原样作为历史证据，第二轮禁止沿用。
requirements-local.lock只锁已存在分析库；Node历史完整锁复制为reference，不冒充第二轮完整锁。Rust/FastAPI等依赖仍未锁定，locks门禁BLOCKED。
日志不收集环境变量/进程参数/真实数据，新增redact辅助与合成测试；尚未证明所有日志管线防泄露。正式登记库不自动更新。
真实自测结果见round2/results/GOVERNANCE_TESTS.json，基线复核见BASELINE_VERIFY.json。

实际执行：治理自测退出码0；基线复核退出码0；完整M0.2-A退出码2（BLOCKED）。独立分支：poc/m0.2-round2
