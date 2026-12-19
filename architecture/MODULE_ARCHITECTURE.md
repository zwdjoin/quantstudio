# 领域边界与复用

ARCH-加下表代号为稳定模块号。依赖列仅列领域直接依赖，统一入口鉴权、应用层组装和测试替身不构成反向导入。独立运行指可用给定输入单测或离线调用，不要求独立部署。每行独占对应能力及写模型，其他域只取 CONTRACT-同代号 的返回值或版本引用。PRODUCT、QUALITY 是治理域。

代号|职责|调用域|可独立使用|首期边界
---|---|---|---|---
MASTER|标的与市场|DATA|日历回放|A股、ETF、失效合约检索
DATA|数据中心与导入|SEC|离线快照|日线、PIT、公司行动
QUOTE|行情中心|MASTER DATA|历史重放|日K、自选目录报价
IND|技术与公式|QUOTE|黄金向量|常用函数、受控表达式
FUND|基本面|MASTER DATA|财报夹具|三表基础字段
QUANT|统计与事件研究|DATA|矩阵计算|分布、相关
FACTOR|因子研究|QUANT IND FUND|截面夹具|定义引用，归因后置
SCREEN|跨资产筛选|IND FUND MASTER|固定池|模板与快照
EVENT|事件与经济日历|DATA MASTER|离线时间线|公告与财报
RULES|市场规则与成本|MASTER|历史规则表|日线约束
LEDGER|账本与结算|RULES|账本重放|回测与手工导入分账
PORT|组合与估值|LEDGER QUOTE|持仓快照|手动流水对账
PERF|绩效分析|QUANT|手算曲线|基础绩效
RISK|风险分析与限额|PORT QUANT|情景快照|集中度，实盘禁用
BACKTEST|策略、优化与回测|SCREEN RULES LEDGER PORT PERF|事件回放|日线有限规则
TRADE|账户同步与交易|RISK RULES LEDGER SEC|模拟适配|仅设计，无真实路由
TASK|任务与自动化|SEC|本地队列|后台执行与补偿
ALERT|跟踪、预警与消息|TASK SCREEN EVENT|事件回放|本机提醒
RESEARCH|研究环境与实验|TASK DATA|离线复现|只读SDK与归档
KNOW|个人知识库|SEC|本地全文检索|Markdown与实验链接
REPORT|研究报告|RESEARCH|本地模板|结果摘要
AI|研究助手|KNOW DATA TASK|本地模型可选|仅契约
UI|终端与工作空间|QUOTE SEC|离线布局|行情、研究、看板
SEC|身份、权限与审计|无|策略夹具|默认拒绝
OPS|设置、备份、平台与扩展|SEC|独立恢复|本机升级与备份
QUALITY|质量与验收|无|独立CI|L1至L5
PRODUCT|产品能力与范围|无|静态矩阵|单用户本地范围

应用层按用例注入端口。例如 UI 的研究页通过用例层请求 BACKTEST，任务执行器按注册表启动处理器，TASK 无需导入策略。RESEARCH 只保管结果，REPORT 只组合引用。供应商连接与导入导出归 DATA，通用计算工具通过用例路由到定义所有者。因子选择作为预计算输入传入策略。SEC 仅发能力，不能代替 TRADE 下单。模拟、研究、实盘可复用无副作用的 RULES 和分录算法，严禁共享可写账户。
