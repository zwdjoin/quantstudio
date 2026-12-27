# M1.7 历史数据基础设施验收

基线：main `7c2dfc86914af38fc26fcbb534ac958e8479b418`。本报告区分公告计划、实际行情观察和历史可用性。私有原文、指纹、逐日差异及数据库保存在仓库外。

## 已取得与覆盖

- PASS：实际获取沪深北各 2025、2026 年度休市公告，共 6 份；公告区间经解析与转录逐项比较。公告日期仅有日精度。来源：[上交所 2025](https://big5.sse.com.cn/site/cht/www.sse.com.cn/disclosure/announcement/general/c/c_20241223_10767108.shtml)、[2026](https://www.sse.com.cn/disclosure/announcement/general/c/c_20251222_10802507.shtml)；[深交所 2025](https://www.szse.cn/disclosure/notice/t20241223_611283.html)、[2026](https://www.szse.cn/disclosure/notice/t20251222_618087.html)；[北交所 2025](https://www.bse.cn/important_news/200024437.html)、[2026](https://www.bse.cn/important_news/200027428.html)。
- CANDIDATE：年度计划按公告休市区间及周末生成。计划开市不证明实际开市；未覆盖年份返回 UNKNOWN。临时休市、特殊时段和证券停复牌尚无完整历史证据。计划不能用于正式日历准入。
- PASS（诊断执行）：只读比较 7 个 Raw 文件的 2025–2026 已观察区间，14 个文件年度区间合计 3,332 个观察日与计划开市相符，1,652 个计划休市日无记录。另一个指定文件不在 Raw。市场前缀仅作提示，未确认证券身份；此抽样不能证明全市场完整性、实际交易或价格语义。
- PASS（公告解析及私有暂存）：深交所历史公告解析 40 条代码和简称观察，限定公告调整生效日。其他日期、证券类型、上市退市和完整有效区间 UNKNOWN；同代码跨市场不合并。支持按市场、代码、日期查询；通过服务启动参数显式配置私有只读库。
- CANDIDATE：取得并人工核对深交所、北交所两份权益分派实施公告，暂存登记日、除权日、每股现金及转增候选。见[深交所公告](https://disc.static.szse.cn/disc/disk03/finalpage/2026-06-05/bde1eece-e914-4a31-a51d-5de619feb208.PDF)、[北交所公告](https://www.bse.cn/disclosure/2026/2026-05-12/55c63d82cfea47719e2c0917aaec3f03.pdf)。原始 PDF、提取文本和候选均私有保存。文本匹配只证明转录输入可定位，不能证明完整事件覆盖或准确发布时间。未发布复权行情。
- CANDIDATE：实际取得[深交所临时停牌公告](https://www.szse.cn/disclosure/notice/t20091225_503270.html)及[北交所复牌公告](https://www.bse.cn/disclosure/2025/2025-07-30/1d12ac07c684412ab327dc2aa5a49435.pdf)，分别暂存单点事件。未由预计期限推断复牌，也未拼接不同证券的事件。
- NOT VERIFIED：完整历史身份区间、全市场公司行为、停复牌、官方复权因子、行情历史修订及首次可用时间。上述公告不能证明历史时点的系统可见性。M1.6 的字段语义差异继续有效，本轮未将其提升为 VERIFIED。

## 工程与准入

复用现有证据工作台、版本化日历和 PIT 重放。新增年度计划查询和覆盖统计、私有历史身份点证据导入及查询、公司行为公告候选暂存、Raw 日期对照工具。PIT 重放识别带证据的日历和停复牌记录，未来修订仍不可见。研究回测可声明依赖并核对范围和授权证据；原有日历、行为和逐日回放门禁保留。未声明依赖的旧研究请求保持原合同。计划及候选不授予准入。

BLOCKED：真实 VERIFIED_RESEARCH、Standard、严格 PIT、正式复权与实盘。现有真实行情缺少完整公司行为、历史身份和首次可用时间证据。未建立完整停复牌库、自动官方事件同步、全市场历史修订库及对应真实回测。下一步优先取得有有效期的官方历史事件和停复牌记录，再逐范围验证。

## 复现

- `scripts/acceptance/capture_calendar_notices.py --output <私有目录>`：获取公告，核对转录，保存不可覆盖的私有快照。
- `scripts/acceptance/import_historical_identity_notice.py --store <私有库>`：幂等导入历史点观察。
- `scripts/acceptance/compare_calendar_raw.py --authorized-local --raw-root <Raw根> --symbols <代码...> --output <私有新文件>`：只读抽样，保留差异。
- `scripts/acceptance/stage_action_notice.py --help`：私有 PDF 与人工转录候选暂存。候选不能直接进入标准层。
- `scripts/acceptance/stage_suspension_notice.py --help`：停复牌公告点事件暂存。
- 本地后端、金融回归、前端构建及 HTTP 浏览器测试结果记录在 WORKLOG；真实数据与合成测试分开验收。
