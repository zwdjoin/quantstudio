# 质量门禁
IN_PROGRESS：M0.2-A尚未全部通过；禁止运行M0.2-B。
局部测试与完整门禁分离：round2/gate.py，0=所有必需项PASS；1=FAIL；2=BLOCKED/NOT_RUN/缺项；3=证据格式错误。重复用例拒绝。
第一轮run.py忽略BLOCKED的旧退出行为保持原样作为历史证据，第二轮禁止沿用。
requirements-local.lock只锁已存在分析库；Node历史完整锁复制为reference，不冒充第二轮完整锁。Rust/FastAPI等依赖仍未锁定，locks门禁BLOCKED。
日志不收集环境变量/进程参数/真实数据，新增redact辅助与合成测试；尚未证明所有日志管线防泄露。正式登记库不自动更新。
真实自测结果见round2/results/GOVERNANCE_TESTS.json，基线复核见BASELINE_VERIFY.json。

实际执行：治理自测退出码0；基线复核退出码0；完整M0.2-A退出码2（BLOCKED）。独立分支：poc/m0.2-round2

## 依赖安装增量记录
Python依赖已在round2/.venv安装并按完整版本及SHA256锁定，pip check及导入通过。实际版本：{"fastapi": "0.128.8", "uvicorn": "0.39.0", "websockets": "15.0.1", "duckdb": "1.4.2", "numpy": "2.0.2", "psutil": "7.1.3"}。Rust安装成功：True，详细结果见round2/results/DEPENDENCY_INSTALL_SUMMARY.json。
旧环境检测为安装前事实，B01/B02安装缺失项以此增量记录为准；完整Tauri Cargo锁及第二轮前端工程仍待准备，M0.2-A继续BLOCKED，POC-01/03未执行。

依赖锁补齐后：M0.2-A完整工程门禁退出码0，证据M02A_GATE_AFTER_LOCKS.json/M02A_AFTER_LOCKS_EXIT.json。允许进入M0.2-B；不表示任何完整PoC或产品验收通过。旧BLOCKED快照保留。
