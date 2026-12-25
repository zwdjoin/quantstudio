# M2.4.1 合成契约集成

本批由用户明确授权，关联 #15、#17、#18。下列后缀对应现有 REQ、TASK、TC、AC，只覆盖指定合成子集，未改变项目验收状态。研究档案 ac0b127 原样保留，复核差异见 [recheck.csv](recheck.csv) 与 [边界](recheck.md)，包括 bd 仅 HEAD 和四份正文变化。新证据不写回 M2.2 已有核验状态。

| 关联 | 可调用入口与契约 | 测试 |
|---|---|---|
| MASTER-0041 | exchange_calendar.HolidaySchedule 只计算计划。ExchangeCalendarVersion.planned_day 在各所 2026 年 7 月 6 日起至年末的覆盖内返回带 PLAN 标识的普通 A 股竞价模板。candidate_at 使用决策时已知的同所 TemporaryClosure，未提供恢复证据持续闭市。 | test_exchange_calendar.py |
| DATA-0023 | usage_policy.research_rights 为 14 个产品与数据集组合各登记八项，范围为大陆、本人、商业场景的风险审查。ta 第 1、4 节仅阻止 AI 积分服务的商业与再分发，其他项保留未知且同样拒绝。区间止于核查日，不代表协议到期。 | test_usage_policy.py |
| FUND-0010 | disclosure.replay_disclosures 以公告型观测逐版回放。原发布、外部修订、供应商可用、接收、入库按序，另取标准可用与本地修订时间最大值。无同刻序号则严格早于决策才可见。 | test_disclosure.py |

## 复用与限制

- M2 ef337b4 的 TradingSession、TradingCalendarDay、ObservationRevision、DataProvenance、Unit、DataQuality 和 pit_select 原样复用。观测的 event_time 是经济事件，不能替代发布。revised_at 受入库后约束，故单列外部 revision_time。缺时刻、倒序或无时区拒绝，只有日期时不得补零点。回填不得更改当年可见集。调用方提供同一逻辑键、来源及稳定的递增版本，键须区分报告期、合并范围和口径。只处理带完整单位的观测，不改 FinancialStatement 与公司行动选择器。
- M2.1 4460e09 是并行 PR #58，复核过其公司行动、比例和修订语义，未引入该分支代码。M2.2 a9ac116 的 AdmissionResult 是前置条件。M2.3 4f97206 是本 PR 比较基线，复用其日历证据标识。日历按交易所当地日，时段左闭右开属于模拟约定。缺个股状态、临时公告全集、盘后资格时不能推断实际成交。
- permits 是内部纯函数。受信调用方传入既有准入结果、经过人工逐条审查的 ReviewedRight 及注册证据 ID 集合，禁止从外部请求直接构造。每个授权绑定产品、数据集、用途、地域、受众、操作及有效区间，复合操作须显式列全，商业用途额外检查 COMMERCIAL_USE。注册 ID 只检查引用完整性，不能证明权利。未提供生产授权加载器。没有把 API、开源软件、免费访问或内容指纹转成授权。未改 Adapter、联网、存储、服务、界面或迁移逻辑。
- 本批未访问已有数据库、真实行情、审计报告、用户文件或凭据。测试仅使用新建临时合成库。金融回归和 Center 首次因沙箱在 /tmp 放置 .git 触发 REPOSITORY_DATA_ROOT，保留原保护，改用隔离临时目录复跑。命令与独立审查结果见 PR。
