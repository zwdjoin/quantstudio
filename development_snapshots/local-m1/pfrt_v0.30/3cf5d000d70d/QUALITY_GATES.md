# 统一质量门禁
执行：`.m101/venv/bin/python scripts/quality_gate.py --gate L1`；`--gate L2 --module IND`；`--gate L3 --module DATA`；`--gate L4`；完整发布`--gate L5`。m10_check.py兼容同样参数，默认完整L5且传播退出码。Windows使用对应venv Scripts/python。
L1 Foundation：正式单元/ASGI、治理、历史保护、门禁子进程自测、契约安全、Wheel、React构建。L2 Module：正式模块验收，当前未实施为NOT_RUN；L3 Financial：10项强制金融回归，按IND/DATA/BACKTEST选择，只复现PoC通过不能关闭缺陷；L4 Integration：正式Tauri macOS构建/真实进程启动（仅空壳集成，不是完整金融UI验收）；L5 Release：必须执行L1-L4全部模块并检查授权/认证隔离，不允许模块过滤跳过必需关卡。
退出码：PASS0 FAIL1 BLOCKED2 NOT_RUN3 PARTIAL_PASS4 ERROR5。聚合优先ERROR→FAIL→BLOCKED→PARTIAL_PASS；PASS混合NOT_RUN为PARTIAL_PASS；仅全PASS为0。异常、非法CLI或缺失证据失败关闭。GATE_POLICY.yaml为JSON语法的合法YAML，执行器读取并验证已支持策略；不接受未经实现的策略静默生效。GATE_STATE_SCHEMA.json验证实际报告和退出码对应。
每次独立UTC+UUID目录；只读取本run内复现结果，历史仅做hash保护及对照。测试夹具显式self-test标识不能写正式M101_GATE。正式代码不import历史PoC，复现仅在隔离工具执行。完整Release结果写M101_GATE.json；Foundation的独立PASS不外推产品通过。
缺陷reproduction_status记录历史实现正确性结果（FAIL=缺陷成功复现），fix_status为修复实现状态；regression_status仅正式模块新回归；acceptance_status独立评审。已知计算/未来泄漏/非法发布/交易规则错误强制阻塞对应模块L3。未进入范围不修业务，仅保留OPEN。关闭需正式实现、独立回归及正式验收，禁止PoC历史PASS自动关单。
环境：`python3 -m venv .m101/venv`，`python -m pip install -r requirements-quality.lock`，`npm ci --prefix apps/web --cache .m101/npm-cache`。后续不再复用round2 Python/Node环境。Cargo仅复用历史下载缓存，不复用PoC源代码或target；新target为.m101/target。其他平台未验证不得声称跨平台通过。
