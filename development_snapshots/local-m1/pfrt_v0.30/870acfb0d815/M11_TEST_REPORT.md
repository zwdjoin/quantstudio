# M1.1剩余数据中心建设评审

当前范围：正式master、market_bar、独立因子、财务维度、PIT时钟、单写发布/备份恢复、统一本地Python查询、供应商授权协议、回归与验收分离。无新增外部金融API、无完整终端、指标或回测业务；真实供应商仍BLOCKED。

实际回归CENTER-20261128T043102Z-739be36f，39项正式金融测试通过，必需编号与断言清单FINANCIAL_REQUIRED_TESTS.json；同run的governance/history检查通过。L1实际执行M101-20261128T043103Z-fa1ce2d5：PASS。源码/测试/黄金/policy指纹48d08bdb6781d05c8bd691bb386bfa2843eed61c948c453d08be1f84ac7dcd00，明确验收记录CENTER-20261128T043102Z-739be36f；不是回归自动覆盖验收。最新失败/源码变化使当前有效状态失效，事件历史保留。原M0.1至M1.1的1226个受保护文件hash一致，包括FIN-20261128T034841Z-52f191c9；原始2642来源/2606候选及原TC/AC状态未改。

新增测试覆盖：稳定标的及发行人/历史别名/退市/市场日历session；非法OHLC、重复键、无效标的/期间/非交易日、停牌与缺失；多标的/范围查询和资源限制；原始价/独立因子调整视图；跨日时区、修订和未知available_at；母公司/合并、CAS、单位及null；复杂公司行动拒绝；幂等发布、提交后响应丢失确认、在线备份期间新发布、旧备份恢复保护新增资产、恢复中断重试、staging宽限；未经授权供应商无网络调用。旧15项专项测试完整保留。

性能：100标的×1000合成weekday session，10万bar+10万factor+200财务行；不是实际交易所假期或全市场数据。发布9.530s；单标的1000行P50/P95=13.927/16.507ms，多标的10×1000行=65.663/72.424ms，财务PIT=8.393/11.328ms，各20次。进程峰值RSS 1084162048bytes，含Python夹具/深拷贝/发布；两版本磁盘1469777bytes（高度可压缩合成数据）。首次hash4次，60次warm查询后仍4次；一条修订采用完整不可变快照重建12.147s，不宣称分区增量优化。
首轮128MB发布预算OOM原始日志已保留；该探索失败未在异常前捕获完整逐文件源码hash，后续成功性能样本均与当前实现hash核对。512MB有界预算同规模复测通过；查询256MB，原schema1仍128MB。性能没有清空OS页缓存且非独占性能实验，可能与工程检查短暂重叠；不能从此推出真实供应商数据/完整金融终端SLA。

修改：backend/src/pfrt/master及datasets正式模块；schema1发布owner以hook复用（不复制历史PoC），本地时间校验修复；Query契约产物；显式acceptance ledger、门禁/断言测试、黄金fixture与文档。schema2为新不可变版本，无自动覆盖schema1/旧研究记录；恢复仅补缺、不回滚新增资产。单写可信目录、文件stat缓存和备份范围详见DATA_PUBLICATION_PROTOCOL，不声称恶意同用户隔离或多写者安全。
16项历史缺陷/计划保留，DATA当前P0强制门禁；DEF-BT-01继续为成交时点、DEF-BT-02继续为T+1。FIN-DATA-CROSS仅数据局部，完整FIN-CROSS保持NOT_RUN。源供应商授权、真实市场日历及披露历史、复杂行动、其他资产、Windows/Linux持久化与跨模块验收仍未完成。

复现：PYTHONPATH=backend/src .m101/venv/bin/python scripts/financial_gate.py --module DATA --regression-only；显式验收--accept <当前run_id>；L1入口scripts/quality_gate.py --gate L1；性能脚本scripts/m11_center_benchmark.py <全新结果目录>。默认模块检查不自动验收。所有新日志和失败保留，M11_GATE区分专项/合成模块/供应商/产品；总体BLOCKED，不是完整产品发布。
