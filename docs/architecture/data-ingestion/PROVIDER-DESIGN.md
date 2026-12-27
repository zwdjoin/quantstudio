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

## M2.4.2 持久化管理

`ProviderManagement` 复用现有适配器配置及授权，管理本地 CSV、SQLite、交易所计划转录和 TDX DAY。注册仅绑定服务启动时由操作员配置的来源，不能通过 HTTP 指定任意路径或授权。未配置的 ID 不可注册。当前远程描述符仅登记 HTTPS 元数据，未安装适配器时不可启用或发起请求。

管理元数据保存在独立 SQLite，默认使用现有 `provider-audit.sqlite`。新增配置版本及事件表，保留旧启停和访问事件表。更新使用期望版本进行并发检查。来源绑定变化后，已注册来源须显式提交新配置版本，旧绑定不可继续读取。写入拒绝非管理数据库。回退代码前备份管理库，旧版本可忽略新增表，保留审计记录。没有 Raw Schema 迁移。

本地路径通过既有 `--local-provider-config` 或 TDX 启动配置提供。修改来源路径需操作员修改受保护配置、重启并重新提交版本。远程端点由 `--local-provider-descriptors` 指定的私有 JSON 提供，格式为 `{"providers":[{"id":"vendor","endpoint":"https://example.org/api"}]}`。端点只作描述，不能包含用户信息、查询参数或片段。配置变更同样需要显式提交新配置版本。

`--provider-credential-dir` 指定操作员所有的私有目录，每个别名对应一个仅所有者可读写的普通文件。解析时重新读取以支持轮换，拒绝符号链接、硬链接和不安全权限。未指定目录时使用 `QUANTSTUDIO_CREDENTIAL_<alias>` 环境变量，变更服务环境后需重启。接口不返回凭据。当前无远程调用，凭据引用不会授予数据用途权限。

认证接口前缀为 `/api/v1/data-center/provider-management`。支持列表、详情、注册、配置更新、启停、能力、健康检查、配置版本及事件查询。注册请求为 `{"configuration":{"max_batch_size":10000,"update_policy":"manual","credential_ref":null}}`，配置更新另需 `expected_revision`。启停请求为 `{"enabled":false}`。健康检查仅验证授权和来源访问，完整性、字段语义与历史可用时间仍需独立验证。批量上限作用于分页适配器，TDX 文件接入不使用该参数。更新策略为配置声明，当前不自动创建调度任务。

独立 Data Operations 与 Web 需要共享启停状态时，使用同一私有路径配置服务的 `--provider-management-db` 和运营配置的 `provider_management_db`。未配置共享路径的独立运营进程继续使用原有授权机制。运营进程仍独立校验 TDX 来源授权。
