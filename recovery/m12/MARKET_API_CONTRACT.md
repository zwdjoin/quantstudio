# 本机行情API v1
服务入口为pfrt.market.serve；只绑定127.0.0.1:8785。未接入原基础health服务，业务API需明确启动。运行时注入不同用途随机凭证；无硬编码凭证、真实供应商或交易接口。

先验证Host严格等于127.0.0.1:8785，Origin只允许http://127.0.0.1:5184及macOS tauri://localhost。无Origin、null或通配来源拒绝。Web POST /session用一次性配对码换取HttpOnly、SameSite=Strict的一小时Cookie，仅HTTP本机使用；进程重启会清除会话并要求重新配对。Tauri主窗口从受来源检查的IPC读取仅在内存中的临时Bearer；Web来源不能使用此Bearer。此设计是本机评审边界，不声称抵御同用户恶意进程或已攻陷的WebView。Windows/Linux原生Origin未验收。

请求体累计最大64KiB，未知字段由Pydantic拒绝。查询最大100标的、10000行；K线最大10001行。重型Center/DuckDB查询通过最多2个工作线程执行，等待名额超过200ms返回503，非事件循环内同步计算。生产级进程隔离、持续并发负载与正式远程认证未验收；不开放外部网络服务。

|方法与路径|请求|响应|
|---|---|---|
|GET /api/v1/bootstrap|必填as_of（带时区）|持久化目录及最后可用历史报价、版本/源/质量/合成标记、自选配置|
|GET /api/v1/master|on日期、search≤80字符|含别名历史与历史状态的标的，最多1000条|
|GET /api/v1/calendar|on日期|历史交易时段、前/后一交易日|
|POST /api/v1/bars|instrument_id/start/end/as_of/price_view/anchor|原始或指定基准复权研究日线、成交量/金额及版本元数据|
|POST /api/v1/query|MarketQuery：version/dataset/as_of/instruments/start/end/limit|facts/actions/factors/market_bar原始事实；显式时点且锁定版本|
|GET /api/v1/preferences|无|revision及workspace|
|PUT /api/v1/preferences|expected_revision及workspace|CAS提交后的revision；冲突409|

契约源为正式Pydantic；packages/contracts/market-schema-v1.json、market-openapi-v1.json及market.ts由scripts/m12_contracts.py生成并检查一致性。响应包有正式Schema；多数据集rows的字段和主键沿用DATA_SCHEMA.md，当前OpenAPI rows仍为通用对象，未声称逐字段响应验证已经完备。

错误：401 AUTH_REQUIRED；403 HOST_DENIED/ORIGIN_DENIED；413 BODY_LIMIT；422请求Schema/金融校验/查询范围错误；409 PREFERENCE_CONFLICT；503 CAPACITY_LIMIT。没有发布金融数据、执行脚本或交易接口。

日线成交量单位为股，合法数量为非负整数（Decimal文本，禁止小数股）；成交额CNY。复权价只为研究视图，非账户成交价。财务事实保留原始unit（CNY/CNY_1000）和Decimal文本；不在查询中静默换算。未来标准化视图必须带原始事实引用、目标单位及转换版本，当前未实施。

收尾增量：Bootstrap由DuckDB完成PIT修订选择、历史计数及最新报价，返回completeness=COMPLETE；目录超过10000拒绝。bars/query返回returned_count与COMPLETE，超过上限返回422 QUERY_LIMIT_EXCEEDED。master增加offset/limit/total_count/returned_count/has_more及COMPLETE/PARTIAL，不再静默截断；公司行动更正过滤在SQL LIMIT之前执行。Pydantic、JSON Schema、OpenAPI与TypeScript同步生成并校验。

总请求预算15秒；请求体超时408 BODY_TIMEOUT，总时限504 REQUEST_DEADLINE，查询等待结果预算5秒超时504 QUERY_DEADLINE（后者为HTTPException detail字段）。超过200ms未获得2个执行名额之一仍返回503。响应发送前再次检查总预算。具体执行中断与线程限制见M12_CLOSEOUT_LIMITS.md，不把客户端超时等同后台线程已被强杀。
