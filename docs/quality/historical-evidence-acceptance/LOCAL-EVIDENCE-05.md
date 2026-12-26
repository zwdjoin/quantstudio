# TDX 量额差异与历史证据 0.5

## 核验范围

关联范围：REQ-DATA-0123/TC-DATA-0123（字段单位与精度）、REQ-DATA-0126/TC-DATA-0126（来源与授权）、REQ-DATA-0134/TC-DATA-0134（数据修订）。本记录补充受限证据，不代表这些父需求已正式验收。

以 PR #95 合并后的 main 为基线。复用此前源文件、Raw 和 LOCAL_REAL_NON_PIT 实验版本。原始行情和数据库保持只读。逐行值、SHA-256、全部差异、浮点位和私有参考输入存放于本机权限 0600 的审计目录。

原始文件、Raw 和实验转换在本轮均重新指向同一证券文件和版本。原始到 Raw 为 6,452 行、0 差异、规范行指纹相同。Raw 到实验转换也是 6,452 行、0 差异，拒绝记录为 0。实验版本仍为 LOCAL_REAL_NON_PIT，不构成 Standard 准入。

项目归档中检查到 58 个 Raw catalog，仅 1 个唯一内容版本与本证券当前原始文件指纹相同，另两条 catalog 引用是该版本的备份/恢复副本。这表明可核对的存档没有该证券同一来源的多修订序列，无法据此证明整个本机环境或供应商不存在其他版本。

## 量额单位矩阵

此前 8 个对照数字来自上交所官方页面的搜索索引摘录。它不是原始历史行情文件，也无法提供完整发布时间、下载批次和授权证据。下列匹配计数只描述这些显示数字与候选转换的关系，不能作为独立行情 PASS。

| 候选转换 | 8 个索引显示样本匹配数 | 单位依据与限制 |
| --- | ---: | --- |
| open/high/low/close_raw / 100 | 各 8/8 | 对照样本支持这个数值缩放，TDX 官方 DAY 格式证明仍 UNKNOWN |
| volume_raw * 1 股，对比上交所万股显示 | 6/8 | 搜索索引样本有 2 条超出显示舍入范围 |
| volume_raw * 100 股 | 0/8 | 样本不支持此数值候选，不能反推官方文件规范 |
| volume_raw * 10000 股 | 0/8 | 样本不支持此数值候选 |
| amount_float32 * 1 元，对比上交所万元显示 | 4/8 | 4 条超出显示舍入范围 |
| amount_float32 * 1000 元 | 0/8 | 样本不支持此数值候选 |
| amount_float32 * 10000 元 | 0/8 | 样本不支持此数值候选 |

脚本还检查每行 amount / volume 是否落在当日最低和最高价之间。6,452 行中，有两组联合比例都能使所有有效行满足这个范围：volume_raw × 1 股搭配 amount_raw × 1 元，以及二者同时乘以 10,000。该校验只能约束两字段的相对单位，不能单独确定其绝对单位。

成交额的 float32 报告逐日保存原始位型、精确二进制转 Decimal 值、相邻 float32 间距及半 ULP 上界。应用原有显示舍入界限时，4/8 匹配。额外展示半 ULP 诊断后有 3 条差异进入两种舍入边界之和，仍有 1 条无法解释。该诊断不改变逐日差异和 FAIL 结论。所有候选转换、误差和原始数值均保存在本地详细矩阵。

## 官方文件与 API 语义边界

