# 本地通达信日线原始库

关联 #15、#19、#20、#22、#30 和 REQ/TASK/TC/AC-DATA-0032、0033、0037。仅用于获许可的本地读取和展示。数据源、数据库必须分开，均使用 Git 仓库之外的绝对路径。不要提交文件、目录、凭据、行情或本机输出。

使用 Python 3.11 或 3.12，安装项目及 Web 依赖。下列命令在仓库根目录执行。将 TDX_SOURCE 和 LOCAL_CENTER 设置为本机已授权的目录。首次导入及以后增量更新使用同一条导入命令，更新前停止写入源文件。

```sh
umask 077
python3.11 -m venv .venv311
.venv311/bin/python -m pip install -e .
npm --prefix apps/web ci
npm --prefix apps/web run build
.venv311/bin/python -m pfrt.datasets.day_store "${TDX_SOURCE:?}" "${LOCAL_CENTER:?}"
.venv311/bin/python scripts/local_day_workbench.py --local-day-root "${LOCAL_CENTER:?}"
```

打开 http://127.0.0.1:5184/ 并输入终端显示的一次性配对码。在「数据中心」选择「读取原始目录」，输入两位市场前缀和六位数字，查询当前版本最近 20 条未隔离样本。Ctrl+C 退出。再次打开只需运行最后一条命令。配对码仅在本机使用。8785 和 5184 端口须空闲。

## 口径及边界

- 专用启动器使用临时合成工作区承载现有研究界面。只有「通达信原始日线」面板连接持久化真实库。退出清空临时研究工作区。既有服务可通过 --local-day-root 单独启用，默认禁用。
- tdx-raw 子目录中 SQLite 保存版本和文件摘要，Parquet 保存原始字段、源行号及质量分类。按市场和代码余数分区，变更时重写受影响分区。单写者事务提交前重新校验源文件，失败后可以重跑，旧版未清理。源文件移除会中止新版本。
- 无法识别、重复及长度异常文件排除并计数。有效文件内按日期、OHLC、金额、零成交依次分类，每行只记一个主因。日期需超过此前有效日历日期的最大值。零成交不推断停牌。其余行仍未核验价格和成交量单位。原始末字段保留，不用文件日期推断可用时点。
- 尚未完成终端数值对照、交易日历与证券身份标准化、授权范围细化、备份恢复及 Tauri 验收。禁止原始层直接参与复权、回测或 PIT 分析。

## M1.3 质量与备份增量

授权启用本地服务时，界面可以查询本地版本的质量汇总，显示“单位未核验”和“禁止 PIT”；查询会校验全部分区摘要。任务列表是持久 SQLite 队列，提供幂等入队、排队任务取消和状态查看。当前没有启动 worker，不会自动扫描源文件。仅 `LOCAL_SCAN` 任务可经界面入队。

备份先预览容量和全部分区完整性，再备份到一个新目录，恢复也必须写入另一个不存在的目录。命令会回显汇总信息，不会自动清理旧数据。

`python3.11 -m pfrt.datasets.day_backup preview LOCAL_CENTER LOCAL_BACKUP`

`python3.11 -m pfrt.datasets.day_backup backup LOCAL_CENTER LOCAL_BACKUP`

`python3.11 -m pfrt.datasets.day_backup restore LOCAL_BACKUP RESTORE_CENTER`
