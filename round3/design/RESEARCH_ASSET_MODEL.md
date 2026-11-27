# RESEARCH_ASSET_MODEL

状态：详细设计草案，未冻结，未取消任何原始需求。

research保存strategy_spec_version,experiment_id,run_id,manifest_hash,formula_version,rule/calendar/cost_version,parameters,seed,environment,code_hash,logs,result_hash。运行记录追加不可覆盖。M0.3-D待实施：t日可用信号→下一交易日原始开盘成交，停牌/缺行情拒绝成交，按历史板块日期配置涨跌停/整手/T+1/费用及现金持仓记账。策略结果不是交易授权；本批未实现回测引擎。
