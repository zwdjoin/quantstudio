# DATA_DICTIONARY

状态：详细设计草案，未冻结，未取消任何原始需求。

草案 v0.1。bar: instrument_id, trading_date(市场日期), open/high/low/close(原始价格，币种/精度显式), volume(股，来源单位需转换), turnover(币种), suspended(未知不可默认为false)。factor: effective_at,available_at,value,revision。statement: issuer_id,period_end,statement_type,consolidation,currency,unit,published_at,available_at,revision。通用manifest/source/license/schema/hash/quality必填；缺失用null并附质量原因，不是0。
