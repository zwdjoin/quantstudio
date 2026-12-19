# M0.4 详细设计增量（评审稿）

数据单一归属core/data.py，指标core/indicators.py，回测core/backtest.py。Python模块化单体，后台和桌面进程分离。没有微服务。DuckDB只读已提交版本，SQLite发布目录，不扫描孤立文件。每次publish创建UUID不可覆盖目录，先flush文件/目录再事务目录发布，失败留下不对查询可见的孤立目录；自动GC/完整故障矩阵后续验证。

bar业务键(instrument_id,date,revision)，PIT选择键(instrument_id,date)；财务唯一键(instrument_id,period_end,field,available_at,revision)，PIT选择键(instrument_id,period_end,field)。source/license/unit/currency/quality必须保留；单合成来源，不支持跨来源裁决。available_at是证据可用时间，合成UTC；交易日期是市场日期。日期输入由DuckDB读取JSON规范化，查询绑定参数。不真实宣称历史授权/PIT能力。历史缺行情不填0；指标当前按可用观测序列窗口计算，缺交易日不会插值；日历对齐缺失策略为后续明确候选，不与显式null混用。

字段：OHLC CNY/share、volume股、factor无量纲、suspended/listed/delisted布尔；财务value CNY、period_end期间、revision整数；manifest含schema/version/source/license/calendar/corporate_actions/files(path/hash)。完整供应商标准化模式尚未形成，不接未知外部数据。

指标m04.2：输入仅有限int/float/null，bool和NaN/Inf拒绝；每序列≤1,000,000点，整数N≤100,000；REF允许0，其他N≥1。运行溢出抛ValueError；除零输出null。所有入口共享校验。MA/SUM滚动和，HHV/LLV单调队列；EMA状态递推，缺失重置；RSI简单窗口涨跌和，平盘null；MACD固定12/26/9，2倍柱；BOLL总体标准差与2倍带，窗口均值只算一次，方差仍O(N)，没有宣称所有指标O(1)。批量通过同一Stream状态机，但独立黄金/朴素窗口参考校验语义。公式入口显式识别并拒绝BACKSET、FILTERX、PEAK、PEAKBARS、REFX、TROUGH、TROUGHBARS及ZIG，返回FUTURE_FUNCTION_DETECTED；该名单是已知未来函数护栏，不代表全部公式语言的完整未来函数分类。Stream.invalidate(new_revision)后拒绝更新，调用者必须重建新版本实例，禁止旧状态继续；没有自动历史修订订阅。

受控AST仅字段、六基础函数及RSI、四则向量运算。MACD/BOLL为多列calc输出，尚不支持公式元组/字段选择；无任意属性、索引、导入、eval、赋值。基础函数子集语义自定义明确，不声称完整通达信兼容（RSI平滑、EMA种子/缺失规则尤其不同）。公式4096字、256节点、20M节点点积预算。

API：GET /api/v1/snapshot → version,source,license,schema_version,synthetic,rows(10000×31)；GET /bars/{instrument}→version,indicator_version,rows,ma(3)；POST /indicators/evaluate接收version、instrument_id及formula，仅按该已发布版本的O/H/L/C/V序列计算并返回日期、结果及指标版本，拒绝过期版本和已知未来函数；GET /facts?as_of →version,rows；POST /backtests 请求见回测配置，响应run_id/result，实验JSON追加独立随机文件。错误AUTH_REQUIRED(401)、HOST_DENIED(403)、INVALID_*等(422)；标准业务异常转422，尚无完整OpenAPI字段约束模型。WS子协议pfrt+临时token，事件version/sequence/generated_at/rows(1000)，1Hz；UI发现版本或序列缺口断线取全快照重连。报价明确是后台合成tick模拟，与持久历史日线分开。

回测输入initial_cash,fee_rate,lot,rule_version,signals(date,instrument_id,quantity,optional required_period)。不内置买卖策略，外部显式信号列表；required_period通过当日PIT事实检查。下一日历日开盘成交，原始价格；不满足成交条件当日拒绝不无限挂单；长期仅多头、整手、资金约束、无当日信号当日成交（T+1等价受限日线模型），停牌/未上市/退市/缺价拒绝。synthetic-long-only-v1只适用本测试规则，不覆盖A股所有板块/涨跌停、佣金最低费/税费；未知rule_version拒绝。Decimal资金和费用（每笔分位四舍六入五成双），份额拆分和现金分红，未实现配股等复杂公司行动。每日收盘估值，缺价沿最后价格并显式stale_prices，NAV=现金+仓位市值；收益末值/初始-1；回撤由初始净值起历史峰值计算。实验保存完整manifest/hash、指标/规则/代码语义版本、配置hash、账本及拒绝原因。不是正式完整回测引擎。

普通Web测试会话由独立profile sessionStorage注入，原生由受限来源IPC读取本次进程环境临时token；均限制loopback、Origin与Host。此为合成测试认证，不是生产会话管理/OS隔离。无真实凭证；不可信脚本及交易不开放。UI保存自选标的ID/工作空间，不保存账户。原生构建使用round4/native-target独立目录。
