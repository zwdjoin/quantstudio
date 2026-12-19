# M1.0 初始化评审报告
分支mvp/m1.0-initialization；M0.4结束标签m0.4-end-20261128，基线96a03b0。原2642/2606需求记录未改；历史PoC文件逐项hash验证，结果见M10_GATE。
本阶段只交付工程基础与治理/缺陷测试评审材料，不能作为业务模块或产品交付。正式后端不依赖历史PoC；隔离复现工具单独读取历史合成实现，不启用真实数据、交易或研究脚本。
实际运行M10-20261127T163232Z-29440029，分级结果：{"formal_foundation": "PASS", "historical_financial_defects": "FAIL", "formal_desktop_build": "NOT_RUN", "module_acceptance": "NOT_RUN", "real_supplier": "BLOCKED", "mvp_release": "NOT_RUN"}，整体FAIL。正式测试/构建日志和复现actual保留在同一run中。金融缺陷FAIL表示复现出未修复缺陷；不是基础服务单元失败，不能据此宣称整体通过。
本轮文件：apps、backend、packages/contracts、research_sdk、fixtures、docs、scripts、pyproject和requirements.lock，以及根目录要求的治理文件。无生产数据schema迁移；无PoC业务代码迁入。仅.gitignore增加正式开发产物忽略，历史源文件零改动。
许可验证最高优先BLOCKED；MVP范围仍评审稿，部分历史来源是摘要待复核。缺陷按DEFECT_REGISTER依赖实施，正式金融模块/四平台/原生构建和产品发布NOT_RUN项均不外推通过。完成本阶段后停止扩展。
