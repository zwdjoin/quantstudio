# 本地数据运营运行说明

## 配置

在仓库外创建仅当前用户可读写的 JSON 配置，权限设为 0600。所有路径必须为绝对路径且源目录、Raw、队列及备份恢复目录相互独立。队列专用于本运营程序。

必需键为 `source`、`raw_root`、`queue`、`raw_grant`。其中 `raw_grant` 使用现有本地源授权格式，并绑定具体来源目录。授权由实际获授权的操作人提供。不得填写虚构的批准人或证据。

可选键为 `backup_root`、`restore_root`。备份及恢复还需同时配置 `evidence_bundle`、`evidence_policy`、`evidence_root`，使用现有独立签署证据及信任策略。没有相应版本的备份授权时拒绝执行。

## 操作

将下列 CONFIG 替换为私有配置路径。安装项目后可运行

```sh
quantstudio-data --config CONFIG status
quantstudio-data --config CONFIG plan
quantstudio-data --config CONFIG sync --key REQUEST_ID
quantstudio-data --config CONFIG worker --once
quantstudio-data --config CONFIG quality --key QUALITY_ID
quantstudio-data --config CONFIG gaps
quantstudio-data --config CONFIG schedule --time 16:30 --zone Asia/Shanghai
quantstudio-data --config CONFIG worker
```

计划仅在 Worker 运行期间触发。使用 `task pause|resume|cancel|retry TASK_ID` 管理任务。版本切换需要目标版本和预期活动版本，冲突时拒绝切换。备份与恢复任务分别使用 `backup --key ID` 和 `restore --key ID --backup-id BACKUP_ID`。恢复写入新目录，不覆盖当前 Raw。

本地 Web 服务可通过现有启动命令的 `--operations-config CONFIG` 参数启用运营视图。后台 Worker 单独启动。未配置时运营接口关闭。研究准入仍使用现有证据中心和研究范围工作台。运营任务不会开启 Standard、严格 PIT 或实盘。

## 任务可靠性

Worker 可使用 `--timeout-seconds` 设置单任务协作式截止时间，默认 3600 秒。已经完成最终提交的任务保留其提交结果。阻塞系统调用可能超过截止时间，必要时由操作人检查进程状态。每日质量任务等待同次增量成功，失败时记录依赖失败。失败通知保存在本地队列，可在运营工作台确认。重试失败子任务时会绑定父任务最新的显式重试版本。
## Worker 进程生命周期

运营 CLI 为每个任务启动独立的 Python 子进程，父进程维护租约并处理截止时间、取消和停止。取消后先通知子进程，宽限期结束仍未退出时仅终止该任务进程。子进程监视父进程退出，避免后台遗留任务继续运行。通用 Worker 的进程模式由调用方显式启用。

任务提交仍通过队列栅栏及 Raw 存储事务。中断可能留下未发布的暂存文件；已完成的 Raw 发布通过任务标识重放核验。对于发布后进程异常退出的任务，检查任务状态并按现有重试流程恢复。操作系统无法保证所有阻塞调用立即退出；终止发生在宽限期后，必要时升级为终止该子进程。此机制用于可信的内置任务，不提供不可信代码沙箱。
