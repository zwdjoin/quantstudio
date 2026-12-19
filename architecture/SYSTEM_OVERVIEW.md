# 现状、缺口与基线

采用本机独立后台与模块化单体。前台可替换、后台可持续、计算可移出、事实版本不可覆写。所有研究从版本化数据入口开始，最终产物是可重建的实验和知识引用。实现优先打通 [MVP](MVP.md)，不以历史局部通过跳过新工程门禁。

## 证据对照

已按 GitHub 返回的 base/head 核对本地三点差异，以下为变更文件数。历史结论限定在相应代码、样本和环境。

来源|实际检查|可继承与缺口
---|---|---
[基础资料](https://github.com/zwdjoin/quantstudio/pull/1) ebb7eab → a88e491，728|[需求](../PRD.md)、[审计](../COVERAGE_AUDIT.md)、[原架构](../SYSTEM_ARCHITECTURE.md)、[路线](../ROADMAP.md)、[安全](../SECURITY_COMPLIANCE.md)、[风险](../RISK_REGISTER.md)|原稿“未进行技术原型”已被后续局部证据更新。仍保留未冻结状态
[验证归档](https://github.com/zwdjoin/quantstudio/pull/2) a88e491 → 88d4d16，1057|validation 下 b08be4babeb8 的 CENTER-20261128T070501Z-40fed102/result.json 为 regression_only，另见 explicit-accept 同号命令及 bench-final-f897c82f|DATA 指纹 f27259a7 有独立合成验收；不外推真实供应商
[界面归档](https://github.com/zwdjoin/quantstudio/pull/3) a88e491 → 637be93，17|原生截图、b08be4babeb8 的 main.tsx 和排序键|复用边界见 [UI](UI_ARCHITECTURE.md)，人工原生待验
[工程快照](https://github.com/zwdjoin/quantstudio/pull/4) a88e491 → 9d88197，311|development_snapshots/local-m1 下 ADR_INDEX、QUALITY_GATES、金融规范、M11_TEST_REPORT、M12_CLOSEOUT_REPORT、M12_GATE 和缺陷表|M1.0 的 21 个锚点不能替代总库。M1.1 的 39 项经契约迁移，旧 38 通过 1 错误保留，M1.2 金融 51 和行情 20 项重叠 8 项。整体 PARTIAL_PASS，资源观察部分通过，终端独立验收和真实授权阻塞，完整金融及发布未执行

[早期验证](../POC_REPORT.md) 与 [第二轮](../POC_ROUND2_REPORT.md) 支持 Mac 原生重连、23 项提交故障及百万/千万行合成路径；不能证明 Windows、Linux 或当前整版追加容量。[第三轮](../round3/TECHNICAL_REVIEW.md) 的 [指标边界](../round3/design/INDICATOR_CONTRACT.md) 区分前缀重算与增量。[第四轮](../M04_TECHNICAL_REVIEW.md) 合成闭环局部通过，后续缺陷优先于早期乐观推断。保留 [早期 ADR](../ADR_PROPOSALS.md) 与 [M04 提案](../M04_ADR_PROPOSALS.md)。16 项缺陷中 DAT 五项限原合成证据，其余十一项随模块重验。

## 冲突处理

- 旧 PRD 将 Linux 服务端列首期，[MVP 稿](../MVP_SCOPE.md) 保留兼容原型，本次任务列未来扩展。当前先保留无头边界，Linux 作为后续部署候选，P0 承诺变更待确认。
- 早期金融契约限制合并报表，后续扩充发行人、母公司与单位。按版本读取，禁止用新口径静默解释旧值。历史 BT 编号以收尾登记为准。
- 需求摘要、助手建议与合规候选保留原分类。新架构不替代旧验收库，归档分支按内容去重，完整工程迁入须恢复来源路径和依赖。
