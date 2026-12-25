# M2.10 金融语义与准入证据

基线为 PR #80 的合并提交 `a1b53b86146a4e7b4f3f5ecc07037e1f1d1c834c`。对应 REQ-DATA-0023、REQ-DATA-0040、REQ-DATA-0082。对应 TASK-DATA-0023、TASK-DATA-0040、TASK-DATA-0082，TC-DATA 与 AC-DATA 同编号。追踪表仍待逐项正式验收，本切片不改变其状态。本切片研究公开资料和合成契约，没有读取真实行情。

## 证据范围

| 字段 | 当前结论 | 证据、方法及限制 |
|---|---|---|
| 日期 | UNKNOWN | 项目候选 uint32 日期编码可做语法检查；不能据此确认交易日语义。 |
| Open | UNKNOWN | 候选 uint32；价格单位、缩放和精度没有供应商版本规范。 |
| High | UNKNOWN | 同上；OHLC 关系检查仅验证结构。 |
| Low | UNKNOWN | 同上；结构正常不能确认单位。 |
| Close | UNKNOWN | 同上；复权及历史修订口径未证实。 |
| Volume | UNKNOWN | 候选 uint32；股、手及调整口径未证实。 |
| Amount | UNKNOWN | 候选 float32；币种、金额单位与精度未证实。 |
| Extra | UNKNOWN | 候选 uint32；非零值不能证明语义，保留原值。 |

项目 `<5IfII` 小端布局只属于合成解析契约。真实字节序、记录布局版本和适用历史区间仍需供应商格式证据。通达信[个人行情下载说明](https://www.tdx.com.cn/article/vipdata.html)描述盘后下载及市场范围，未提供上述字段规范。官方客户端 API 的字段说明也不能直接证明磁盘格式。

证据注册表记录本次公开页面响应字节 SHA-256、来源及范围。网页内容可能变动，重新获取时应保存新版本而非覆盖旧证据。所有新增公开证据的 applicability 为空，不能用于通过授权或 PIT 门禁。

## 授权证据矩阵

| 用途 | TDX 结论 | 所需证据 |
|---|---|---|
| 本地读取 | PENDING | 对应产品、账户及数据范围的许可 |
| 本地留存与备份 | PENDING | 保存期限、备份及恢复权利 |
| 内部标准化与派生 | PENDING | 允许的处理方式及衍生范围 |
| 本地展示 | PENDING | 展示范围及用途 |
| 对外分发、云端、AI | UNKNOWN | 各用途独立授权；不得从本地许可推导 |

用户对本地操作的同意与供应商许可分别记录。公开下载和产品门户不构成数据再利用许可。沿用 ProviderRegistry、usage policy、Evidence Registry 和 admission 的用途及适用范围检查。

## 沪深日历

- 沪市使用[2026 年休市安排](https://www.sse.com.cn/disclosure/dealinstruc/closed/c/c_20251222_10802510.shtml)，证据 `M210.SSE.CALENDAR.2026.NOTICE`。
- 深市使用[2026 年休市通知](https://investor.szse.cn/disclosure/notice/general/t20251222_618087.html)，证据 `M210.SZSE.CALENDAR.2026.NOTICE`。
- [上交所交易规则](https://www.sse.com.cn/lawandrules/sselawsrules2025/trade/universal/c/c_20260424_10816492.shtml)与[深交所规则](https://docs.static.szse.cn/www/lawrules/rule/stock/trade/W020260424690713155663.pdf)提供适用规则范围内的交易时段。现有规则模板从 2026-07-06 起建模。

`HolidaySchedule` 和 `ExchangeCalendarVersion` 仅产生计划候选。年度公告不能证明所有实际开市日，临时休市、特殊安排及后续公告需要独立版本和有效期。交易所开市不等于个股可交易，停牌需证券状态证据。未覆盖日期返回 UNKNOWN；不将候选日历登记为 OFFICIAL_VERIFIED，也不据此补齐缺失记录。质量规则继续要求日历、证券状态和更新水位证据。

## PIT 时间与修订

| 时间 | 含义 |
|---|---|
| event_time | 事件发生时点，日线事件时间须有来源定义 |
| source_publish_time | 来源发布该版本的时间，日期标签不够 |
| available_time | 有证据证明可获得该版本的时间 |
| ingest_time | 本次系统写入时间，不能冒充历史可用时间 |
| revision_time | 来源修订时间，保留每个版本及替代关系 |

`temporal_evidence.validate_revision_timing` 核对受信捕获或归档回执与来源、数据集版本、记录和修订编号的对应关系，并检查记录内容指纹、时间顺序、连续修订及注册证据范围。来源修订和发布必须按版本推进，系统可用时间不能晚于本次写入。证据有效日期按显式传入的市场时区计算。回执的真实性须由独立捕获或归档流程核验。记录指纹用于识别内容变化，不能证明来源真实性。当前校验器尚未接入生产 PIT 查询。校验通过不授予 PIT 权限，仍需 admission 的字段级 strict_pit_fields 和完整历史修订证据。现有 TDX 没有逐记录历史可用时间，继续关闭严格 PIT。

## Standard 转换与质量门禁

Raw 文件和分区保持不可变。未来转换输入须锁定 Raw 版本、来源授权、证券映射有效期、字段单位与精度、日历版本、质量规则和转换规则版本。逐记录保留 Raw 定位、原值、转换版本及质量状态；无法转换的记录隔离并保留原因。通过确定性转换生成新版本，使用输入指纹和规则版本实现幂等，比较版本差异。禁止原地修改 Raw。

Standard 门禁要求格式、字段语义、单位、精度、授权、日期语义、质量和可复现转换全部通过。严格 PIT 另外要求逐版本可用时间、修订链和边界查询通过。质量检查与修复分离，不使用文件时间、交易日或报告期末代替历史发布时间。

## 准入结论

| 项目 | 状态 | 原因 |
|---|---|---|
| 公开来源登记 | PARTIAL | 官方下载及交易日历公告可追溯，TDX 二进制语义未证实 |
| 交易日历 | PARTIAL | 2026 年计划有来源，完整历史及临时休市证据不足 |
| 授权 | BLOCKED | 缺少具体数据集用途许可 |
| Standard | BLOCKED | 字段单位、精度和证券映射证据不完整 |
| 严格 PIT | BLOCKED | 无逐版本历史可用时间证据 |

TDX Adapter 保持 NOT_ADMITTED。M2.11 优先取得版本化供应商格式与许可、建设可信增量捕获和修订归档，再扩展有证据的市场日历及受控转换。不得通过提升状态字符串替代证据。

## 本切片验证

合成时间证据专项 14 项通过，Center 288 项，金融回归 311 项通过。独立只读复审发现的内容绑定、时间顺序、时区及修订范围问题已修复。真实数据未访问，未开启 Standard 或 PIT。

测试命令

- `PYTHONPATH=backend/src python -m unittest discover -s backend/tests/center -p 'test_temporal_evidence.py'`
- `PYTHONPATH=backend/src python -m unittest discover -s backend/tests/center -p 'test*.py'`
- `PYTHONPATH=backend/src python scripts/financial_test_driver.py REPORT`
- `git diff --check`

复审为独立只读技术审查，正式 GitHub Review 和 CI 状态另行核实。无数据库迁移。新校验器只用于合成契约验证，尚未连接生产查询或开放数据发布。

第二切片的供应商 API 证据、授权矩阵与归档信任边界见 [供应商证据与历史可信度](SUPPLIER_EVIDENCE_AND_ARCHIVE.md)。
