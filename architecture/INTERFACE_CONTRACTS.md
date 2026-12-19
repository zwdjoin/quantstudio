# 领域端口 v1 · 设计目标

CONTRACT-加域代号，端口供受信任的应用层使用，不自动暴露成 HTTP。输入默认非空。查询携带 request_id、已认证主体、dataset_version、as_of UTC、deadline；写命令附 idempotency_key 和预期修订，非数据请求省略快照。返回 schema_version、request_id、结果、warnings、有效版本、quality、next_cursor 和 complete。金额为十进制字符串附单位币种，时间为带偏移 ISO，缺值返回 null 和原因。错误为 code、field、retryable、trace_id，不回传堆栈或令牌。

域|操作|输入|输出|典型拒绝
---|---|---|---|---
MASTER|Resolve|市场、代码、交易日|永久ID、发行人、时段|AMBIGUOUS
DATA|Snapshot|来源批次或版本、键、时点|发布回执或事实页|QUARANTINED
QUOTE|Bars|标的、区间、价格基准|量价、交易状态|BAD_ANCHOR
IND|Evaluate|定义、参数、时间轴|多列序列及掩码|NON_CAUSAL
FUND|Statements|发行人、报告期、口径|报表及派生比率|UNIT_CONFLICT
QUANT|Analyze|对齐矩阵、窗口|统计量、样本数|SHORT_SAMPLE
FACTOR|Exposure|截面、池、定义|暴露、覆盖率、IC|POOL_MISMATCH
SCREEN|Select|历史池、谓词树|入选及排除原因|TYPE_MISMATCH
EVENT|Timeline|主题、地区、时间窗|事件、预告与实际值|UNKNOWN_TIME
RULES|Check|订单、账户切片、规则日|可成交边界与费用|RULE_GAP
LEDGER|Post|命名空间、流水、序号|余额、冻结与分录|UNBALANCED
PORT|Value|仓位、币种、估值日|净值、权重、现金流|NO_MARK
PERF|Measure|净值、外部现金流、基准|收益、回撤及区间|BAD_BASE
RISK|Assess|敞口、拟单、限额|风险值或拒绝理由|STALE_LIMIT
BACKTEST|Simulate|策略、历史时钟、成本|成交、账本、绩效|UNSUPPORTED_RULE
TRADE|Reconcile|隔离账户、外部序号|委托状态、差异|ORDER_UNKNOWN
TASK|Schedule|任务类型、输入引用、幂等键|run、进度、租约|STALE_FENCE
ALERT|Subscribe|条件、频率、渠道|去重消息与快照|CHANNEL_DENIED
RESEARCH|Record|环境锁、结果引用|实验清单及摘要|UNPINNED
KNOW|Search|主体、关键词、版本|许可片段和出处|ACL_DENIED
REPORT|Render|模板、实验及引文|带版本文稿|BROKEN_REF
AI|Draft|目的、模型策略、问题|引用草案与成本|EGRESS_DENIED
UI|SaveLayout|窗口树、分组、预期版本|偏好修订号|CONFLICT
SEC|Authorize|主体、动作、资源、用途|短期能力或拒绝|FORBIDDEN
OPS|Restore|备份清单、目标、模式|校验差异、恢复记录|NEWER_SCHEMA
QUALITY|Verify|范围、指纹、必测集|分级状态与证据|STALE_EVIDENCE
PRODUCT|Capabilities|平台、版本、授权标志|可用功能与限制|UNKNOWN_FEATURE

## 本机边界

沿用 M1.2 行情协议作迁移起点，新增版本先在 packages/contracts 形成 Pydantic → JSON Schema/OpenAPI → TS 差异测试，破坏性变化另发主版本。示例目标只读 POST /api/v2/bars，传 instrument_ids、start、end（当地交易日，含两端）、price_mode、anchor_date（复权必填）和上述快照上下文。按标的、日期升序，游标绑定主体、过滤器与版本。上限 100 标的、每页 10000 行、累计请求体 64 KiB，超限拒绝或显式下一页，最后一页 complete=true。旧 v1 K线最多 10001 行，不能静默迁移。

401 重新配对，403 禁止，409 版本或幂等冲突需重读，413 过大，422 语义错误，429/503 仅对幂等读取限次退避，504 超时查询提交状态。重计算返回 202 和 run_id，通过受权状态端口轮询。相同键不同载荷哈希拒绝。用户偏好 CAS 失败不可静默覆盖。

事件信封 v1 含 event_id、stream、epoch、seq、type、version、occurred_at、payload_ref。订阅先取快照及水位，接续水位之后的消息；重复去重、跳号或 epoch 变化重取。行情可按标的合并显示，任务状态可重读，账务必须从持久流水逐条补齐。WS 握手与订阅分别鉴权，禁用 URL 令牌。
