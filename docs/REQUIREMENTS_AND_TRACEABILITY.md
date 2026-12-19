# 需求管理与追踪说明

## 1. 需求来源及权威性

仓库中的需求登记文件是持续维护的工作基线：
- `SOURCE_REQUIREMENTS.csv`：需求来源登记；
- `REQUIREMENTS.csv`：规范化需求候选；
- `TRACEABILITY.csv`：来源到需求的映射。以 requirement_id 联查 REQUIREMENTS.csv 中的任务、测试和验收编号，并对照 [架构追踪表](../architecture/TRACEABILITY.csv)；
- `TASK_BACKLOG.csv`：开发任务候选；
- `TEST_ACCEPTANCE.csv`：测试用例及验收候选；
- `CAPABILITY_OWNERSHIP.csv`：跨模块能力归属；
- `LEGACY_CROSSWALK.csv`：历史编号/需求映射；
- `QUESTION_COUNT_AUDIT.csv`：问题数量及覆盖核对辅助材料。

CSV登记不是原始聊天记录的替代品，也不代表其中每条需求已经实现、测试或验收。

## 2. 来源分类必须保留

每条需求至少应能区分：
1. 用户确认：用户明确提出或确认的产品要求；
2. 助手建议：助手提出的范围、优先级、技术或验收建议，未经用户确认不升级为用户承诺；
3. 合规/安全约束：受法律法规、数据授权、交易规则、隐私和系统安全约束的事项；
4. 待决事项：信息不足、供应商/市场/口径未定或需要用户决策的事项。

如旧记录未保留来源分类，标记为待核对，不得猜测补齐。

## 3. 12个需求模块

1. 用户角色与产品定位；
2. 标的范围；
3. 行情能力；
4. 技术分析、指标与公式；
5. 基本面与财务数据；
6. 量化研究、统计、回测及组合风险；
7. 数据底层、采集、存储与治理；
8. UI交互与工作空间；
9. 交易账户、模拟及真实交易边界；
10. 筛选器、研究工具、知识库、AI与自动化；
11. 部署、权限、性能、稳定性、升级与质量；
12. 总体需求汇总、范围基线、跨模块统一及追踪管理。

现有PRD和登记库覆盖主要模块，但需注意历史资料中的原文缺失和人工转录限制（见 `COVERAGE_AUDIT.md`）。

## 4. 跨模块公共能力归并原则

同一能力只设一个权威实现和明确责任域，通过稳定契约供其他模块使用。重点公共能力包括：
- 标的主数据、唯一标识、历史状态及交易日历；
- 数据源、授权、原始数据、标准化、版本、质量和血缘；
- 时间/时区、币种/单位、交易规则及费用模型；
- 指标/公式/因子定义、版本、计算引擎和结果缓存；
- 统一任务调度、日志、通知、预警及审计；
- 历史时点（PIT）查询、数据快照及实验复现；
- 账户/组合账本、估值、收益率及风险口径；
- 导入导出、备份恢复、配置、权限和扩展接口；
- AI模型适配、工具授权、引用和费用记录。

不得在不同模块重复实现同一金融计算口径；如存在不同定义，必须明确命名、版本和适用场景。

## 5. MVP与优先级

MVP是首个可运行、可验证的研究闭环，不等于长期产品边界。P0/P1/P2是建议实施优先级，具体分配须结合依赖和用户确认：
- P0：工程底座、国内优先的基础数据与行情、常用指标、基础财务、筛选跟踪、可信日线回测、研究资产持久化和基本知识能力；
- P1：更深的多资产研究、分钟级/高级回测、模拟交易、持续AI研究、更多海外市场、独立服务部署；
- P2：高频深度数据、广泛全球市场、插件生态、移动端、安全远程和受控实盘自动化。
真实交易安全、数据授权和核心数据完整性是对应功能的前置门槛，不得因优先级较低而省略。

以 `MVP_SCOPE.md`、`ROADMAP.md` 为规划参考；其中建议项不得覆盖用户原始需求。

## 6. 追踪链要求