- [TDX 公式函数文档](https://help.tdx.com.cn/gspt/docs/markdown/redword/functionlist.html)将公式变量 VOL 说明为“手”，AMO 说明为“元”，且说明复权状态会影响 CLOSE。它定义公式层字段，不能证明 DAY 文件中的成交量整数以手存储。
- [TDX 量化 API K 线文档](https://help.tdx.com.cn/quant/docs/markdown/mindoc-1ctuhthaq5qmg/mindoc-1h10g60jt68sc.html)说明 API 的 OHLC 为元、股票成交量以股、成交额以万元，并提供显式不复权和复权选项。这是 API 返回口径，未声明本地 DAY 二进制采用相同单位。
- [上交所历史行情接口说明书](https://bsp.sseinfo.com/admin/static/public/2024-06-07/0017f8fa1c1a47cb997d433c6d05fc11/%E4%B8%8A%E6%B5%B7%E8%AF%81%E5%88%B8%E4%BA%A4%E6%98%93%E6%89%80%E5%8E%86%E5%8F%B2%E6%95%B0%E6%8D%AE%E6%8E%A5%E5%8F%A3%E8%AF%B4%E6%98%8E%E4%B9%A6.pdf)定义其 Level-1 行情字段单位。它属于另一套接口，不能证明 TDX 文件单位。
- [上证所历史数据产品说明](https://www.sseinfo.com/services/assortment/historical/)列明历史日 K 线产品并提供业务申请入口。[授权声明](https://www.sseinfo.com/aboutus/authstatement/)要求接收或使用交易所证券信息取得许可。[官方价格页面](https://www.sseinfo.com/services/cpfwjg/)列出历史行情服务和单购日 K 线费用。

没有取得 TDX DAY 官方格式说明，没有调用 TDX API，也没有订购上证所历史数据。量额单位在 DAY 文件层仍然 UNKNOWN。此阶段没有可信独立日行情文件。

## 复权、日历、公司行为与 PIT

本地候选使用 price_raw / 100 作为价格，不做复权。TDX API 另有 none、front 和 back 等选项，说明 API 可以选择价格视图，不能推导本地文件历史上采用何种加工。价格跳变只是原始价格序列现象，不能单独确认事件或复权状态。

Raw 记录没有 published_at、received_at 或修订时间。Raw catalog 有本地 ingested_at，它只记录导入时间。当前核验范围没有与该原始文件相连的更早或后续内容版本序列。PIT 状态为 NOT VERIFIED，不能把本地导入时间当成供应商首次发布时间。

上交所休市公告可核实特定年份和节假日。该单独公告不足以覆盖 1999 至今的交易日期、临时休市及证券停复牌状态。一个除息公告只证明该条公告所述事件存在，不表示历史公司行为已完整覆盖。当前交易日历与公司行为均 NOT VERIFIED。

## 结论与准入

成交量显示样本差异 2/8，成交额差异 4/8。参考源本身只是搜索索引摘录，因此不能从匹配或差异推导出交易所原始行情结论。差异没有修正或删减。

- TDX DAY 二进制官方字段语义：UNKNOWN。
- TDX 公式层与 API 层单位：有官方资料，但不直接等于 DAY 文件单位。
- 完整独立历史行情文件及其授权：NOT VERIFIED。
- 历史修订及首次可用时间：NOT VERIFIED。
- 交易日历和公司行为全历史覆盖：NOT VERIFIED。
- 真实历史回测：BLOCKED。
- 严格 PIT 与 Standard 发布：关闭。

## 工具与测试

新增 scripts/acceptance/tdx_reference_diagnostics.py 复用已有 TDX 独立结构解码器，生成成交量和成交额候选矩阵、逐日差异和 float32 ULP 诊断。数据输入和结果报告只能保存在本地私有目录。合成测试覆盖单位假设、显示精度、缺失样本、错误口径及 float32 边界。

`PYTHONPATH=backend/src .venv311/bin/python -m pytest -q backend/tests/acceptance backend/tests/evidence`：19 项验收测试和 24 项证据测试通过，共 43 项。完整本地金融/数据回归 380 项、M1.2 market 32 项、研究 API 15 项、回测 7 项、Level 2 12 项、Level 2B 31 项、Center/Evidence 40 项均通过；Web review 构建通过。Chrome 预览、HTTP 导入/重启、Worker、Experimental 和 Research 工作台检查通过，均使用合成夹具。HTTP 浏览器测试显式指定 Python 3.11；宿主默认 `python3` 为 3.9，首轮启动因运行时不兼容失败，不计入通过。

真实数据诊断退出 1，保留量额差异，未更改原始文件。该命令的 FAIL 是预期的证据结论，不属于合成测试失败。
