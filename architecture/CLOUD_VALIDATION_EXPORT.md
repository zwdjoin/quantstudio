# QuantStudio Cloud Validation Export：分级验证数据包规范

状态：设计基线，待代码实现与测试验收  
关联：Issue #32；总入口 Issue #15  
目标：让 Cloud Codex 使用可复现的合成数据包验证 QuantStudio，而不访问本地真实金融数据库。

## 1. 已确认的数据边界

用户选择方案 C：分级验证、逐步扩大数据规模；真实通达信数据许可仅允许使用合成数据和结构信息。

允许云端内容：
- SQLite schema、DDL、索引/约束定义（不含真实数据库行）。
- Parquet/Arrow schema、字段字典、API/Provider/Worker/发布契约。
- 完全由固定 seed 生成的合成证券、日线、质量异常和冲突样本。
- 合成质量报告、SQL、预期结果、性能指标和验证报告。

禁止云端内容：
- 真实通达信行情记录、真实 .day 文件。
- 真实 SQLite/Parquet 数据库副本、备份和真实数据派生样本。
- 真实账户/持仓、Provider Token、密码、密钥。
- 本机绝对路径、用户名、个人目录结构等隐私信息。

合成数据不得从真实数据库抽样、变形、扰动或以真实数据为模板。默认不自动上传、不自动同步、不生成公网 URL。ChatGPT 项目文件空间不是数据库服务器；ChatGPT 文件可见与 Cloud Codex 实际可读必须分别实测，不得假设自动共享。云端验证器只读输入包，不得回写本地正式库。本地正式数据库仍是唯一权威数据源。

## 2. 分级路线

### Level 0：结构与契约包（首批）
包含 schema、数据字典、迁移定义、Provider/DataBatch/ExecutionContext/发布契约、合成 fixture 生成器、固定 seed、SQL 和预期结果、manifest、文件哈希及分类报告。

验收：干净云端工作区仅凭 Level 0 包即可重建测试 schema、生成合成 fixture、运行契约 smoke tests；不需要真实数据或本机路径。

### Level 1：小型合成代表样本（首批）
合成覆盖沪/深/北交所代码形态、上市/退市状态、正常/异常 OHLC、缺失/重复、跨源冲突、修订、单位未知和 PIT 可用时间未知。所有标的、代码、名称、价格、数量和时间均为合成构造。

验收：查询和质量报告与预期结果一致；所有样本显式标记 synthetic；单位未知及 PIT 未知记录保持隔离，不进入严格 PIT。

### Level 2：中型合成规模
固定 seed 生成 10 万、100 万、500 万行（根据 CI 资源调整时记录原因）。验证导入、查询、质量、幂等、版本一致性和恢复。

### Level 3：大规模合成性能集
稳定后扩展到 1500 万行或更大。记录生成/导入/查询耗时、峰值 RSS、磁盘占用、压缩比、运行环境及限制。结果只代表该合成数据和环境。

本次授权不包含真实行情上传级别。真实数据继续仅在授权的本地 Mac 环境验收。

## 3. 数据包布局

```text
quantstudio-cloud-validation/
  manifest.json
  schema/
    sqlite-schema.sql
    datasets.schema.json
    data-dictionary.json
    provider-contracts.json
  fixtures/
    instruments.synthetic.parquet
    daily_bars.synthetic.parquet
    quality_cases.synthetic.parquet
  reports/
    synthetic-quality-report.json
    license-classification.json
  queries/
    smoke.sql
    version-consistency.sql
    pit-guard.sql
  expected/
    smoke-results.json
    quality-summary.json
  README.md
```

文件可按体积分片；每个文件必须登记在 manifest 中。

## 4. Manifest 最小字段

- format_version、package_id、created_at（UTC）。
- source_commit、schema_version、dataset_profile（level/数据集/规模）。
- classification（仅 synthetic/schema-only）。
- license_policy（允许用途、禁止类别、策略版本）。
- generator（生成器版本、seed、参数摘要）。
- files（相对路径、字节数、SHA-256、媒体类型、适用时行数）。
- validation（校验名称、版本和结果）。
- limitations（不能代表真实数据的限制）。

manifest、日志和报告不得包含本机绝对路径、用户名、密钥、真实标的标识或真实数据统计指纹。

## 5. 确定性导出器与安全检查

采用显式 allowlist，禁止从数据根目录递归打包；默认拒绝未知文件和未知分类。

流程：
1. 选择代码提交、schema 版本和合成 profile。
2. 在隔离临时目录生成数据；不读取真实数据库行。
3. 校验文件分类和来源血缘。
4. 扫描凭据、本机路径、真实数据标识及不允许的文件类型。
5. 校验 schema、行数、主键、约束和质量预期。
6. 计算 SHA-256 并生成 manifest。
7. 重新读取并复核所有文件哈希。
8. 输出本地审阅报告；通过后由用户自行选择上传到获准位置。

不自动上传、不自动同步、不建立公网入口。

## 6. 云端只读验证器

只接收 manifest 列出的文件，执行：
- manifest schema、路径规范化及路径逃逸检查。
- 文件大小、SHA-256、行数和 Schema 校验。
- 导入/查询 smoke tests。
- 质量规则与 expected results 比对。
- 版本/分区引用一致性。
- PIT guard（未知可用时间不得进入严格 PIT）。
- 幂等重跑、重复发布检查。
- 对应 Level 的规模测试和资源指标采集。

输出 JSON 报告：package_id、source_commit、validator_version、开始/结束时间、checks、metrics、failures、limitations。输入包只读；临时库和报告写入隔离工作目录。

## 7. ChatGPT 文件空间与 Cloud Codex 的边界验证

分别验证：
1. ChatGPT 项目文件空间是否成功保存文件。
2. Cloud Codex 当前任务是否实际可以读取文件。
3. 文件类型、单文件大小、总量和解析能力是否满足当前产品限制。

上传成功不代表 Codex 可见；项目文件可见不代表能作为数据库挂载。若 Parquet 无法读取，则使用明确的合成 CSV/JSONL/SQL 交换文件或在云端从合成生成器重建，不改变正式数据库格式。

本阶段不建设 ChatGPT 实时数据库同步。

## 8. 验收标准

- [ ] Level 0/1 可从干净工作区确定性生成。
- [ ] manifest 完整登记文件，哈希复核通过。
- [ ] allowlist 生效，未知文件默认拒绝。
- [ ] 凭据、本机路径、真实数据标识扫描通过。
- [ ] 合成数据覆盖正常、异常、冲突、修订、单位未知和 PIT 未知场景。
- [ ] 云端验证器能运行 Level 0/1 并生成可追溯报告。
- [ ] ChatGPT 文件保存与 Cloud Codex 实际读取分别有证据；不可用时记录限制。
- [ ] Level 2/3 逐级执行并记录环境、资源和局限。
- [ ] 输入包只读，重复验证结果可比较。
- [ ] 真实通达信行情、真实数据库、备份和凭据未进入云端或 GitHub。

## 9. 当前实施批次与非目标

当前先做 Level 0 + Level 1：复用仓库现有 schema、合成 fixtures、导入/发布测试，开发确定性合成包生成器、manifest 校验器和云端 smoke validator；单独实测文件空间与 Codex 可读性。首批通过后再做 Level 2。

非目标：上传真实数据；建设云端正式金融数据库；让 LLM 管理或写入数据库；改变真实数据单位、质量或 PIT 状态；把合成通过宣称为真实验收；新增付费云服务或公网入口。
