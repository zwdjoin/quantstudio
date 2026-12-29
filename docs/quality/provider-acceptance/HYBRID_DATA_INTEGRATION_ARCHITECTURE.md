# 混合数据集成架构建议

## 目标

让既有公开/SDK/本地 Provider 共同进入同一条可追溯读取链，但将 Provider 实现、上游数据源、访问权限、授权证据和数据质量分开。此图描述建议沿用的现有边界，不要求本轮改造生产代码。

```mermaid
flowchart LR
  A[Provider Registry] --> B[ProviderAccess]
  C[Provider Management / usage policy] --> B
  D[CredentialReferences] --> E[Adapter]
  B --> E
  E --> F[Native row + request evidence]
  F --> G[Contract mapper / unit evidence]
  G --> H[Unified daily-bar model]
  I[Provider ID] --> J[Lineage registry]
  K[Upstream ID] --> J
  J --> H
  H --> L[Quality checks]
  L --> M[Cross-source comparison]
  N[Retention / display / derive authorization] --> O[Use gate]
  M --> O
  O --> P[Approved consumer]
```

## 现有组件映射

| 架构责任 | QuantStudio 现有位置/机制 | 需要保持的性质 |
|---|---|---|
| Provider 注册与实例 | `ProviderRegistry`、配置解析 | Provider ID 代表实现/配置，不等同于上游独立性 |
| 使用边界 | `provider_access.ProviderAccess`、`UsagePolicy`、`provider_management` | 每次读取检查许可/启用状态/请求大小/分页/速率；拒绝时不执行 Adapter |
| 凭据引用 | `CredentialReferences` 与私有配置 loader | 配置只保留引用；Token/Cookie 不写入 Git、不进入日志 |
| Adapter | `tushare_daily.py`、`multi_source_providers.py`、BaoStock SDK wrapper | 仅负责有限取数与原生字段映射；保留真实 HTTP/SDK 错误，不隐式伪造值 |
| 数据契约和质量 | `provider_quality.py`、provider contract/normalizer | native unit 和 canonical unit 分离；未知时拒绝转换/比较；日期及复权匹配后才比较 |
| 来源血缘 | `ProviderContract.upstream_source`、independence status、lineage matrix | `provider_id`/wrapper 与 `upstream_id` 两个维度；同源包装只计一个上游组 |
| 本地研究数据 | `tdx_local_source.py`、TDX research bridge | 本地 `.day` 解析不自动变成远端行情授权或真实接口验证 |
| 保存、派生、展示 | usage evidence 与授权状态门禁 | read、retain、derive、display、cloud sync、AI processing 按用途分别授权；raw 禁止留存时不保存响应正文 |

## 统一日线对象的建议语义

每一条规范行情应能追溯以下概念；并非要求在本轮扩大 schema：

- `instrument_id`, `trade_date`, `open/high/low/close`（明确 CNY/股的适用证据）
- 原生成交量/成交额字段与原生单位；规范 `volume`（股）/`amount`（人民币元）只有 conversion evidence 有效时才填写
- `adjustment_type`（`UNADJUSTED` / `QFQ` / `HFQ` / `UNKNOWN`）；未知和不同口径一律不可互比
- `source_provider` 与 `upstream_source`；另有证据等级/审核来源确定独立性，不由返回数据自行声明
- 请求时间、状态/错误码、参数摘要（不含凭据）和响应摘要；在 raw retention 禁止时不得存储原始响应内容
- 缺失 amount 保持 null/UNAVAILABLE；不从其他字段推算。异常行保留诊断事件，不能静默丢弃

## 交叉验证规则

先选同证券、同交易日、相同复权口径的记录，再按证据充分的单位映射转成公共单位。任一比较字段的单位、币种或复权未确认，则该字段标成 `NOT_COMPARABLE` 并保留原因；不通过猜测转换。对同一 `upstream_source` 只能算一个来源组：例如 AKShare-Sina 与 Sina 直接接口不得双计；AKShare-Eastmoney/efinance-Eastmoney 与 Eastmoney 也不得双计。独立上游数只采信经审查标为 `VERIFIED_INDEPENDENT` 的 lineage。

差异报告分别列 close/open/high/low、volume、amount、日期覆盖和缺失率；此外分列新鲜度、错误率、分页/完整性与访问稳定性，不把六个包装器做多数票。当前真实样本只有既有 Sina/AKShare-Sina 短窗口结果；其余源没有实际交叉验证样本。

## 建议接入顺序

1. 在不改 raw/API schema 的前提下补足来源/单位证据矩阵和契约测试。
2. 对自研 Adapter 共享请求日志元数据与限速/错误类型；不要让候选库的默认 retry、代理池或 TLS 放宽覆盖管理层政策。
3. 新上游先用纯离线 Fake transport 验证字段、授权拒绝、异常结构与 lineage；真实请求必须独立批准且有界。
4. 只把已核验授权、单位和复权的记录送入比较器；未知信息显式降级，不做静默填充。

权限配置是硬门槛。架构、公共 HTTP 可访问性、软件许可证和历史一次成功均不能替代正式使用授权。
