# 金融正确性契约：M1.1
本阶段仅正式数据中心。实现datasets-m11.1，无历史PoC业务import、无交易/指标引擎、无新增外部业务接口；只有synthetic-m11/project-test-only被允许发布，真实供应商无授权BLOCKED。不将本契约等同完整产品/全部金融模块验收。

日历必须为排序且唯一的ISO日期，显式空日历拒绝。统一标的ID、财务业务键(instrument,period_end,statement,scope,field,source,currency,unit)；修订键再加revision。仅合并报表、CNY金额、income.revenue/net_income、balance.assets/liabilities、cashflow.operating_cashflow；单位/币种不转换，其他输入拒绝。财务金额以十进制字符串保存，null保持null；最大20位整数、8位小数，NaN/Inf/超范围拒绝，不做金融聚合，不冒充财务比率引擎。

available_at>=published_at>=period_end；UTC带时区微秒规范化，历史可用时点缺失拒绝。各业务键revision正整数不重复，revision递增对应available_at严格递增，不允许覆盖历史；PIT选择不晚于as_of的最新修订。不同来源不可静默混用。增量append_facts严格保留全历史并发布新快照，重复revision报错。独立人工黄金文件与简单内存选择算法核对SQL，日期/金额/修订离散选择必须精确一致，容差0。

公司行动本阶段仅split_ratio与cash_per_share，先验证后供研究读取，不做账户记账/复权收益计算。每来源/标的/生效日最多一个合并行动，ID亦唯一；ratio>0且<=1000、现金>=0，标的、来源、币种合法，生效日属于日历。晚披露行动保留available_at，不回填历史可见性；不允许未知行动类型。配股、换股、复杂退市等后续单独设计。

完整性：发布时分块SHA-256，首次查询/restart重新核验，缓存绑定manifest hash及dev/inode/size/mtime_ns/ctime_ns；同长修改、恢复mtime和文件替换必须失效，查询前后文件签名变化则拒绝返回。strict=True总是重新hash，研究注册reference与恢复检查强制strict。默认缓存仅适用于单写协调者、可信本地目录，不能抵御已控制OS或同时篡改SQLite及文件的同用户对手；不是OS隔离。高保证研究应选strict，禁止将stat缓存宣称密码学持续监控。数据目录不可位于不验证语义的网络文件系统。

发布协议：验证→独立staging UUID→不可变Parquet及manifest→文件/目录fsync→rename到versions→目录fsync→SQLite FULL事务发布引用。各故障点后只读已提交目录；恢复强制校验全部引用，坏文件明确invalid，孤立/未完成文件只报告不自动删除。显式清理仅允许未提交/未引用且超过24小时宽限的孤立版本；历史已提交版本即便无研究引用也拒绝删除。无活动生产数据迁移。

平台：macOS本地语义实测；Windows目录持久化适配未验证时拒绝发布，不降级保证；Linux正式验收NOT_RUN。单写协调者不提供多写者GC竞争保证，权限外脚本/不可信脚本禁用。

编号冲突：本轮描述把DEF-BT-01/02的T+1与成交时点对调。保留历史ID、描述及证据，不擅自互换。FINANCIAL_DEFECT_REGISTER用历史含义记录；M1.5实施前须确认映射。本阶段不修指标和回测。
