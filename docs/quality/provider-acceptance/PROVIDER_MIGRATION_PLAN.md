# Provider 迁移计划与分阶段决策

## 当前决策（每项一个）

| 范围 | 唯一决策 | 当前理由 | 迁移触发条件 |
|---|---|---|---|
| Tushare Pro | **KEEP_SELF_IMPLEMENTATION** | 直接 HTTP Adapter 与 SDK 面向同一服务；现有实现便于控制分页、脱敏和失败策略。无 Token，无 live 数据比较依据。 | 用户提供 scoped Token，并批准对应 dataset/use；之后做离线 SDK/HTTP 对照和小样本授权测试。 |
| AKShare | **KEEP_BOTH** | 保留 AKShare-Sina 既有路径与直连 Sina 基准路径，明确同源、不得双计；两者当前职责/依赖边界不同。 | 未来新增 Tencent/Eastmoney 功能时另立明确 Provider/Upstream 标识，不将现有 wrapper 悄然改源。 |
| BaoStock | **KEEP_SELF_IMPLEMENTATION** | 自研生命周期适配器围绕 SDK 全局 socket 状态提供超时、隔离、注销和错误保留；真实登录只失败一次，不能据此换掉 SDK。 | 获得支持环境的公开网络诊断证据，或 SDK 新版本经 Mock/依赖审计确认修复。 |
| 新浪 | **KEEP_SELF_IMPLEMENTATION** | 直接轻量路径已观察成功；AKShare-Sina 为同一发布方包装，easyquotation 实时快照不等价于历史日线。 | 必须有契约/维护成本的明确收益并保留相同血缘、字段及失败语义。 |
| 东方财富 | **KEEP_SELF_IMPLEMENTATION** | 直接 Adapter 已对 503 失败关闭；efinance/AKShare 使用同类 `push2his` 上游，不构成修复。 | 仅在参数或字段规格证据证明当前实现错误时修改；不得以轮换身份或代理规避限制。 |
| 雪球 | **DEFER** | 无 Cookie、无 live 结果、授权与上游独立性未确认。 | 用户授权后提供受限凭据引用与可验证数据使用证据；不把凭据直接写进仓库。 |
| TDX 本地 `.day` research | **KEEP_SELF_IMPLEMENTATION** | 本地文件 parser 与联网 Provider 不同；目前真实文件布局/单位仍有未验证项。 | 另行确认官方/授权文件规格并设计独立迁移；不以新 TDX 网络协议库替换本地研究源。 |

没有候选库在当前证据下达到“值得直接迁移”的条件。上表的技术选择不改变 `verified`、`license_id`、`raw_retention_allowed`，也不启用正式采集。

## 迁移 PR 拆分建议

每项依赖前一阶段审核；下列为未来工作包，不在本轮执行。

| 阶段 | 交付 | 成本 | 风险与验收门槛 |
|---|---|---|---|
| 0. 研究与计划（已完成） | 本目录新增研究、对照、评分卡、架构和计划文档 | 低 | 文档结论按原始 evidence 标注；不等于接口验收 |
| 1. 契约与单位证据（本次已实现） | 区分 native unit evidence 与 canonical conversion evidence；Tushare 无换算证据时保留 native 值并 fail-closed；补齐离线测试与文档 | 中 | 离线契约测试通过；未改外部 API schema；没有 live 请求 |
| 2. 来源血缘与评分（待后续） | 为 upstream、provider、wrapper 分层；有效独立计数；完整性、异常率、新鲜度、稳定性各自报告 | 中 | AKShare-Sina/Sina 不双计；Eastmoney 各包装同组；无来源证据仍为 UNVERIFIED |
| 3. BaoStock 受控诊断 | 在普通受支持网络环境下最多一次登录及有界读取；离线 Mock 保持主路径 | 低至中 | 若遇登录拒绝/访问限制即停止；不得切代理、轮换身份或无限重试；失败准确归档 |
| 4. 独立 Tencent Connector 可行性 | 先定来源 ID、调用频率、参数映射、单位/复权规格与授权证据；再做无网 Mock，然后明确审批后的单标的低频样例 | 中 | 没有数据留存授权不保存原始响应；不能因不同 URL 自称独立，需有发布方 lineage 证据 |
| 5. Eastmoney 异常维护 | 只按当前公开端点规格做参数/结构 Mock 回归；如上游正常且允许再做单次诊断 | 低 | 不更换身份/IP/代理，不复用第三方默认多重重试；503 保持真实失败 |
| 6. credentialed Provider | Tushare/Xueqiu 仅在 token/cookie 以安全引用注入且用途授权通过后做小范围验证 | 中 | 凭据不进 Git/日志；不改授权字段；读/存/派生/展示用途分开确认 |
| 7. TDX 单独提案 | `.day` 解析或网络协议选择与六源 Provider 解耦 | 高 | 首先获得真实文件/协议规格和数据授权；不能依赖合成 fixture 证明真实兼容 |
| 8. CI/交付 | 每个小 PR 运行单元、契约、Market Regression 和安全检查；推送功能分支 | 低 | 必需 Actions 检查实际成功；不自动合并，等待用户验收 |

## 回滚与兼容性

- 新 Connector 以新的 Provider ID/adapter type 接入，不静默重定向现有 Provider 的 upstream。
- 统一数据模型保持兼容；新增血缘或质量证据字段需可选/版本化。未知单位、未知复权状态不能被强制转换成默认值。
- 关闭新 Provider 的访问配置即可回滚，不删除旧 Provider/历史 lineage 记录。
- 所有 live 请求均受 ProviderAccess/限速/权限门禁控制；失败诊断只保留脱敏状态元数据，不留未经许可的完整行情响应。

阶段 1 的离线契约修正已按当前研发指令实施；后续阶段仍待单独范围确认和相应授权。阶段 1 的测试结果及提交状态以本次交付记录为准。
