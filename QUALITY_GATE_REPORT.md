# 补测后质量门禁
M0.2-A仍PASS；原始63项基线不变；治理测试10项通过（新增Mac作用域不得冒充全平台的两项测试）。
- COMPLETION_MACOS_GATE_EXIT.json：退出0，POC-01-macOS。
- COMPLETION_FULL_POC01_GATE_EXIT.json：退出2，Windows/Linux NOT_RUN，完整全平台未通过。
- COMPLETION_POC03_GATE_EXIT.json：退出0，本轮软件故障注入与百万/千万合成规模范围。
原始POC01/03_GATE及旧BLOCKED快照保留。最新结论按COMPLETION_*读取。局部api_native_test资源NOT_RUN不伪造PASS，聚合使用同包原生专项资源证据。
退出码0=必需项PASS；1=FAIL；2=未完成/BLOCKED/NOT_RUN；3=格式非法/重复ID。禁止缺项自动通过，正式REQ/TASK/TC/AC和产品验收状态未修改。
依赖锁保持原样，未新增网络依赖；失败、TIME_WAIT误判及修复重跑结果保留。未完成原因及预防措施见INCOMPLETE_CAUSE_ANALYSIS_ROUND2.md。
