# 阶段独立验收记录

## 结论

真实历史数据验收为 BLOCKED。未提供可核验的许可、官方格式证明、逐行历史可用时间、交易日历和公司行为覆盖证明。实际新增真实记录 0 条，真实证券和日期覆盖 UNKNOWN。未对用户真实行情执行独立交叉核验。

| 项目 | 方法与实际结果 | 状态 |
| --- | --- | --- |
| Raw 候选转换 | 合成原始行验证映射、授权和时间证据，篡改行被拒绝 | PASS（合成） |
| 历史重放 | 合成版本检验未来修订、身份、冲突和缺失 | PASS（合成） |
| 历史回测 | 合成签名证据经 HTTP 执行，核对逐笔账本、费用和限制 | PASS（合成） |
| 独立数据与回测程序 | 独立标准库算法核对字段、日期、信号、成交、资金、回撤及反向样例 | PASS（合成） |
| 真实数据来源与授权 | 公开文档调查，尚无独立授权文件 | BLOCKED |
| 真实数据质量与交叉参考 | 未读取真实行情，未执行独立对照 | NOT VERIFIED |
| 真实停牌、涨跌停、上市退市及除权场景 | 缺少独立证据，当前模型阻断含公司行为的窗口 | BLOCKED |
| 真实 PIT 与幸存者偏差 | 单证券历史池约束不能证明全市场历史完整性 | NOT VERIFIED |

独立程序无法认证来源或授权，LOCAL_AUTHORIZED 输入仍返回 BLOCKED。合成测试结果不计作真实数据验收。未发现已执行测试中的失败项。严格 PIT、正式 Standard 发布及实盘均保持关闭。

## 执行记录

本地使用 Python 3.11，测试数据均为生成的测试样本。以下命令通过。

- `python scripts/m12_tests.py <private-output>`，32 项。
- `python -m unittest discover -s backend/tests/research -p 'test*.py'`，15 项。
- `python -m unittest discover -s backend/tests/backtest -p 'test*.py'`，7 项。
- `python scripts/financial_test_driver.py <private-output>`，379 项。
- `python -m unittest discover -s backend/tests/level2 -p 'test*.py'`，12 项。
- `python -m pytest -q backend/tests/level2b backend/tests/test_cloud_validation_partitions.py`，31 项。
- `python -m pytest -q backend/tests/center/test_experimental_real.py backend/tests/center/test_experimental_api.py backend/tests/center/test_experimental_integration.py backend/tests/evidence backend/tests/acceptance`，通过。新增 HTTP 签名历史回测另行运行通过。
- `npm run build --prefix apps/web -- --mode review`，通过。
- `npm run test:preview:browser --prefix apps/web`、`test:import:http`（含本地 Worker 模式）、`test:experimental:http`、`test:research:http` 均通过。浏览器测试使用生成数据，预览测试含 Mock API。

完整命令及环境见 CI 工作流。真实授权、历史原始数据和详细本地报告不得提交仓库。
