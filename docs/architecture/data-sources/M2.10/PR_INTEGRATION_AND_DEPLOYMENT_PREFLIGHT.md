# M2.10 集成与生产部署预检

关联 TASK-DATA-0023、0040、0082。核查范围为本次公开代码和合成数据，未访问真实行情。此记录不是正式 GitHub Review 或生产授权。

## 依赖与审批

| PR | Base | Head | 状态 / CI | 正式审批 |
|---|---|---|---|---|
| [#84](https://github.com/zwdjoin/quantstudio/pull/84) | main | 04056b19038ec0354b86d5c942023c03a3614eb2 | OPEN / [成功](https://github.com/zwdjoin/quantstudio/actions/runs/51876223448) | 无 |
| [#85](https://github.com/zwdjoin/quantstudio/pull/85) | feature/m210-trusted-time | c81dcad256c400543a904fef9e2f840b623eb163 | OPEN / [成功](https://github.com/zwdjoin/quantstudio/actions/runs/51878969343) | 无 |
| [#86](https://github.com/zwdjoin/quantstudio/pull/86) | feature/m210-trust-hardening | bc8a2897b44c10874db8a37569e3139b351fcd0d | OPEN / [成功](https://github.com/zwdjoin/quantstudio/actions/runs/51883636742) | 无 |

main 为 aad2dcd282499b1f8051af50a5fbbd6468022fb4。逐段祖先检查成功，ahead/behind 分别为 2/0、1/0、1/0。GitHub 均报告 MERGEABLE，正式 reviews 与 inline threads 均为空。差异按父分支检查，#84 包含时间验证和本地锚点及测试，#85 增加工具和信任材料固定及对应测试，#86 增加见证 IPC、历史材料存档及测试。子分支完整继承父提交。未修改 base，未合并。正式审批完成后依次处理 #84、#85、#86，每次核对新 head、CI、差异和审批，等待 main CI 后再检查下游 base 和新 CI。不得跳过父 PR。若 GitHub 自动调整 base，核对实际差异和祖先后再继续。

## Mac 预检

实际环境 macOS 26.6.2、arm64、APFS、普通账户 UID 501 / GID 20。运行 `python scripts/deployment/m210/preflight.py` 可复查。临时文件 ACL 写入、Unix socket 内核 peer UID、getpeereid、launchctl 和 OpenSSL ts 的 CRL 选项均可用。sudo -n 需要密码。未创建账户、安装服务、修改系统 ACL 或信任根。临时 ACL 探测不能证明跨 UID 权限。

## 目标权限矩阵

账户名由管理员审批后确定，不能复用业务登录账户。以下路径为逻辑目录，均未安装。

| 域 | 所有者 / 组 | 权限 | 允许 | 拒绝 |
|---|---|---|---|---|
| Data | qs-data / qs-data | Raw 0700 | 写 Raw | 写 Trust、Anchor、Key |
| Worker | qs-worker / qs-worker | 工作区 0700 | 受限任务接口 | 读 Key、写 Trust |
| Trust | qs-trust / qs-trust | 注册表 0700，文件 0600 | 签名验证、只读见证查询 | 写 Anchor |
| Anchor | qs-anchor / qs-anchor | 锚点和回执 0700、0600 | 专属服务 CAS | 业务直接写入 |
| Key | qs-key / qs-key | 私钥 0600，目录 0700 | 受控签名 | Worker 和业务读取 |
| Audit | qs-audit / qs-audit | 脱敏副本只读 | 读审计副本 | 写审计及注册表 |

IPC 目录由服务所有，专用组仅可遍历，Socket 0660。getpeereid 验证 UID，按 UID 限制读写。服务签名响应绑定 nonce 和身份，CAS 绑定已签名事件及完整注册表重放。客户端必须固定公钥、持久检查点并验证签名。请求本身使用内核 UID 认证，快照请求没有独立请求签名。nonce 在回执日志中唯一。当前 serve_once 串行处理、单连接 5 秒超时、消息 4096 字节上限；部署必须配置监听 backlog、私有目录及单实例。launchd 模板为占位配置，未安装或验证服务入口。跨 UID、Socket 权限和 ACL 必须实际测试后才能验收。

## 管理员审批清单

需批准账户、目录、ACL、密钥和服务配置。先审查现存账户、路径和组，禁止覆盖既有资源。下面命令是待审批模板，变量须由管理员核定。操作前备份配置并记录所有者、ACL、服务状态。不可直接执行占位文件。

| 操作 | 命令模板 | 影响 / 风险 / 回滚 |
|---|---|---|
| 建立独立账户 | `sudo sysadminctl -addUser "$SERVICE" -shell /usr/bin/false -password -` | 创建账户和可能的主目录。须交互处理凭据；批准后逐个核查。回滚先停服务，保留证据，账户删除另行审批。 |
| 建立私有目录 | `sudo install -d -m 0700 -o "$SERVICE" -g "$GROUP" "$NEW_DIR"` | 仅使用确认不存在的新目录。错误所有者会破坏隔离。回滚停止服务并保留目录供审查。 |
| ACL 检查 | `ls -lde "$NEW_DIR" "$IPC_DIR"` | 只读。ACL 变更需单独批准，备份原 ACL 后由管理员实施。 |
| 安装服务 | 审核并填充 scripts/deployment/m210 下 plist 模板后，由管理员安装至 /Library/LaunchDaemons | 需要独立审计的可执行入口、保护配置和密钥。当前入口尚未完成部署验收，禁止直接启动。 |
| 启停 / 回滚 | `sudo "$APPROVED_ROOT_BIN/service-control.sh" --approved start`，停止用 `stop`，回滚用 `rollback` | 仅对已批准并安装的固定服务执行 bootstrap/bootout。回滚停止服务，不删除数据。 |

权限验收使用 `sudo -u "$DATA_UID" "$APPROVED_PYTHON" -I "$APPROVED_ROOT_BIN/check_access.py" --uid "$DATA_ID" --path "$TRUST_DIR" --access write --expect deny`，对 Worker/Key、Data/Anchor、Audit/日志分别执行。脚本只检查有效身份和访问位，不读取密钥。另需实际连接 Socket 验证非授权 UID、伪造身份、旧 CAS、超限消息、超时及重启。当前未获管理员授权，均 BLOCKED。

## TSA 供应商准入

当前无已批准供应商。公开资料中 DigiCert 描述 RFC 3161 服务，但其公开示例包含 HTTP，不能直接视为符合本项目 HTTPS 和用途许可要求。参考 [供应商说明](https://knowledge.digicert.com/general-information/rfc3161-compliant-time-stamp-authority-server)及 [RFC 3161](https://www.rfc-editor.org/rfc/rfc3161)。未连接或采购。

生产须由用户确认供应商和费用、HTTPS 端点及证书、策略 OID、链与根、CRL/OCSP 和历史撤销来源、精度、SLA、留存与用途许可。记录政策版本和独立审核人。仅 SYNTHETIC_TEST 已验证；生产 TSA NOT TESTED。历史撤销及长期验证仍 BLOCKED。

## 外部故障域

现有服务为本机 IPC，同 UID 测试通过。生产需独立身份、独立存储和故障域，独立保护签名密钥与客户端检查点，并验证双库回滚、签名日志缺失、恢复和服务不可用。单机两个 SQLite 文件无法提供独立故障域。外部部署与灾难恢复未验收。恢复必须核对外部签名头，禁止自动降级。

## 生产准入矩阵

| 能力 | 状态 | 证据与方法 | 缺口 / 责任 |
|---|---|---|---|
| Trust Registry | PARTIAL | 合成签名、范围、撤销、完整链回放 | 运维独立域部署 |
| Trusted Time | PARTIAL | 合成 TSA、CRL、策略及篡改测试 | 安全负责人批准生产 TSA |
| OS 隔离 / Key | BLOCKED | 同 UID ACL、peer UID 探测 | 管理员配置账户和密钥后跨 UID 测试 |
| Anchor | PARTIAL | 本机签名 Socket、CAS、回滚及故障注入 | 独立故障域见证与恢复未验证 |
| TSA / 历史撤销 | BLOCKED | 生产未连接，历史材料仅归档 | 供应商许可、历史 CRL/OCSP 与长期验证 |
| Strict PIT | BLOCKED | strict_pit_allowed 恒 false | 需真实历史可用时间与修订证据 |
| Standard / TDX | BLOCKED | 门禁保持关闭 | 字段语义、授权和质量独立复评 |

恢复检查点为 #86 head bc8a2897b44c10874db8a37569e3139b351fcd0d。保留所有工作树，不重置历史。每次集成后重新核对 GitHub 状态与 CI。

安全边界：不得以 root 或服务身份执行业务可写工作树中的脚本。管理员须先审查并将脚本、解释器及依赖安装到 root 所有、不可由业务用户写入且无写 ACL 的路径，核验所有祖先目录。APPROVED_ROOT_BIN 与 APPROVED_PYTHON 必须为该受保护路径的绝对值。--approved 只是操作确认标记，不能代替人工授权。跨 UID 注册表读取需经过批准的只读权限或认证快照传输，当前私有目录默认拒绝其他 UID。
