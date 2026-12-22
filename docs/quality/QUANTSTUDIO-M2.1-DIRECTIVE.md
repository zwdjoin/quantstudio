# QuantStudio M2.1：金融语义证据补齐与标准模型契约完善

项目：QuantStudio  
仓库：https://github.com/zwdjoin/quantstudio

研发总入口：Issue #15  
数据源与授权：Issue #17  
标准模型：Issue #18  
M2 模型实现：PR #57

## 一、任务背景

QuantStudio M2 已完成金融数据标准模型设计、契约实现和独立评审。

已完成：
- 供应商无关的金融数据标准模型。
- Instrument、Market、TradingCalendar。
- DailyBar、IntradayBar。
- CorporateAction、FinancialStatement。
- DataSource、DataProvenance、DataRevision。
- 多来源冲突裁决。
- 单位与精度基础模型。
- 严格 PIT 查询契约。
- Schema fingerprint 和兼容规则。
- 27 项模型契约测试。
- 93 项 Center、金融数据及 Registry 回归。
- 三位 MAEF Reviewer 独立审查。
- PR #57 完整 GitHub CI 通过。

PR #57 当前为 open，尚未合入 main。

当前明确保留的待确认事项：
1. 市场交易时段 DST 和跨午夜规则。
2. 各市场和资产类型的单位与精度目录。
3. 公司行动日期之间的业务关系。
4. 前复权、后复权及复权因子的具体计算口径。

本轮目标是解决这些金融语义问题，完善 M2 契约，为 Adapter 开发建立可靠基础。

## 二、执行原则

### 1. 不重复建设

首先检查：
- 最新 main。
- PR #57 当前 head。
- docs/architecture/data-model/。
- backend/src/pfrt/datasets/standard_model.py。
- backend/tests/center/test_standard_model.py。
- Issue #15、#17、#18。

复用 M2 已有成果。

不要重新实现 Instrument、ProviderRegistry、PIT 和 Schema fingerprint。

### 2. 证据优先

每一项新增金融规则必须有明确依据。

优先采用：
- 交易所官方规则。
- 监管机构公开文件。
- 交易所技术规范。
- 官方金融数据标准。
- 数据供应商正式技术文档。
- 有明确版本和适用范围的行业规范。

必须区分：
- 官方规则。
- 行业惯例。
- 供应商特定口径。
- QuantStudio 内部设计选择。

不能将供应商口径误认为交易所统一标准。

没有可靠依据的事项继续标记为 UNKNOWN 或 PENDING。

### 3. 数据安全

仅使用合成数据和公开技术资料。

禁止：
- 读取或上传真实通达信行情。
- 使用真实数据库副本。
- 使用真实金融数据派生样本。
- 访问未经授权的供应商接口。
- 将凭据提交 GitHub。

真实金融数据继续只在用户授权的本地环境中验收。

## 三、第一阶段：PR #57 集成

重新检查 PR #57。

确认：
- 最新 head。
- GitHub CI。
- 独立审查。
- Review Thread。
- 合并条件。
- 是否有新提交。

满足项目要求后合入 main。

合并后以 main 最新提交作为 M2.1 基线。

不要在旧的 M2 分支上继续堆积新任务。

## 四、第二阶段：交易时段、时区和 DST

这是本轮第一项重点。

研究不同市场的交易时间语义。

至少覆盖：
- 中国沪深证券市场。
- 香港证券市场。
- 美国证券市场。

研究内容：

1. 市场时区。
2. 正常交易时段。
3. 开盘集合竞价。
4. 收盘集合竞价。
5. 午间休市。
6. 节假日。
7. 临时休市。
8. 夏令时。
9. 冬令时。
10. 跨午夜交易。
11. 夜盘交易。
12. 特殊交易日安排。

重点明确：

交易日不一定等于自然日。

行情时间戳不一定等于 UTC 日期。

跨午夜交易不能简单按自然日切割。

### 实现要求

建立统一 TradingSession 模型。

建议研究以下字段：

- market_id
- session_id
- trading_date
- session_type
- local_start_time
- local_end_time
- timezone
- utc_start
- utc_end
- session_sequence
- is_overnight
- calendar_version
- effective_from
- effective_to

字段最终以证据和现有模型为准，不要求机械照搬。

必须处理：
- DST 切换。
- 重复本地时间。
- 不存在的本地时间。
- UTC 转换。
- 跨午夜。
- 特殊交易日。

不得只使用固定 UTC 偏移量替代时区规则。

## 五、第三阶段：市场单位与精度目录

建立统一 Unit Registry。

按市场、资产类型和字段定义单位规则。

重点研究：

### 价格
- 原始价格单位。
- 计价货币。
- 最小报价单位。
- 价格精度。
- Tick Size。
- 特殊证券报价规则。

### 成交量
- 股。
- 手。
- 合约张数。
- 其他资产类别数量单位。

### 成交额
- 元。
- 港币。
- 美元。
- 其他计价货币。

### 其他字段
- 复权因子。
- 利率。
- 收益率。
- 债券价格。
- 期货合约乘数。

### 实现要求

每个单位定义必须包含：

- unit_id
- dimension
- symbol
- canonical_unit
- scale
- precision
- rounding_mode
- applicable_market
- applicable_asset_type
- applicable_field
- effective_from
- effective_to
- evidence_reference
- verification_status

单位转换必须显式、确定、可复现。

禁止根据数值大小猜测单位。

禁止将不同来源的成交量直接合并。

UNKNOWN 单位不能进入严格金融计算和正式标准化发布。

## 六、第四阶段：公司行动日期和业务关系

完善 CorporateAction 模型。

重点区分：

