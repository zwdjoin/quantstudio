# INSTRUMENT_MODEL

状态：详细设计草案，未冻结，未取消任何原始需求。

master 单一归属。instrument_id不可重用；issuer_id与listing_id分离；symbol_alias含市场、起止时间、来源与版本。退市保留实体及有效区间，历史标的池不从今日列表反推。公司行动与复权属于datasets/quotes契约。验收：代码复用、退市、跨交易所别名时点查询。
