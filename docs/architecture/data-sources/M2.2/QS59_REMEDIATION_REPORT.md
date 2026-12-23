# PR #59 审查问题修复记录

## 范围与基线

- PR：#59，分支 `feature/18-m2.2-provider-evidence`
- 修复前基线：`a9ac11668b2842ad4b853fb03f877d308d40b162`
- 本记录针对 Provider Admission 证据适用范围、授权验证、统一准入和合成 E2E 证据。
- 未访问真实行情、数据库或本地金融数据目录。
- 未修改 Center v2、Store v1、标准金融模型或 TDX Adapter 的 `NOT_ADMITTED` 状态。

## 问题及修复

| 问题 | 修复 |
| --- | --- |
| QS59-01 / P1 Evidence Scope | Evidence Registry schema v2 为每条证据声明 Provider、Dataset、Field、Capability、Gate、Usage、最低证据等级及有效区间；匹配时逐项验证。仅证据 ID 存在不再足以支持声明。 |
| QS59-02 / P1 Unified Admission | `evaluate_matrix()` 与 `evaluate_dataset()` 调用相同的 dataset evaluator。核心准入或授权证据失效时返回 `NOT_ADMITTED` 且两个可发布字段集合均为空；PIT 证据失效时不返回严格 PIT 字段。 |
| QS59-03 / P1 Authorization Validation | `allowed_uses` 和 provider usage 值必须是已知用途枚举组成的字符串数组。Provider 授权是上限，Dataset 必须显式授权；Dataset 不继承缺失权限，超出 Provider 权限或缺少必需用途时 fail closed。 |
| QS59-04 / P2 Stable Error Handling | CLI 校验失败时输出固定 `ADMISSION_VALIDATION_FAILED`，以状态码 2 退出，不将异常或本机路径写入用户可见错误。 |
| QS59-05 / P2 Synthetic E2E Evidence | `INTERNAL_TESTED` Gate 要求测试记录、测试版本、PASS 结果以及 Provider/Dataset/Capability/Gate/Field 范围；只有状态字符串不再构成 E2E 证据。 |

## 反向测试

`backend/tests/center/test_admission.py` 当前包含 26 项测试，较原基线净增 16 项；新增和改写覆盖帮助门户证据误用、跨 Provider、证据等级、核心 Gate 缺证、PIT 过期、授权字段类型与未知值、授权冲突、E2E 元数据缺失或范围不全、两个评估入口一致性、失败时不得发布及 CLI 脱敏等情况。测试不使用真实数据。

## 已执行验证

| 验证 | 实际结果 |
| --- | --- |
| Admission 专项（Python 3.11） | 26 passed |
| Center 回归（Python 3.11） | 120 passed |
| 金融回归（Python 3.11） | 143 passed |
| Level 2 回归 | 12 passed |
| Level 2B 回归 | 31 passed |
| `git diff --check` | 通过 |
| GitHub PR CI | PASS；Run [51351092994](https://github.com/zwdjoin/quantstudio/actions/runs/51351092994)，head 为 `7416437c2da7ea9d6045523a99fbfb59d023c4b0` |
| MAEF 独立 Reviewer A（Evidence Scope） | PASS；独立 worktree，只读审查 `7416437c` |
| MAEF 独立 Reviewer B（Admission / Authorization / PIT） | PASS；独立 worktree，Admission 26/26，审查 `7416437c` |
| MAEF 独立 Reviewer C（CLI / E2E / Compatibility） | PASS；独立 worktree，Admission 26/26，审查 `7416437c` |

Python 3.9 环境另有既存任务队列测试错误：该环境的 `datetime.fromisoformat()` 不接受现有带 `Z` 的时间值。相同 Center 与金融回归在 Python 3.11 均通过；本次未改动任务队列，也未将 3.9 结果记为通过。

## 兼容性与剩余限制

- TDX 仍为 `NOT_ADMITTED`；未知单位、精度和 PIT 状态未升级。
- 真实供应商授权没有被推断或新增。
- 三位 Reviewer 均未发现阻断或高严重度问题。非阻断备注：Synthetic E2E 元数据包含测试节点、版本、结果和范围，但未绑定不可变 CI artifact digest；当前满足本任务列出的字段要求，后续可补充更强的运行产物血缘。
- 完整外部审查报告 QS59-01 至 QS59-05 未在本地仓库或 PR 评论中找到；本修复依照任务中提供的逐项复现要求实施。若审查报告另含未提供的复现条件，需要再核对。
- 本报告记录的 CI 与 MAEF 复审对应上述精确 head SHA；正式 GitHub Review 仍由仓库审查者决定。
