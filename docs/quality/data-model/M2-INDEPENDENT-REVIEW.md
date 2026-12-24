# M2 金融数据标准模型独立评审记录

- 审查对象：`zwdjoin/quantstudio` M2 模型契约 PR #57。
- 精确 head：`2102f3097e673f1d367d80a5ac7c5d8003fb8743`。
- 基线：`c5fccb3f1b7fa96709dd1ecd413c0ff453fc7d0b`（PR #56 merge）。
- 评审方式：MAEF 子 Agent 在独立 Git worktree 中只读复核；Agent 未修改实现。
- M2 模型测试：`PYTHONPATH=backend/src python -m unittest backend.tests.center.test_standard_model -v`，27/27 passed。

## 独立评审结论

| Reviewer | 独立 worktree | 范围 | 结论 |
|---|---|---|---|
| `m2_instrument_review` | `/workspace/qs-m2-review-instrument` | Instrument identity/aliases/name history/lifecycle/calendar | 无阻断项；历史名称有效期与区间重叠检查已补齐；DELISTED 需要 delisting date。 |
| `m2_pit_review` | `/workspace/qs-m2-review-pit` | PIT/revisions/actions/conflict/provenance/safety | 无阻断项；同业务键跨来源保持独立；unknown available_at/单位 fail closed；raw locator 只接受 `raw://batch/<opaque-id>` 且 repr 隐去。 |
| `m2_storage_review` | `/workspace/qs-m2-review-storage` | Schema fingerprint/compatibility/immutability/Center compatibility | 无阻断项；非有限 JSON、版本降级和不合法字段定义拒绝；未改 Center v2/Store v1 存储。 |

## 审查中发现并修复

首轮检查发现并在 PR head 前修复：

- PIT selector 曾能返回单位 UNKNOWN 的记录；现在对可见 UNKNOWN 单位 fail closed。
- revision 顺序曾只在 as-of 子集中校验；现在先校验给定全历史中每个来源的序号/available_at 严格递增。
- raw locator 曾接受路径样式/查询参数；现在仅允许 `raw://batch/<opaque-id>`，并从 repr 隐去。
- observation payload 曾浅层冻结；现在仅接受 JSON-compatible finite payload，递归冻结，并拒绝常见凭据字段及本机路径形状。
- corporate action 曾允许缺失其关键比例/现金值或不一致字段；现在验证基础类型/必需字段/币种形式，并支持 record/ex/pay dates。
- Schema fingerprint/compatibility 补充 NaN 拒绝、版本降级拒绝和字段定义校验。
- Instrument 历史名称有效期查询及重复区间检查已加入；退市状态缺少日期时拒绝。

## 非阻断边界与后续门槛

- Center schema v2 / Store v1 未迁移，当前成果是独立标准模型契约，不是 Center 生产集成。
- 市场时段 DST fold/跨午夜规则、ACTIVE 与已过退市日的快照一致性、各市场公司行动日期顺序、完整财报 restatement/revised_at、全球市场/货币代码目录、单位精度目录、复权数学和来源优先级仍需可靠证据/领域评审。
- 三位 Reviewer 均说明本次结论不代表真实金融数据验收，不单独授权 Adapter 生产开发。
- GitHub PR CI 是单独门禁；截至本记录撰写时仍需确认 PR #57 的全量 required checks。
