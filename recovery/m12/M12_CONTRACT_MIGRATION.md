# M1.2金融测试契约迁移

本轮用户第二节已明确批准迁移。FACTOR_LISTING_PERIOD保持有效，标的适用期间为上市日包含、退市生效日不包含。没有删除校验，也没有放宽容差或断言。

v1来源为Git提交865408a；完整原测试文件、原39项必需测试绑定及断言阈值、当时门禁与缺陷状态保存于docs/quality/contracts/m12-v1。此前CENTER-20261128T055030Z-eb7a9c4f等38 PASS、1 ERROR执行记录保持原样；旧验收事件不改成新PASS。

v2由M12_TEST_CONTRACT_V2.json标识。原test_center.CenterTests.test_alias_history_and_delisting保留同一测试目标和全部3项金融断言，仅增加一条夹具语句：同步移除对应标的2024-01-08及之后的factors，与既有market_bar清理保持一致。其余原测试方法的AST不变。更新当前断言定义哈希，保持原最小断言数；原39项编号仍是必需测试集合的子集。

|来源/目标|新旧测试映射|验收要求|
|---|---|---|
|REQ-DATA-0068，TASK-M12-API，AC-M12-DATA-V2|原test_alias_history_and_delisting → v2同名目标|历史新旧代码解析、退市状态、失效代码拒绝全部保留|
|REQ-DATA-0002，TASK-M12-API，AC-M12-DATA-V2|test_m12_contract.FactorContractV2.test_factor_pre_on_and_after_delisting_rejected|分别拒绝上市前、退市日、退市后因子，必须为FACTOR_LISTING_PERIOD错误|
|REQ-DATA-0068，TASK-M12-API，AC-M12-DATA-V2|test_m12_contract.FactorContractV2.test_migrated_original_financial_assertions_unchanged|独立检查原金融断言AST及数量相等|
|REQ-DATA-0001，TASK-M12-API，AC-M12-DATA-V2|test_m12_contract.FactorContractV2.test_old_immutable_version_not_changed_by_new_listing_contract|失败发布和新合法版本发布均不改变旧版本文件哈希及原查询结果|

来源及原始TASK/TC/AC继续以REQUIREMENTS.csv、M12_TRACEABILITY.csv为准，以上是增量实施映射，不补造需求原文或修改原确认状态。

正式DATA执行范围为原39项加12项严格契约检查，共51项，分别绑定FIN-DATA、FIN-PIT、FIN-CALENDAR、FIN-ACTION、FIN-DATA-CROSS。原15项行情回归也全部保留；当前行情套件20项，其中8项与DATA套件重叠，不累计宣传为70项独立测试。

回归和验收仍是两个操作：先用financial_gate.py --module DATA --regression-only产生新编号、当前源码指纹及实际断言记录，再用financial_gate.py --module DATA --accept <本次编号>写入新的独立验收事件。仅更新当前有效指针；历史事件、失败日志和旧不可变文件不覆写。新发布实现版本为datasets-m12.1，旧不可变版本不被自动重写或清洗。

收尾查询完整性修复：test_m12_contract.FactorContractV2.test_action_query_limit_applies_after_pit_corrections关联REQ-DATA-0004、TASK-M12-API、AC-M12-DATA-V2。已复现公司行动更正在LIMIT之后过滤造成漏记录；现于SQL限额之前执行PIT更正过滤。精确上限必须返回全部有效记录，超限拒绝，更正前的原记录仍可见。首次失败日志保留。
