# 字段语义

| Tushare daily 字段 | 捕获字段 | 文档证据 |
|---|---|---|
| ts_code | instrument_id | 使用操作员提供的代码映射，身份有效期仍需独立验证 |
| trade_date | trade_date | YYYYMMDD 转 ISO 日期 |
| open/high/low/close | 同名 | 不复权日线，保留返回数值 |
| vol | volume | 手，不含盘后成交量 |
| amount | turnover | 千元，不含盘后成交额 |

依据 [daily 官方说明](https://tushare.pro/document/2?doc_id=27)。字段精度及舍入边界未获充分证明。捕获保留原单位，比较时必须由有效签署的字段语义证据提供单位和比例。TDX 原始量额单位继续 UNKNOWN。停牌期间接口不提供数据，缺行不能自动判为停牌。ETF 和指数需使用各自接口及语义，本适配器只声明 A 股 daily。
