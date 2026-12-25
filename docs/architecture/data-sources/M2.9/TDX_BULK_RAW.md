# M2.9.3 TDX 本地 Raw-only 清点与批次验收

## 范围

复用 DayStore、TaskQueue、Worker、LocalDayUpdateHandler 和备份恢复。仅本地授权操作，不发布 Standard Dataset，不开启严格 PIT。对应用户确认的 REQ-DATA-0040、REQ-DATA-0023、REQ-DATA-0082；相关 TASK、TC、AC 使用相同编号。此处工程验证不替代逐项正式验收。

## 执行契约

以 Python 模块运行，先为输出根创建仓库及源目录之外、当前用户拥有的 0700 目录。参数使用本机授权路径，切勿将路径、账本或报告提交 Git。

1. `python -m pfrt.datasets.tdx_bulk inventory --source SOURCE --output-root PRIVATE_ROOT --acknowledge-read-only`
2. `python -m pfrt.datasets.tdx_bulk plan RUN --batch-size 1024`
3. `python -m pfrt.datasets.tdx_bulk execute RUN --local-grant PRIVATE_GRANT --batch-limit 1 --acknowledge-local-raw-backup`
4. `python -m pfrt.datasets.tdx_bulk verify RUN --local-grant PRIVATE_GRANT --acknowledge-local-raw-backup`
5. 首批验证成功后执行 `execute RUN --local-grant PRIVATE_GRANT --acknowledge-local-raw-backup`，再执行 `quality RUN --acknowledge-read-only`、`verify RUN --local-grant PRIVATE_GRANT --acknowledge-local-raw-backup`、`report RUN`。

PRIVATE_GRANT 必须是操作员在仓库外创建的 0600 普通文件，JSON 包含绝对路径 `source_root` 和 `authorization` 对象。后者使用 Authorization 字段，包括 provider_id、license_id、datasets、verified、synthetic、evidence_sha256、approved_by、raw_retention_allowed 和适用的 expires_at。证据必须由操作员核实，禁止根据文件哈希或命令行确认自行生成授权。授权仅适用于绑定的源目录，执行前和提交前均检查用途许可。

RUN 是上一步返回的私有运行目录。每批独立保存不可变版本、任务队列和源副本。任务失败可重新执行同一 RUN，过期租约由现有队列恢复。首批未完成备份恢复验证时不能扩展到后续批次。操作使用独占锁，拒绝链接及非普通文件。工具不会删除源文件或清理历史版本。中断可能留下私有暂存文件，须人工检查，禁止自动删除。

## 口径

- 原始路径、指纹、证券映射和任务版本关联只保存在私有 SQLite 账本。Windows 分隔符仅用于识别逻辑名称，不改名。
- `processing_complete` 表示可识别批次均成功并完成恢复和源复核，`complete` 还要求不存在跳过项。检查 `files` 状态，不得将跳过的文件计为已导入。
- 异常类型可以重叠，标签命中数不可直接相加作为异常记录数。零成交、零金额和非零末字段均不构成停牌或单位证据。结构候选解析为小端无符号价格/成交量、浮点金额和无符号末字段，真实格式与金融语义均为 UNKNOWN。
- 每文件保存日期范围、异常标签、零成交连续区间摘要和末字段分布。连续指文件中的记录顺序，不保证交易日连续。末字段直方图为 uint32 高 8 位分箱，频率使用容量 64 的 Misra-Gries，计数为下界，误差不超过 N/65。
- 备份与恢复位于新目录，核验 SQLite、分区 SHA-256、Manifest、全分区查询计数和哈希。末次复核检查源目录条目集合、文件身份、大小、时间及内容哈希。未知字段不映射为标准字段。

## 公开证据与准入

[通达信个人行情数据说明](https://www.tdx.com.cn/article/vipdata.html)说明日线包的市场范围，未提供足以验证各二进制字段单位及历史版本的规范。 [上交所交易规则](https://www.sse.com.cn/lawandrules/sselawsrules2025/trade/universal/c/c_20260424_10816492.shtml) 和 [深交所交易规则](https://docs.static.szse.cn/www/lawrules/rule/stock/trade/W020260424690713155663.pdf)规定交易申报价格单位，不能证明 TDX 文件编码或缩放。

日期格式与顺序只有结构候选证据。OHLC 单位和精度、成交量、成交额、末字段语义、历史版本及 available_at 继续 UNKNOWN。需要供应商版本化格式规范、适用范围和授权证据。Raw-only 许可不等同于供应商许可。Standard 和严格 PIT 门禁保持关闭。

## 后续

M2.10 优先补齐供应商格式和授权证据、交易日历有效期及历史可用时间，复评适配器准入。保留本地异常证据，处理无法识别的名称和空文件前先取得来源说明。
