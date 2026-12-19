# 数据字典
所有datasets带source、available_at、revision；available_at未知或无时区拒绝，保留事件时间与数据可用时间区别。Decimal金额/价格/因子以十进制字符串存Parquet，revision为BIGINT；查询不自动转换单位或填零。
market_bar键(instrument_id,period,trade_date,source)，修订键加revision；period当前1d。OHLC CNY/share，volume股，turnover CNY，status TRADING/SUSPENDED，quality VALID/QUARANTINED。TRADING要求有限正价、low<=open/close<=high、非负量额；SUSPENDED价null、量额显式0。没有记录表示缺失，不等同停牌；不合交易日/上市区间拒绝。事件时点必须为对应当地session收盘UTC，收盘之前不可获得日线最终值。
factors键(instrument_id,trade_date,source)，独立revision/value>0；事件时间对应当地收盘。合成定义为累计调整因子，研究视图price*factor_at_bar/factor_at_anchor。anchor必须不晚于as_of当地日期且因子历史可见；缺因子拒绝，绝不补1。原始OHLC不可变且调整视图标记adjusted_research_only，不用于账户成交。公司行动不再重复计入此价格视图。
facts键含instrument_id/issuer_id/period_end/period_type/accounting/statement/scope/field/source/currency/unit。scope consolidated或parent；CAS；annual/quarterly/semiannual，字段字典：income.revenue/net_income、balance.assets/liabilities、cashflow.operating_cashflow；CNY或CNY_1000显式区分。value为Decimal字符串或null，不能把两口径/单位混算。财务比率/估值未实施。
actions以action_id选择修订，保留announced_at、record_date、ex_date、effective_date、pay_date、event_time、available_at、revision。当前SPLIT(正ratio且非1、cash=0)及CASH_DIVIDEND(ratio=1、cash>0)；不支持配股/换股等复杂类型时拒绝，不模拟真实供应商授权或账户到账。

复权研究视图使用固定80位Decimal局部上下文，最终按CNY/share的1e-8网格ROUND_HALF_EVEN显式量化；独立黄金按量化后值精确比对（容差0），量化前最大绝对误差5e-9。无效下溢至0或超过20位整数范围时拒绝，不依赖调用者Decimal上下文，不修改原始行情。
