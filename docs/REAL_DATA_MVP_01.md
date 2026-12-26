# Real Data MVP 0.1 本地实验工作台

本轮关联 #15、#20、#30。实验版本只用于本机非 PIT 研究展示。正式 Standard、严格 PIT、复权及交易均不开放。TDX 价格除以 100、量乘 1、额乘 1 是候选换算假设，单位、授权和历史可用时点仍为 UNKNOWN。同花顺不复权参考仅提供所列样本及显示精度范围内的交叉核对。

## 本地操作

使用已有 Raw 版本和经过人工确认的本地证券身份文件。身份文件是以 TDX 证券标识为键的 JSON 对象，每项包含 `name`、`type`（`A_SHARE`）和 `evidence`。不要将该文件、真实行情、指纹、凭据或详细报告提交仓库。

在项目 Python 环境中执行，以下尖括号均需替换为本机值。

```sh
python -m pfrt.datasets.experimental_cli --root <实验目录> import \
  --raw-root <已有Raw目录> --raw-version <Raw版本> \
  --identities <本地身份文件> --symbol <证券标识>
python -m pfrt.datasets.experimental_cli --root <实验目录> versions
python -m pfrt.datasets.experimental_cli --root <实验目录> select <目标版本> --expected <当前版本>
python -m pfrt.datasets.experimental_cli --root <实验目录> backup <新的备份文件>
python -m pfrt.datasets.experimental_cli --root <新的恢复目录> restore <备份文件>
```

可重复指定 `--symbol` 批量导入。可用 `--start` 和 `--end` 限定首次导入日期。增量版本使用 `--parent` 和 `--expected`，从新 Raw 版本替换所选证券的完整快照，其余证券继承父版本。提交冲突会拒绝发布。重复请求返回已有版本，不隐式切换活动版本。

可用 `--reference` 指定已有同花顺参考批次 JSON。格式沿用 TDX 的 `compare_terminal_batch`，包含 source、price_view、display_units 和 references。比较结果保留显示精度、候选值、参考值及差异。参考批次必须与所选证券和候选比例匹配。

任务使用现有 TaskQueue 和 Worker。配置摘要隔离队列并绑定输入，任务状态可通过 `task <队列摘要> list` 查看。取消和重试分别使用 `task <队列摘要> cancel <任务ID>` 和 `task <队列摘要> retry <任务ID>`。崩溃恢复使用相同配置执行 `work --raw-root <Raw目录> --identities <身份文件>`，有参考时同时传入相同的 `--reference`。备份包含实验数据与版本指针，任务队列需单独保留。

启动现有行情服务时增加 `--experimental-real-root <实验目录>`。服务默认禁用实验数据。完成本地配对后，在 Web 导航选择真实行情。只读接口位于 `/api/v1/experimental/`，提供 versions、securities、bars、latest、quality、source 和 trace。请求显式指定版本，trace 按证券和日期定位 Raw 行。

## 验证与检查点

- 实验数据与标准库独立存储，原始 Raw 保持只读。缺失交易日期需要独立交易日历才能判定，当前返回 UNKNOWN。
- MA 使用现有因果指标引擎，按已观察日线计算完整窗口。查询起始日期之前的记录仅用于窗口预热。
- 使用 `python -m pytest -q backend/tests/center/test_experimental_real.py backend/tests/center/test_experimental_api.py backend/tests/center/test_experimental_integration.py` 运行实验数据测试。
- 本地真实验收记录保存在仓库外，包含版本切换、重启、备份恢复、HTTP、Chrome 和独立均线核对。详细结果由本机审计记录保存。
- 后续准入需要补齐官方格式、字段单位、许可、证券主数据和交易日历证据。现阶段不启用 Standard 或 Strict PIT。
