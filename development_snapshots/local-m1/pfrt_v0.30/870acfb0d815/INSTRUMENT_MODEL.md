# 金融标的主数据（schema 2）
master单独归属backend/src/pfrt/master。instrument_id为INS_命名空间内部ID，首次分配后不得改绑issuer/exchange/asset_type；供应商代码仅是带valid_from（含）/valid_to（不含）的alias，历史名称随alias保存。issuer_id独立标识发行人，issuer实体可随不可变数据版本保留历史名称。
首期实施CN/XSHG、XSHE/equity日线；内部统一ID和issuer引用为后续债券/期货/期权/基金/海外预留，不声称其市场规则已支持。未知资产/交易所拒绝。上市含listed_on，退市日delisted_on不含；历史status查询可返回NOT_LISTED/LISTED/DELISTED。同交易所代码有效期重叠拒绝，历史代码可复用但不能在同一时点映射两个永久ID。
日历按当地日期严格升序且唯一，每交易日带早盘/午盘session，当前时区Asia/Shanghai；UTC时点由ZoneInfo转换，不能将UTC日期片段当本地交易日。previous/next查询严格小于/大于参数，无更早/更晚日返回null，不推造假期。测试数据的weekday日历是合成输入，未冒充真实交易所假期记录。