新增或变更功能时，维护以下链条：

`REQ → TASK → TEST CASE → ACCEPTANCE EVIDENCE → RELEASE`

- REQ：稳定需求编号、来源类型、模块、描述、优先级、状态；
- TASK：实现任务、负责人/Agent、依赖、目标版本；
- TEST CASE：测试前置条件、输入、步骤、预期结果、金融口径及适用市场；
- ACCEPTANCE EVIDENCE：真实执行环境、提交SHA、测试命令、结果、日志/报告位置、已知限制和验收人；
- RELEASE：纳入版本、变更摘要、迁移说明和回退路径。

没有测试证据的条目标记为未验证；测试通过不自动等于产品验收通过。

## 7. 历史证据原则

保留历史PASS/FAIL、缺陷、评审和测试产物。修复后追加新证据并关联修复提交，不覆盖旧记录。历史报告不能用于证明当前HEAD状态，必须核对对应提交、依赖、操作系统、数据样本和测试范围。

## 8. 已有工程接入核对（a72f796）

以下是登记快照。后续实施与评审须对照分支最新证据。登记中的 2,606 个任务仍标未计划，2,606 个测试设计都是占位模板。已有历史实现需要按版本重新取证，不能从这些字段判断可用程度。

|来源|来源行|对应候选与处理|
|---|---:|---|
|USER|1,731|1,716 条仅有用户转录，另有 8 条含其他来源。保留确认内容，按 TBD-002 逐项核转录|
|USER_SUMMARY|566|544 条仅有摘要，另 1 条与 USER 共用 REQ-MASTER-0038。保留统一标识约束，摘要未证实的细节按 TBD-001 核原文|
|PROPOSED|241|241 条助手建议独立待评审，不能依据阶段标签开工|
|COMPLIANCE_CANDIDATE|104|97 条独立候选，7 条与 USER 共用需求。譬如 REQ-TRADE-0016 的模拟与真实交易隔离仍须执行，法律适用性另核|

[补录候选](../SUPPLEMENT_CANDIDATES.csv)另有 9 条用户摘要和 20 条建议摘要，按旧组、场景和口径核对后再关联，禁止直接累加。模块 01–05 仍缺完整原文，06–11 的转录和派生项见 [覆盖审计](../COVERAGE_AUDIT.md) 与 [待决项](../OPEN_QUESTIONS.md) TBD-001 至 005、018。

**重复与归属。** 2,573 条需求有一个来源，30 条有两个，3 条有三个。保留全部反向映射。同一归属域内没有完全相同的标题。跨域有 64 组同名（54 对、8 组三条、2 组四条），按行为、数据对象和验收出口区分，未完成全量近义复核。

- REQ-TASK-0020 与 REQ-ALERT-0019 均为数据更新失败通知。建议任务域产生失败事件，预警域负责去重与送达，用同一次重试分别验证失败记录和通知数量。
- REQ-QUOTE-0034、REQ-UI-0007、REQ-TRACK-0012、REQ-FUND-0205 均叫“快照”。分别核实行情时点、界面状态、跟踪结果和财务修订口径，保留四条，不据标题合并。
- REQ-MASTER-0003 与 REQ-TRADE-0131 均叫“美股”。纳入标的范围不授予交易权限。REQ-PRODUCT-0022 决定先回测后模拟与实盘，REQ-SEC-0029 的 P0 安全记录随切换能力启用，不提前开放交易。

### 从需求选择可验证的功能

登记按 31 个归属域组织，dependency_group 均等于 owner，无法直接用于拓扑排序。按[首期包依赖](../architecture/MVP.md)拆分，下面每个域仅列一次，横向约束贯穿各包。

