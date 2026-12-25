# V1.4 Phase 1 供应商评估

评估日期 2026-12-24。公开资料桌面核查，未购买、未调用付费接口、未下载行情。报价及权益以购买时合同和权限页为准。候选顺序为用户确认的优先级，尚未选定生产供应商。

## 冻结范围

个人单用户本地研究，沪深北 A 股及美国主要交易所股票，收盘日线、主数据、公司行动、报表、基本面、交易日历及 PIT。排除实时、分钟、Tick、Level-2、对外分发和多用户服务。覆盖宣传不等于已核实逐证券完整性，尤其北交所、退市和历史代码。

## 候选比较

|供应商|覆盖与历史|接口、更新与限制|费用及结论|
|---|---|---|---|
|聚宽 JQData|官方 FAQ 称 A 股行情、财务及市值自 2005 年起；有证券资料、公司行动相关数据、交易日和财务接口。北交所逐类覆盖、退市及历史修订待核。|本地 jqdatasdk，get_price、get_all_securities、get_fundamentals 等；权限和流量按账号核查。官网公告自 2026-08-01 停止支持非中国大陆 IP，须核对使用地点。财务查询日期语义和可还原披露版本须实测。|本地数据与网站会员分开；具体套餐报价和流量待询。中国第一候选，许可及访问地点未确认。|
|Tushare Pro|A 股日线文档称全部历史，停牌期间 daily 不返回记录；股票基础、复权因子、分红、财务指标、交易日历有接口。北交所与退市覆盖待核。美股日线和财报单独授权。|Python SDK / HTTP，daily 盘后约 15–16 时入库，权限总表列 15–17 时；频次按积分和接口，daily 文档示例 5000 积分每分钟 500 次、每次 6000 行。财务指标接口每次最多 100 条。复权 pro_bar 在 SDK 动态计算。|官方表列基础 200/500 元每年对应 2000/5000 积分档；美股日线另列 2000 元、财报 500 元每年。仅参考公开个人报价。中国第二候选。|
|Tiingo|美国股票 EOD、证券元信息、拆股分红调整；厂商称部分标的有 50 年以上历史，实际随标的与套餐变化。基本面单独核对权限。|REST EOD prices / metadata、fundamentals；EOD 更新和修订时间待实测。价格页所列两档请求上限分别为每小时 50 / 10000、每日 1000 / 100000，带宽与符号数另有限制。permaTicker 有助识别换码。|价格页列 Starter 免费、Power 30 美元/月；基本面另询附加项价格。Starter 不可持久化，Power 的适用范围须依条款核对。美国第一候选，但 Starter/Trial 禁止持久化，必须先核对适用套餐。|
|Massive|美国股票参考数据、日聚合、拆股分红、SEC 财务与比率。官方称美股聚合历史始于 2003-09-10；套餐可查询窗口分别为 2/5/10 年及全部。|REST aggregates、reference tickers、financials、splits/dividends；部分套餐提供 Flat Files，日文件收盘后生成。请求限制及授权范围按套餐和端点确认。财报 filing_date 可能是最近一次申报日期。|Stocks Basic 免费、Starter 29、Developer 79、Advanced 199 美元/月为公开展示价；Financials & Ratios 单列 29 美元/月。美国第二候选，个人与专业资格及交易所条款须核查。|

## 来源

- [聚宽 JQData 使用说明](https://test.demo.joinquant.com/help/api/doc?id=10273&name=JQDatadoc)、[FAQ](https://www.test.demo.joinquant.com/help/api/help?name=faq)、[数据字典](https://www.joinquant.com/data)
- [Tushare 权限和费用](https://tushare.pro/document/2?doc_id=290)、[daily](https://tushare.pro/document/2?doc_id=27)、[复权](https://tushare.pro/document/2?doc_id=146)、[财务指标](https://tushare.pro/document/2?doc_id=79)、[数据目录](https://tushare.pro/home/)
- [Tiingo EOD](https://www.tiingo.com/documentation/end-of-day)、[基本面](https://www.tiingo.com/documentation/fundamentals)、[价格](https://www.tiingo.com/pricing)、[EOD 产品](https://www.tiingo.com/products/end-of-day-stock-price-data)
- [Massive REST](https://massive.com/docs/rest/stocks/overview)、[历史范围](https://massive.com/knowledge-base/article/how-much-historical-stock-data-does-massive-have)、[参考数据 FAQ](https://massive.com/knowledge-base/categories/reference-data)、[股票价格](https://massive.com/stocks)、[Flat Files](https://massive.com/docs/flat-files/stocks/overview)

## 决策门槛

先取得适用许可，再做授权样本对比。许可详见 [矩阵](DATA_LICENSE_MATRIX.md)。历史深度、价格与覆盖以实际套餐及样本核验。尚未进行供应商质量排名或采购。

## 能力与待核验边界

|能力|聚宽|Tushare|Tiingo|Massive|
|---|---|---|---|---|
|主数据|get_all_securities，退市时点待核|[stock_basic](https://tushare.pro/document/2?doc_id=25) 列出 SSE/SZSE/BSE，历史状态需分批核查|EOD metadata、permaTicker；换码映射需核查|日期化 reference tickers，需自行构建历史目录|
|日线与行动|get_price；复权口径需固定，行动明细权限待核|daily 原始价、复权因子、dividend；停牌不返回|EOD raw/adjusted、split/dividend 字段|aggregates、splits/dividends；Flat Files 价格未复权|
|财务与 PIT|get_fundamentals；历史可用时间和修订需书面及样本核验|fina_indicator 有 ann_date、period，公告日期不证明完整修订历史|财务附加产品有 asReported 语义，完整披露与修订时点待核|财务来自 SEC；filing_date 可能指最近申报，首次申报需查 EDGAR Index|
|交易日历|get_trade_days，交易所范围待核|trade_cal，按交易所核查|完整历史交易日历及提前收市接口待确认|marketstatus/upcoming 提供近期节假日，历史日历完整性待确认|

以上为文档能力，不代表逐接口实测。聚宽 [价格处理规则](https://file.joinquant.com/b3820d1a2087516d592c2b5ae70e2e37/聚宽接口%20get_price%20和%20get_bars%20处理规则.pdf)、[Massive 财报时点说明](https://massive.com/knowledge-base/article/when-does-massive-scrape-edgar-company-filings-for-financial-reports)、[Massive 日历](https://massive.com/quote/market-status) 提供进一步核查入口。
