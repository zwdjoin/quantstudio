# 数据接入适配器

## 范围

复用 `ProviderRegistry`、`UsagePolicy`、`ProviderAccess` 和现有 Raw 导入任务。注册能力与用途授权分别检查。配置仅从操作员指定的本地文件读取，不能通过 HTTP 提交授权。

现有 CSV、SQLite 适配器支持原始文件指纹、完整性检查和分页导入。原始字段保留在 Raw，标准发布另行审查。参考 [增量导入协议](../data-sources/M2.9/PROVIDER_INGESTION.md)。

## 交易所年度休市计划

`OfficialCalendarPlanProvider` 读取项目已有的交易所年度通知转录，提供按市场和日期分页的候选计划。范围为已收录年份，超出范围返回 UNKNOWN。市场标识在此数据集的分页契约中占用 `instrument_id` 字段，表示交易所，不能用于证券身份映射。每行保留通知链接、版本和公告日期。公告日期不推断精确发布时间或可用时间。

本适配器提供转录计划的只读预览。它不证明实际开市、临时休市或证券停牌，也未提供 Raw 导入所需的独立完整性及原始文件指纹契约。不得将计划自动发布为正式日历。

本地配置中可使用 `type=EXCHANGE_CALENDAR_PLAN`，无 `path`，能力固定为 `[["calendar_plan","1d"]]`。仍需提供现有授权配置，并分别取得 `read_local`、`display_local` 的用途证据。缺失证据时拒绝预览。示例仅描述配置结构，不能作为授权证明。

健康检查只验证本地转录存在。原始交易所通知的证据和日期边界见 `official_calendar.py`，须在正式日历准入时单独复核。

## 接口和验收

请求使用现有 Provider 预览接口，`instruments` 填市场标识 XSHG、XSHE 或 XBSE。单次请求最多 367 个自然日；分页游标只用于该请求的相同范围。读取权限与展示权限独立检查。真实授权由操作员核验，测试使用项目测试授权。

关联 REQ-DATA-0001、REQ-DATA-0004，TASK-DATA-0001、TASK-DATA-0004，TC-DATA-0001、TC-DATA-0004，AC-DATA-0001、AC-DATA-0004。本次覆盖适配器边界，完整需求仍待独立验收。

## Tushare 日线候选参考

可选的 TUSHARE_DAILY 适配器通过固定 HTTPS 地址读取 A 股不复权日线。Provider 配置须提供凭据引用、显式证券映射及限流值。远程数据没有不可变快照保证，须经过私有捕获任务并另行核验独立性及字段证据。详见 [M2.4.6 比较流程](../../quality/financial-evidence-m246/CROSS-VALIDATION-DESIGN.md)。