|场景|归属域|候选依赖与检查|
|---|---|---|
|运行与保护|PRODUCT、PLATFORM、OPS、SEC、QUALITY、EXT|B0 起检查授权与资源上限，B8 补四平台与离线证据，扩展接口不开放任意脚本|
|建立历史数据|MASTER、DATA、IO、EVENT|B1 先标识与许可再导入，按 REQ-DATA-0074、0077 验证修订前后结果可重现|
|看盘与跟踪|QUOTE、UI、TRACK、ALERT|B1 后 B2，核对离线自选与日线，跟踪通知复用任务事件|
|研究与筛选|IND、FUND、SCREEN、TOOLS|B1 后 B3，B1+B3 后 B4，历史池按 REQ-SCREEN-0034 检查时点，检查披露前不可见|
|计算与复现|TASK、RESEARCH、QUANT|B0+B1 后 B5，锁版本与范围，重启后验证不重复发布|
|回测与资产|RULES、BACKTEST、PERF、PORT、RISK、TRADE|B4+B5 后 B6，对账成交和费用。B7 用合成流水验证首期导入，保留风险扩展，禁止真实委托|
|沉淀与恢复|KNOW、REPORT、BACKUP、AI|B5+B6 后 B7，恢复后核对引用与余额。外发和模型费用待 TBD-013，B2+B7 后再做 B8|

**排期冲突。** 84 个 MVP 候选只涉及 16 个域，缺少 QUOTE 和 IND 等闭环能力。另有 P0 1,718、P1 338、随功能上线的 P0 126 和 P2 13、全局约束 86，以及待评审 241。不能只按标签取数。首期保留 [PRD](../PRD.md) 的四平台、分钟历史保存和持仓流水导入要求，日线先行不改变这些承诺。

[架构 MVP](../architecture/MVP.md) 在 a72f796 的 20 个锚点中有 13 个 USER，6 个 USER_SUMMARY，1 个 PROPOSED。B4 的 REQ-FUND-0224“披露进度”仅是建议，不能作为已确认任务。本分支 B4 改以 REQ-DATA-0077 为时点查询锚点。财务时点验证可分别追踪 REQ-DATA-0048、REQ-DATA-0077 和 REQ-QUALITY-0072。B0 至 B3、B8 中的摘要锚点须回查 [已确认场景](PROJECT_STATUS.md) 和 PRD，不能从“日线”等标题推导供应商、付费权限或公式细节。

<details>
<summary>仓库根目录运行以下只读核对，断言检查来源对、任务、阶段、测试、验收编号和架构关联</summary>

```sh
python3 - <<'PY'
import csv
from collections import Counter

def rows(name):
    with open(name + ".csv", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))

def keys(data, *columns):
    values = {tuple(row[c] for c in columns) for row in data}
    assert len(values) == len(data) and all(all(v) for v in values), columns
    return values

s, r, t, b, u, a, p = map(rows, (
    "SOURCE_REQUIREMENTS", "REQUIREMENTS", "TRACEABILITY", "TASK_BACKLOG",
    "TEST_ACCEPTANCE", "architecture/TRACEABILITY", "SUPPLEMENT_CANDIDATES"))
src, req = "source_id", "requirement_id"
keys(s, src)
keys(r, req)
for field in ("task_id", "test_id", "acceptance_id"):
    keys(r, field)
assert keys(s, src, req) == keys(t, src, req) == {
    (i, x[req]) for x in r for i in x["source_ids"].split("|")}
assert keys(r, req, "task_id", "phase_proposal") == keys(b, req, "task_id", "phase_proposal")
assert keys(r, req, "test_id", "acceptance_id") == keys(u, req, "test_id", "acceptance_id")
assert keys(r, req, "source_ids", "source_types", "owner", "task_id", "test_id", "acceptance_id") == keys(
    a, "REQ", "SRC", "source_types", "owner", "TASK", "TEST", "ACCEPTANCE")
for data, field in [(s, "source_type"), (r, "source_types"), (r, "phase_proposal"),
                    (r, "owner"), (p, "source_type"), (b, "status"), (u, "test_design_status")]:
    print(field, Counter(x[field] for x in data))
for data, field in [(s, req), (r, "title"), (r, ("owner", "title"))]:
    counts = Counter((x[field] if isinstance(field, str) else tuple(x[k] for k in field)) for x in data)
    print(field, Counter(counts.values()))
PY
```

</details>
