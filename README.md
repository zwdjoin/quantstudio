# QuantStudio

个人专业金融研究终端（Personal Quantitative & Financial Research Studio）。

QuantStudio 面向专业个人投资者、量化软件开发者和策略研究者，定位为长期演进的一体化多资产金融分析与研究工作台。项目以个人自用、国内市场优先、本地数据与计算优先为起点，逐步扩展全球市场、量化研究、组合风险、个人知识库、AI辅助研究及经授权的交易连接。

> **当前仓库基线说明**
>
> `main` 已整合研究工作台、项目基线、技术验证归档、工程快照、UI归档及正式架构候选。现有代码和验证成果属于阶段性研发资产，不代表完整产品已交付或通过正式生产验收。历史验证结果仅对其对应版本和测试范围有效。

## 项目入口

| 主题 | 文档 |
|---|---|
| 产品愿景与项目状态 | [docs/PROJECT_STATUS.md](docs/PROJECT_STATUS.md) |
| 需求、任务、测试追踪 | [docs/REQUIREMENTS_AND_TRACEABILITY.md](docs/REQUIREMENTS_AND_TRACEABILITY.md) |
| 现有资料清单及使用说明 | [docs/REPOSITORY_INVENTORY.md](docs/REPOSITORY_INVENTORY.md) |
| 开发协作与提交规范 | [docs/DEVELOPMENT_GOVERNANCE.md](docs/DEVELOPMENT_GOVERNANCE.md) |
| 需求基线候选 | [PRD.md](PRD.md) |
| 需求覆盖审计 | [COVERAGE_AUDIT.md](COVERAGE_AUDIT.md) |
| MVP建议范围 | [MVP_SCOPE.md](MVP_SCOPE.md) |
| 总体架构评审稿 | [SYSTEM_ARCHITECTURE.md](SYSTEM_ARCHITECTURE.md) |
| 开放问题 | [OPEN_QUESTIONS.md](OPEN_QUESTIONS.md) |
| 实施路线建议 | [ROADMAP.md](ROADMAP.md) |
| AI/Codex协作规则 | [AGENTS.md](AGENTS.md) |

## 研发成果统一入口（2026-12-19）

| 成果 | 入口 |
|---|---|
| 正式架构 V1.0（待独立评审） | [architecture/README.md](architecture/README.md) |
| 历史技术验证 | [validation/README_ARCHIVE.md](validation/README_ARCHIVE.md) |
| 归档盘点 | [docs/archive-inventory/INVENTORY_REPORT.md](docs/archive-inventory/INVENTORY_REPORT.md) |
| M1 工程快照索引 | [development_snapshots/ARCHIVE_INDEX.json](development_snapshots/ARCHIVE_INDEX.json) |
| UI历史源码与截图 | [prototypes/ui/README_ARCHIVE.md](prototypes/ui/README_ARCHIVE.md) |
| M1.2 收尾报告 | [报告](development_snapshots/local-m1/pfrt_v0.30/b08be4babeb8/M12_CLOSEOUT_REPORT.md) |

最新已归档正式工程阶段为 M1.2 收尾：历史结论为整体部分通过；原生人工验收未执行，独立终端验收及真实数据授权阻塞，完整历史门禁仍未通过。`recovery/m12/` 保留恢复快照与既有证据；`integration/mvp-research-baseline` 是独立根目录运行候选，已将 M1.2 schema v2 Web、FastAPI/Center、契约、合成样本和必要回归脚本迁入 `apps/`、`backend/`、`packages/`、`fixtures/`。该集成分支不改变历史验收状态，也不代表产品发布。

## 已有工程资产

仓库保留了需求与追踪CSV、架构与安全评审、技术验证计划和报告、质量门禁材料，以及多个阶段的PoC/研究工作台代码。请先阅读各目录README、报告中的版本范围和限制，再引用测试结论。

关键登记文件：
- `SOURCE_REQUIREMENTS.csv`：需求来源登记；
- `REQUIREMENTS.csv`：规范需求候选；
- `TRACEABILITY.csv`：需求与任务/测试/验收关系；
- `TASK_BACKLOG.csv`：开发任务候选；
- `TEST_ACCEPTANCE.csv`：测试与验收候选；
- `CAPABILITY_OWNERSHIP.csv`：能力归属及跨模块公共能力登记。

这些登记库是持续维护的工作基线，不应被视为已逐条完成验收的清单。需求原文、助手建议、合规约束和待决事项必须保持来源区分。

## 开发原则

1. 用户确认需求是产品范围依据；助手建议必须单独标识并经确认后才能升级为承诺。
2. 金融数据必须保留来源、授权、口径、时间可用性、修订版本及质量状态；不可把缺失值静默当作零。
3. 回测和历史研究必须锁定数据、规则、公式及标的池版本，检查未来数据泄漏、幸存者偏差和交易约束。
4. AI仅作为辅助研究能力；不得独立执行真实交易或修改核心金融数据。真实交易默认关闭并与研究脚本隔离。
5. 真实账户信息、API密钥、凭证、受限金融数据及个人数据库不得提交Git。
6. 每个开发任务关联需求、测试和验收证据；不得伪造测试结果或用新结果覆盖历史失败证据。
7. 优先增量开发和可运行闭环，避免为治理而治理，也避免未验证的大规模重构。

## 当前状态

- 产品需求：已完成多轮用户需求收集，已有结构化登记及覆盖审计材料；仍需持续核对原始需求和逐条验收。
- 架构：已有总体架构评审稿和技术选型建议；不是冻结的最终架构。
- 技术验证：仓库保留多轮PoC及评审记录；不因迁移提交而重新执行基础验证。
- 代码：已有多个阶段的PoC/研究工作台实现；需明确生产代码与验证样例边界。
- 质量：已有门禁、缺陷、权限、安全及追踪材料；后续开发继续执行适用门禁。

## 本地开发

在 `integration/mvp-research-baseline` 上，安装 Python 依赖后运行 `pfrt-service`，或在仓库根目录用 `python -m pip install -e .` 安装；Web 工作台位于 `apps/web`，用 `npm ci --prefix apps/web` 安装依赖并用 `npm run dev --prefix apps/web` 启动。当前服务仅面向本机合成 schema v2 研究验证，真实供应商与生产部署未启用。`recovery/m12/` 保留原始恢复快照与历史运行证据。

## 分支策略

- `main`：稳定基线，受保护；
- `develop`：集成开发（按需启用）；
- `feature/*`：功能开发；
- `fix/*`：缺陷修复；
- `docs/*`：文档整理；
- `release/*`：阶段发布。

禁止对已有历史分支做强制覆盖。合并前必须检查差异、测试证据和敏感文件。
