# QuantStudio本地盘点报告

## 范围与现状
盘点实际存在的qc技术验证/pfrt_v0.10、v0.20、v0.30；/Users/zwd/work/project/pfrt_v0.10不存在，未补造。v0.10不是Git仓库，v0.20有未提交恢复/UI改动，v0.30工作区开始时干净。初始分支codex/m1.2-closeout。

远程已实查main、poc/m0.4-research-loop、recovery/research-workbench及docs/project-baseline。PR #1为草稿，head=a88e4916b649ecd096d50613f0ffa071a3d45e55，目标main。绝不向其head推送、评论、合并或改描述。新增三个草稿PR以该提交所在分支为base，形成增量审阅，只有之后人工合并才会改变基线。

## 差异及版本
尚无任何远程分支包含的本地提交有6个：f8df71f、3cf5d00、76c5e4e、870acfb、865408a、b08be4b，覆盖M1.0至M1.2收尾。M0.1–M0.4已有远程成果但存在同路径内容差异，不能直接覆盖；CSV按Git blob检查远程所有已获取分支，而非只看main。多个本地版本内容重复只存一份，保留每次来源映射。v0.20工作区逐项见STATE与INVENTORY；未提交不等于远程遗漏。

## 清单与提交建议
INVENTORY.csv是版本级清单，包含原路径、来源版本、Git blob、大小、状态、分类及风险；同路径多行是历史版本，不是文件重复上传。ARCHIVE_INDEX记录安全复制文件的SHA-256。完整含大体积生成物的原始清单位于本机review_exports，公开清单不混入数万条编译缓存。

A验证：Python验证/自动化脚本、性能及安全检查、金融测试、历史成功/失败/阻塞证据。B界面：前端组件、CSS/图表/交互及源版本。C工程与设计：M1模块化单体候选、契约、需求追踪、ADR和验收材料，保持原成熟度。环境及依赖以每个源码版本/原报告为准，本次没有重跑历史基础验证。

## 安全及不建议提交
依赖环境、node_modules、Rust产物、pycache、数据库/Parquet/运行凭证、未检查压缩包、大文件均保留本地。二进制图像需要视觉隐私审查，尚未审查的不发布；不删除。风险表只列位置/类别，不打印秘密。模式扫描未发现可直接确认的活跃密钥；这不构成无个人信息或授权问题的保证。数据库和私有runtime未读取内容，供应商及真实账户数据不允许发布。

## 目录及计划
validation/local-snapshots：验证与证据；prototypes/ui/local-snapshots：界面源版本；development_snapshots/local-m1：正式工程候选的历史快照。保留原目录，不移动正式模块、不复制门禁到另一套生产流程。目录副本依赖跨类别文件与原仓库路径，运行时先按来源索引恢复完整版本，不能直接把单个快照子目录当完整构建。

A/B/C各用一个新分支与草稿PR，全部基于a88e491，独立提交、不强推、不改main、不合并。风险和截图部分明确保留待审，未声称全部原始二进制已公开。静态盘点验证仅核对内容哈希、安全模式、原路径和远程差异，无产品功能或重新验收声明。

本次安全归档唯一内容数：{'C_DESIGN_ENGINEERING': 308, 'B_UI': 13, 'A_VALIDATION': 1045}；未发布候选：2365。

追加视觉审查：已确认一张M1.2原生WebView合成界面不含账户或凭证，随B分支归档；其余截图未公开。工作区细项与暂存状态见STATE，完整逐文件元数据表保留review_exports/QuantStudio-full-local-inventory.csv。
