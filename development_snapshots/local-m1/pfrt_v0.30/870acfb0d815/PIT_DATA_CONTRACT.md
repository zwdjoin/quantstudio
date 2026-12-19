# 金融时间及PIT
当地交易日期、会计报告期间是date标签；event_time/published_at/available_at是带时区真实时点，规范化UTC微秒。报告日期一致性校验先转换到市场时区，再与period_end比较，不直接截取UTC日期。这个约束只做标签与时点一致性检查，不从报告期末推造披露时间。
统一Query显式as_of，无默认“最新”研究查询；未知available_at拒绝。按完整业务键选择available_at<=as_of的最新revision，revision递增必须对应严格递增available_at；批量保留原始修订，增量只能追加新revision，不覆盖旧记录。原始日线、复权因子、财务、行动分别版本化及PIT选择，快照固定master/session/来源口径。
同一输入、版本和参数，行顺序/Decimal字符串/版本选择精确一致；历史别名按有效期间解析。修订只在其可用时点后可见。收盘日线event_time为当地收盘转换UTC，不能供此前信号使用。交易/估值/账户价格逻辑留给后续模块，不将这些查询功能宣称完整防未来函数的回测SDK。
FIN-DATA-CROSS只表示DATA内部跨实体、时点与批量增量一致性。完整FIN-CROSS仍为跨指标/筛选/回测/绩效的独立未实施门禁，不能由DATA测试覆盖。
