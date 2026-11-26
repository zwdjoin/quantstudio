# M0.2 第二轮补测最终报告
三项缺项已补测通过：原生自动重连、WebKit整体资源测量、细提交故障矩阵。M0.2-A通过；macOS目标机POC-01及本轮软件故障范围POC-03门禁退出0；POC-01全平台门禁因Windows/Linux未执行退出2。
这不是正式产品验收或总体架构冻结。详细原因分析、测量口径和剩余限制见INCOMPLETE_CAUSE_ANALYSIS_ROUND2.md。

## 执行证据
- 原生7项：round2/results/NATIVE_COMPLETION_20261126T145613Z.json。同一PID 72123，后台72120→72156，新epoch重新快照后恢复WS；正常quit后台存活，默认重复打开复用原生实例。
- 23项提交故障/恢复：round2/results/FAULT_COMPLETION_20261126T145607Z.json。12真实SIGKILL+8合成ENOSPC+3项校验/重复发布、并发备份、混合模式。
- 同一publication.py实现百万/千万行：round2/results/PROTOCOL_SCALE_20261126T145546Z.json。先百万通过再千万，4独立进程读取与独立发布并行。
- 认证与既有API/原生回归：round2/results/API_NATIVE_20261126T145705Z.json，9项实际用例通过；资源在该局部脚本NOT_RUN，由专项覆盖。

## WebKit整体资源
181样本、24.72秒；合计峰值RSS 196.67MiB；区间CPU 1.770s，平均单核7.16%/整机0.72%。同应用资源coalition覆盖主进程、WebContent/Networking/GPU及其他归属辅助进程。共享页累加、采样漏峰和系统共享服务排除限制见原因报告。

## 同一发布实现的规模复核
|行数|查询P50 ms|查询P95 ms|采样进程树峰值RSS MiB|磁盘MiB|
|---:|---:|---:|---:|---:|
|1000000|5.495|8.760|267.64|15.31|
|10000000|55.158|72.045|350.81|152.61|
查询为4进程20次count/sum，合成value=id*2；与旧低基数price夹具不同，不可把耗时差直接当性能退化。磁盘是本次两版本及catalog，不含旧报告的三份备份恢复副本。RSS10ms采样，共享页重复计数；全部合成临时数据清理。

## 保护与剩余范围
原始63项基线hash未变，10项治理测试通过；旧失败/成功与阻塞快照均保留，修改前代码可由Git历史及COMPLETION_START哈希追溯。Python/Node/Rust依赖锁未变，无新增下载。
需求关联覆盖层更新，正式需求及产品验收状态未修改。权限登记记录完整命令、范围和结果；无真实账户、付费AI、sudo、系统安全更改或远程推送。测试进程已清理。
Windows/Linux、POC-02授权、1亿行、断电/长期稳定性/生产公证与安装升级等状态见BLOCKERS_ROUND2.md；不将它们归咎于本次三项实现缺口。本批停止扩展业务范围。
