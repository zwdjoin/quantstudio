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
