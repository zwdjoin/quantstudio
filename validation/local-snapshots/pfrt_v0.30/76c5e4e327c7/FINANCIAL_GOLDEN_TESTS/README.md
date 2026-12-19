# M1.1金融黄金测试
固定人工输入及离散参考结果：fixtures/financial_golden/m11.json（明确synthetic，不是真实金融行情/披露记录）。正式测试：backend/tests/financial/test_data.py；实现仅backend/src/pfrt/datasets，不import历史PoC。
PIT初值101.125/201.250/301.000/401.000，修订后102.125/201.250/301.000/401.000；时间边界及UTC等价必须精确一致。公司行动10股×2=20股、10股×0.25=2.50 CNY为参数解释参考，不代表账户记账引擎。缺失null必须保持，金额/键/版本选择绝对和相对容差均为0，不为通过测试放宽容差。
缓存/故障/恢复参考为协议不变量：已提交清单永不引用未持久化输出，未提交孤立不可见/宽限保护；硬退出前事务回滚，已引用历史不可删除。故障注入分别覆盖文件输出、rename、事务提交前后，另有实际子进程硬退出。
执行：PYTHONPATH=backend/src .m101/venv/bin/python scripts/financial_gate.py --module DATA；ALL保留其他金融缺陷的失败和NOT_RUN，不阻止DATA单独回归。
