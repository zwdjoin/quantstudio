# M2.7 Data Center 工作台

本切片基于 M2.6 的 Worker、TaskQueue 和 Raw DayStore。工作台读取本地服务的已提交元数据，提供数据源设置、版本分页和比较、质量报告、存储盘点及备份恢复入口。所有写操作经过认证 API。Standard Dataset 发布和严格 PIT 保持关闭。

## 使用边界

服务启动时使用 `--local-day-root` 指定 Raw Store，使用 `--local-day-source` 指定已获准的来源。`--enable-local-worker` 显式启用 Worker。导入和版本切换还需要 `--local-source-authorization` 指向可信本机授权 JSON。授权字段遵循 `Authorization`，须包含 `provider_id=tdx-local`、`datasets=["tdx-raw-day"]`、有效 `license_id`、`verified=true`、`synthetic=false`、`raw_retention_allowed=true`、`evidence_sha256` 和 `approved_by`。如有期限应填写带时区的 `expires_at`。操作员负责核对授权证据。不要将授权文件提交 Git。缺少授权时导入和切换均拒绝。界面设置只控制显示名称和是否接受新导入，已排队任务继续执行，授权仍由服务检查。

备份和恢复分别通过 `--local-backup-root` 和 `--local-restore-root` 显式配置。来源、Store、备份和恢复目录须彼此独立且位于 Git 仓库之外。恢复写入任务专属新目录，保留现有 Store。备份清单仅表示发现产物，恢复时重新验证。中断留下的暂存目录保留供本机检查。

## 接口

| 接口 | 用途 |
| --- | --- |
| `GET /api/v1/data-center/overview` | Raw 数据集及近期导入汇总 |
| `GET /api/v1/data-center/sources` | 本地来源和授权状态 |
| `PUT /api/v1/data-center/sources/tdx-local` | 更新显示名称及新导入开关 |
| `GET /api/v1/data-center/versions` | 分页读取版本、任务和操作记录 |
| `GET /api/v1/data-center/compare` | 比较两个版本的分区和记录数量 |
| `GET /api/v1/data-center/backups` | 发现备份产物及配置状态 |
| `/api/v1/local-day/tasks` | 创建任务、查询状态、取消和重试 |
| `/api/v1/local-day/quality`、`/storage` | 复用质量报告和只读存储盘点 |

版本切换验证分区哈希，在 SQLite 事务中比较用户看到的当前版本并切换读取引用。历史分区保留。任务重放使用已记录的发布结果。并发修改当前版本时，旧切换请求失败，用户需要刷新后重新确认。

## 尚待完成

缺失交易日统计需要可信交易日历和证券状态证据。当前质量报告提供原始结构分类，未知单位继续保留。多来源在线配置、授权证据管理界面和完整资源监控仍需后续切片。真实数据验收沿用已有授权范围，当前切片使用合成数据进行联调。

PR 依赖 M2.6 的 PR #64。PR #45 的旧 Worker 与 M2.6 存在重叠，集成前需要协调其 `market/worker.py`、`task_queue.py` 和 Handler 契约。PR #63 为 M2.5 存储基线。
