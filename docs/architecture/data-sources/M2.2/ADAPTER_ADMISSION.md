# 首个 Adapter 准入评审：沪深 A 股日线

## 决策

**当前状态：`NOT_ADMITTED`。**

没有候选来源同时满足本地读取、持久保存、内部标准化/派生、界面展示与备份的授权。`Tushare` 的已核协议仅支持普通个人非商业查看，不能自动扩展到本地数据中心长期保存和派生；SZSI 授权目录不是 QuantStudio 获得的授权；TDX 本地文件路径没有充分许可或真实字段单位/可用时间证据。其他候选来源条款、字段范围或稳定 API 仍待确认。

本结论只针对生产 A-share 日线 Adapter。它不阻止继续完善纯合成映射和证据工具，也不代表某个来源永远不可用。

## Gate 清单

| Gate | 完成条件 | 当前状态 |
|---|---|---|
| 数据源身份与产品 | 正式供应商/产品、数据集、接口/文件版本固定 | 部分门户/接口存在，未选择产品；未完成 |
| 授权用途 | 明确 read、retain local、normalize/derive、display、backup；期限、用户/账户、市场/数据集范围可核验 | 未完成；当前无满足范围的授权 |
| Instrument 映射 | 市场+资产+来源代码+有效期到 M2 stable ID，无歧义处理代码变化/退市 | 未针对某个真实 Provider 数据集证明 |
| 交易日历 | SSE/XSHE/BSE 产品所需逐日历史和特殊日历有版本/来源/生效区间 | PENDING |
| 日线字段语义 | OHLC、pre_close、vol、amount、adj、turnover 等逐字段、来源限定 | Tushare 有部分 provider-specific 定义；其余 PENDING |
| 单位/精度/Tick | source raw unit、currency、scale、precision/tick、适用区间、转换规则证据 | 未完整核实；禁止猜测 |
| Raw 与标准分离 | 原始记录不可变、opaque locator、raw schema 与转换规则版本完整 | M2 provenance 有模型契约；TDX 合成映射有测试；特定 Adapter 尚未实现 |
| Revision/冲突 | 同一 source 历史修订 append-only；不同来源并存且可裁决 | M2 有模型基础；provider-specific revision 证据未核实 |
| PIT | 逐记录 available_at/PIT 选择可信；unknown fail closed | 未完成 |
| 质量 | OHLC、日历、单位、缺失、重复、修订和冲突均有合成/来源测试 | 一般模型已有合成测试；来源端到端待做 |
| Synthetic E2E | 固定 fixture 走 provider contract→mapping→quality→Center query/version | ProviderRegistry 与 M1 TDX synthetic tests 已有；M2.2 field/admission contract 新增测试；生产路径不做 |
| 本地真实接受计划 | 真实测试只在用户指定且授权的本地数据根目录运行 | `docs/LOCAL_DAY_WORKBENCH.md` 有本地操作计划；本轮未执行真实数据验收 |

## 准入规则

`pfrt.datasets.admission` 从 JSON 能力矩阵读取 Gate、字段和授权声明，并按 Evidence Registry schema v2 中的结构化 `applicability` 逐项核验证据。每个可用证据声明必须匹配 Provider、Dataset、Field（或明确为 Provider/Dataset 级）、Capability、Gate、Usage、最低证据级别和生效日期范围。Evidence ID 存在本身不代表它支持该声明；证据过期、等级不足、范围不匹配或引用缺失都 fail closed。

授权策略明确采用**Provider 上限、Dataset 显式授予**：Provider `allowed_usage.values` 是最大权限集合；每个 Dataset 的 `source_authorization.allowed_uses` 必须显式给出，且是 Provider 集合的子集。不从 Provider 向 Dataset 隐式继承许可。两层任一缺失、无效或不能覆盖 Dataset `required_uses` 时，该 Dataset 不准入，publishable/strict PIT 列表为空。数组必须是已知用途枚举的字符串数组；字典、null、重复值和未知用途均拒绝。

`synthetic_e2e` 的 `INTERNAL_TESTED` 状态还必须带具名测试记录、测试版本、`PASS` 结果和 Provider/Dataset/Capability/Gate/Field 范围，并由相同范围的内部证据记录支持。仅改状态字符串不能声明测试通过。

`evaluate_matrix()` 与 `evaluate_dataset()` 共用同一验证和准入计算路径。无效输入时 CLI 输出固定 `ADMISSION_VALIDATION_FAILED` 并返回非零，不回显输入路径或运行环境路径。规则为：

- `ADMITTED`: 所有 required gates 都有范围正确的官方/provider evidence，并且 required fields 的语义、单位、精度和 PIT 都通过；来源授权覆盖 matrix 的 required uses。
- `CONDITIONALLY_ADMITTED`: 来源/授权/Instrument/raw provenance 四项已通过，但只有部分 field 的语义、单位和精度有证据。输出只列明可标准化字段；strict PIT 字段还要求全局和字段级可用时间证据。
- `NOT_ADMITTED`: 核心门禁缺失、用途未获授权，或没有字段可安全标准化。UNKNOWN/PENDING fields 不得出现在 publishable/strict PIT lists。

工具只检查版本化元数据与范围声明，不认证合同或提供法律意见。有人为录入一个 `VERIFIED_*` 状态必须指向 registry evidence ID 且证据声明范围匹配；通过工具不等于真实 Adapter 已验收。

## Current machine result

使用 `docs/architecture/data-sources/M2.2/provider-capability-matrix.json` 运行后，所有候选均为 `NOT_ADMITTED`。这是预期的 fail-closed 结果。没有生产 Adapter 实现，也没有真实数据云端或本地验收。

## 用户后续决策

若要选择或购买数据源，须先确定可接受成本和许可范围（私人本地研究、保留期、派生/调整、备份、界面展示、同步/再分发），并由供应商书面/账户级条款确认。之后才可在本地凭证库接入、按明确授权运行真实数据验收；这些操作不在本批授权范围内。
