# PFRT M0.2 第二轮技术评审导出索引

这是既有证据的脱敏导出包，不是新技术报告或新增测试。导出UTC时间：20261127T123322Z；项目目录名pfrt_v0.20，需求V0.10基线，验证阶段M0.2-A/B及M0.2-C补测；应用历史版本0.0.0～0.0.3。Git分支`poc/m0.2-round2`，HEAD `307364751153bad1f20114d53a3f41207483295e`。包含未提交的实际工作区源码和计时证据；不能将HEAD当作全部导出文件版本。详见GIT_STATUS、UNCOMMITTED_TRACKED.diff和双hash清单。

## 环境与阅读顺序
实际目标机：Apple M5/10核/16GB统一内存，macOS26.6.2 arm64，CLT；Python3.9.6、Node26.4.0、Git2.50.1，后续项目级Rust/Cargo1.100.0及Tauri CLI2.12.6。具体事实与安装前后差异以ENVIRONMENT_REPORT_ROUND2及ENVIRONMENT/DEPENDENCY证据为准。本次仅导出，没有重测硬件或重新执行性能测试。
1. 先读本索引、audit/POC_STATUS_REVIEW.csv及REPRODUCTION.md。
2. 阅读project/M02C_REPORT.md、M02C_CAUSE_ANALYSIS.md和QUALITY_GATE_M02C.md；再读POC_ROUND2_REPORT、ARCHITECTURE_REVIEW_ROUND2及第一轮报告。旧报告可能描述当时缺口；不能当作后续补测的当前状态。
3. 查看两级results目录中的完整JSON、日志与失败尝试，按追踪CSV关联REQ/TASK/TC/AC。project/根目录及poc/的第一轮证据仅作历史上下文；不是第二轮跨平台执行证明。

## 完成与未完成
工程治理/依赖锁、目标Mac原生Tauri REST/WS、认证拒绝、原生重连、WebKit资源归属、提交故障矩阵、百万/千万、并行采集/研究、多版本/备份恢复、配置式安装升级和30分钟后台实测均有局部通过证据。
完整跨平台及M0.2-C门禁仍BLOCKED（历史退出2）；没有重新判定为全通过。Windows/Linux本轮未执行；POC-02没有合法凭证/明确授权；1亿行、72小时、真实机器睡眠/断电未执行；未完成不可信代码OS隔离、全量公式/回测引擎/图表产品验证。正式Developer ID签名/公证由用户决定跳过，历史Gatekeeper拒绝保留。
前台补测：MANUAL_FOREGROUND旧记录验证手动激活和同客户端后台重启恢复，未计点击起点；TIMED_FOREGROUND_20261127T120621Z因300秒未点击BLOCKED；TIMED_FOREGROUND_20261127T121755Z为按钮点击到新WS消息52ms，20.156秒前台观察通过，focus_recovery=NOT_OBSERVED。该次启动active=true只证明一次观测，不清除此前自动激活阻塞，也不证明focus到恢复15秒指标。上述新计时证据晚于总报告，未改写总报告/验收状态。
历史早停0/128.9/609.7/1450/39.7/1285.3秒尝试全部保留；30分钟仅最后一次1800.566秒独立运行，不拼接。手动关窗曾由用户确认，不作为崩溃事实。旧签名/备份夹具/认证竞态失败保留，即使后续修复通过。

## POC-01～09统计口径
完整状态、证据及边界逐项见audit/POC_STATUS_REVIEW.csv；这是导出时评审归类，不是原始验收状态更新。按“本轮实际范围”九项互斥统计：PASS=0、PARTIAL_PASS=5（03/06/07/08/09）、FAIL=0、BLOCKED=2（01全平台/02授权）、NOT_RUN=2（04/05）。FAIL=0仅限这九项汇总分类，不代表没有失败用例；完整历史失败见results与EVIDENCE_STATUS_INDEX。
POC-04/05第二轮NOT_RUN，累计仅第一轮局部证据PARTIAL_PASS；POC-06本轮PIT局部测试不能代表回测引擎。原始JSON status字段另逐条列于EVIDENCE_STATUS_INDEX和COUNTS，重复门禁/重跑/嵌套字段不去重，不能作为独立测试通过率。

## 报告缺失及真实名称
要求的报告中缺失：ADR_PROPOSALS_ROUND2.md, REQUIREMENT_AUDIT_DELTA.md。
ADR_PROPOSALS.md确实存在，按其真实名称保留，不冒充ADR_PROPOSALS_ROUND2.md；REQUIREMENT_AUDIT_DELTA.md未生成，保留既有审计和追踪覆盖层供核对。其他必需报告及BENCHMARK_ROUND2.json、TRACEABILITY_OVERLAY_ROUND2.csv均包含；M02C增量报告/指标/权限/追踪文件也包含。未创建虚假替代报告。pyproject.toml若原项目没有则不补造，Python实际清单/锁位于round2/requirements-*.lock及poc/requirements.txt。

## 文件映射、排除及脱敏
project/保持原相对目录。FILE_MANIFEST.csv映射每个源文件及原始/导出字节数、SHA256与变换；完全重复日志只留一份完整副本，所有原路径均映射至其canonical副本；原始.gz关键日志解压扫描后重新gzip，无删截关键内容。audit/EXCLUSIONS.csv记录目录级和文件级排除，EXCLUDED_DATA_INVENTORY逐文件记录数据hash/大小/现存记录数/模式。未修改或删除源项目任何文件。
排除环境、node_modules、Rust target、dist/build、.git、缓存、安装app/DMG、全部合成数据/数据库/压力副本、运行凭证及临时锁。必要runtime JSON工作进度和窗口生命周期JSONL作为证据保留。安装包hash及检查结果在原始JSON保留，但二进制不包含。依赖锁与所有原型源代码、capabilities/生成权限模式、图标和构建脚本保留。
仅导出副本替换本机项目绝对路径为<PROJECT_ROOT>、用户目录为<USER_HOME>、系统临时路径为<SYSTEM_TMP_PATH>，凭证值/API Token/头部与邮件地址按规则移除；原路径映射使用项目相对路径。audit/REDACTIONS.csv逐文件记录规则和次数，不保存敏感原文。部分硬编码路径因此需要在独立复现副本中调整。自动规则不能证明任意个人信息均不存在；仅纳入项目需求/合成验证资料，未读取个人目录或真实金融数据。扫描范围及复核结果见audit/EXPORT_SECURITY_CHECK.json。

## Git与复现限制
GIT_HISTORY.txt包含实际全部本地提交号/日期/主题/文件变更摘要，无Git对象或作者邮件；不提交本次导出。工作区未提交的计时代码和证据已纳入，不隐藏差异。旧版本完整Git树不在包内；重现历史安装升级需要原始对应提交/媒体，不可能仅靠当前源码无损复现全部旧版本。安装和性能脚本的真实入口见REPRODUCTION.md；本次未运行这些命令，未生成新测试结果。原始数据已清理的哈希/随机seed不补造。

## 完整性
SQLite排除清单的记录数来自只读immutable主文件元数据（忽略WAL），不冒充历史完整提交视图；Parquet记录数来自文件元数据。
SHA256SUMS.txt覆盖包内除它本身以外的所有文件；FILE_MANIFEST.csv涵盖项目源映射与生成的导出审计材料，不对自身或SHA文件递归计算。执行`python3 VERIFY_EXPORT.py`核对；外层导出验收JSON记录zip testzip、真实解压及再次hash核对。本包不上传外部网站，不冻结架构、不开始业务开发。
