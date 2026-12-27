# Provider 设计

## 已有契约

`registry.ProviderRegistry` 登记 source、dataset/frequency、purpose、可选 credential_ref 及 Authorization。注册表分离合成和真实授权。`DataRequest` 包含日期、证券、频率、批大小和游标，`DataBatch` 携带来源、许可、获取时间和下一页游标。访问层限制分页、取消及重试，并在读取时检查授权。

当前配置加载器支持 CSV、SQLite 和交易所年度计划转录。前两者提供源指纹和完整性检查，可接入 Raw；年度计划仅供只读预览，无法证明实际开市或满足 Raw 完整性契约。TDX DAY 由独立本地扫描与 DayStore 处理。支持多个本地来源的机制已经存在，远程 API 适配、通用远程凭据解析和全局限流尚未验证。

## 设计目标

| 概念 | 归属 |
| --- | --- |
| Provider Registry | 注册适配器及能力，不获取数据 |
| Provider Adapter | 文件扫描或远程分页，保持各自获取机制 |
| Provider Configuration | 来源标识、数据集、更新频率、覆盖范围、授权及凭据引用 |
| Credential Reference | 仅存别名，未来由本地受控解析器取得密钥；当前注册只检查别名格式 |
| Provider Capability | 声明字段、时间语义、频率、可续读性、修订和完整性能力 |
| Health Check | 区分配置可用、源可读、授权有效与数据完整；探测不能授予权限 |

新远程适配器需独立验证认证、超时、限流、重试、分页稳定性、版本和用途许可。凭据不得出现在普通配置、日志、任务载荷或响应中。未配置安全解析器时禁止启用需密钥的来源。适配器没有完整性及源指纹契约时只允许受控预览。

详见[现有适配器](../data-providers/PROVIDER_ADAPTERS.md)和[来源评估](../data-providers/PROVIDER_EVALUATION.md)。

## 只读诊断增量

现有 Provider 检查接口返回分项能力、读取和留存权限、指纹与完整性接口支持情况。`raw_ingest_ready` 仅表示可尝试接入，实际写入前仍核对授权、指纹、完整性及版本。源可访问不证明数据完整、字段语义或历史时间。禁用和未授权来源不执行探测。诊断不返回路径、凭据或行情。