- announcement_date
- record_date
- ex_date
- payment_date
- effective_date
- available_at

根据不同公司行动类型确定适用字段和关系。

研究：
- 现金分红。
- 送股。
- 转增。
- 配股。
- 拆股。
- 合股。
- 其他资本结构变化。

必须明确：

公告时间不等于除权除息日。

股权登记日不等于支付日。

业务生效日不一定等于信息可用日。

不同市场可能存在不同规则。

### 测试要求

构建合成案例：

1. 正常分红。
2. 送转股。
3. 配股。
4. 拆股。
5. 同一公司连续多次公司行动。
6. 公司行动后历史行情修订。
7. 同一事件不同来源日期冲突。
8. 公告时间晚于事件生效日。
9. available_at 未知。

验证事件关系、历史版本和 PIT 查询正确性。

## 七、第五阶段：复权计算口径

建立 QuantStudio 自己的复权计算规范。

研究：

### 不复权
保留交易所原始行情。

### 前复权
明确参考基准日和历史价格调整方式。

### 后复权
明确参考基准日和历史价格调整方式。

### 复权因子
明确：
- 因子来源。
- 计算方法。
- 精度。
- 基准日。
- 生效时间。
- 修订版本。

必须研究现金分红、送股、转增、配股和拆并股的影响。

### 核心要求

1. 原始行情永远不可覆盖。
2. 复权数据属于派生数据。
3. 复权结果必须能够追溯到原始行情和公司行动。
4. 不同供应商的复权结果不能默认一致。
5. 复权计算规则必须版本化。
6. 基准日发生变化时必须能够重建结果。
7. 历史修订后能够识别受影响的派生数据。
8. 严格 PIT 必须避免使用未来才可知的公司行动信息。

使用手工可计算的合成案例验证公式。

对每个案例同时提供：
- 原始价格。
- 公司行动。
- 复权因子。
- 前复权结果。
- 后复权结果。
- 计算过程。
- 精度和舍入规则。

无法确定的市场特殊口径必须保留待确认状态。

## 八、第六阶段：统一证据登记机制

为以上金融语义建立 Evidence Registry。

每项规则记录：

- rule_id
- rule_name
- domain
- applicable_market
- applicable_asset_type
- rule_description
- source_title
- source_organization
- source_url
- source_version
- publication_date
- effective_date
- retrieved_at
- verification_status
- implementation_reference
- test_reference

状态建议：

- VERIFIED_OFFICIAL
- VERIFIED_STANDARD
- VERIFIED_PROVIDER_SPECIFIC
- INTERNAL_POLICY
- PENDING
- UNKNOWN

禁止把 INTERNAL_POLICY 标记为官方规则。

供应商特定口径不能自动推广到整个市场。

## 九、第七阶段：契约实现与测试

新增 M2.1 契约测试。

重点覆盖：

### 交易时段
- DST。
- UTC 转换。
- 跨午夜。
- 重复时间。
- 不存在的时间。
- 休市。
- 特殊交易日。

### 单位
- 显式换算。
- 精度。
- 舍入。
- 不同维度拒绝转换。
- 不同来源单位冲突。
- UNKNOWN 阻断。

### 公司行动
- 日期关系。
- 多事件。
- 历史修订。
- 来源冲突。
- PIT。

### 复权
- 前复权。
- 后复权。
- 公司行动组合。
- 复权基准日。
- 历史重算。
- 版本追溯。
- PIT 防未来函数。

测试必须同时覆盖正常场景和边界场景。

不得仅通过字段存在性测试。

## 十、MAEF 独立评审

建议至少四个独立评审方向：

Agent A：
交易时间、交易日历、DST。

Agent B：
金融单位、精度和换算。

Agent C：
公司行动、复权计算和历史版本。

Agent D：
PIT、数据血缘和 Schema 兼容。

主 Agent 负责统一模型和代码集成。

各 Agent 使用独立工作区。

存在规则争议时记录不同意见，不得为了通过测试而人为消除争议。

## 十一、交付与 GitHub 管理

优先建立：

docs/architecture/data-model/evidence/

docs/architecture/data-model/M2.1/

测试放入现有 backend/tests 对应目录。

交付：

1. 市场交易时间规则文档。
2. 市场单位和精度目录。
3. 公司行动日期语义规范。
4. 复权计算规范。
5. Evidence Registry。
6. 新增标准模型契约。
7. 合成金融计算样例。
8. 自动化测试。
9. MAEF 独立审查记录。
10. 更新 Issue #15、#17、#18。

按照完整模块拆分 PR，避免过度拆分造成集成负担。

## 十二、Adapter 开发准入条件

本轮完成后，再判断哪些市场和资产类别已经具备 Adapter 开发条件。

不得因为某个市场规则已明确，就假设所有市场都已明确。

建立市场与数据集的能力矩阵：

- 规则已核实。
- Schema 已稳定。
- 单位已核实。
- PIT 已通过。
- 测试已通过。
- 授权待确认。
- Adapter 开发准入状态。

允许对已完成验证的市场进入下一阶段 Adapter 研发。

其他市场继续保持 PENDING。

## 十三、研发执行要求

现在开始执行。

先检查 PR #57，完成合并条件核查。

随后开展 M2.1 研究、实现、测试和独立审查。

不要只生成研究文档。

不要虚构金融规则。

不要将不同市场规则混为一谈。

不要使用真实行情测试。

不要提前开发未经契约验证的 Adapter。

普通技术问题自主解决。

涉及付费数据源、供应商授权、真实数据外发和正式数据库迁移时再请求用户决策。

最终以可追溯的证据、确定性计算、可运行代码和自动化测试作为交付标准。