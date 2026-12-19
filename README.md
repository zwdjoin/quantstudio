# quantstudio

## 本机合成研究工作台

在 Linux、Python 3.12 和 Node 24 下验证。仅限可信本机，使用三个合成标的、六个交易日。下方万行报价用于负载测试，与选股样本相互独立。实盘、真实供应商与不可信脚本保持关闭。

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r round4/requirements-linux.txt
(cd round4/ui && npm ci && npm run build)
.venv/bin/python -m round4.workbench
```

使用终端打印的本次会话地址进入本机页面，勿分享。服务绑定回环地址 5184 和 8784。每次启动发布新样本，旧版本和实验保存在 .quantstudio-local/。可通过 PFRT_M04_DATA 指向专用本地目录。旧实验按原始 JSON 打开，无生产库迁移。关闭程序使用 Ctrl+C。

选 2024-01-05 和 MA3，点击筛选按钮。SYN00002 收盘 15、均值 14。默认本金 1000 元，10 股，费率 10 基点。点击回测并保存，1 月 8 日开盘 16 元成交，费用 0.16 元。次日退市，界面标出估值受限，按最近有效价计算期末参考净值 999.84 元。刷新后从历史实验重新打开。该规则只用于演示，未模拟退市清算。图表 MA3 按已有记录计算，选股额外要求窗口内连续可交易。

本轮涉及 PRODUCT-0004、0007、0009 和 DATA-0068 的 REQ/TASK/TC/AC，同号原记录和 M04_TRACEABILITY.csv 保留。回测 m04-backtest-2 修复同批次买卖的 T+1 可卖余额与失效价格标记。旧版本结果不自动重算。可运行以下回归，存储测试另建运行目录。

```sh
.venv/bin/python -m pytest -q round4/tests round3/core/test_core.py
.venv/bin/python round4/audit/run_a.py
```

[本轮测试记录](round4/runs/A-20261219T071048Z-215b96f1/) 包含有重叠的回归套件、API、浏览器、构建和合成账本。历史 M04_GATE.json 仅适用于当时版本。真实数据授权、交易规则、生产安全、跨平台和正式验收仍待完成。

## 原始资料

# PFRT 需求登记及总体架构评审包

入口：PRD.md → COVERAGE_AUDIT.md → MVP_SCOPE.md → SYSTEM_ARCHITECTURE.md → OPEN_QUESTIONS.md。

CSV均为UTF-8 BOM，可用Excel或其他表格工具读取。SOURCE_REQUIREMENTS.csv是来源登记（不是原始聊天导出），REQUIREMENTS.csv是规范候选，TRACEABILITY.csv是双向可查询关系，TASK_BACKLOG.csv及TEST_ACCEPTANCE.csv为未实施/未执行的任务与测试占位。groups.txt为转录数据，build.py为生成及内部结构检查脚本。AUDIT_COUNTS.json是生成时检查结果。

不要把本包当冻结的开发范围：01–05早期原文不可见；06–11人工转录未独立核对；助手建议部分以摘要保留；语义归并仅有限；条目优先级是初始候选标签；具体验收仍需逐条设计。架构仅供评审及技术验证，未创建金融业务代码。见COVERAGE_AUDIT.md。

## V0.10 增量入口
先读 AUDIT_V0.10.md 与 POC_REPORT.md，再读原 V0.9 需求及架构。新增 CSV 为审计覆盖层，原登记库未重写。运行 python audit_upgrade.py 及 python poc_checks.py 复核。未通过目标平台及完整PoC前不得宣称可正式上线。
