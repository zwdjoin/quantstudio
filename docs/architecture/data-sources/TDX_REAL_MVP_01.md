# TDX 本地真实行情 MVP 0.1

## 范围

用户确认本轮先检查一只 A 股普通股票的完整日线。关联 REQ-DATA-0023、0040、0082 和同编号 TASK、TC、AC。正式验收状态保持待核对。此切片提供只读检查及终端参考比较工具，尚未发布标准数据。

## 检查方式

运行 `PYTHONPATH=backend/src python scripts/inspect_tdx_real.py --ledger LEDGER --source SOURCE --symbol SYMBOL --report NEW_REPORT`。账本必须为既有 M2.9.3 账本。工具读取指定批次的 Raw 分区并检查校验值，将选定原文件的 SHA-256 和逐行数值与账本及 Raw 数据比较。报告须放在仓库及源目录之外，以 0600 独占创建。

可通过 `--reference REFERENCE_JSON` 提供通达信终端独立抄录的单日参考。JSON 包含 `symbol`、`trade_date`、`open`、`high`、`low`、`close`、`volume`、`turnover`、`price_divisor`、`volume_multiplier`、`amount_multiplier`、`display_decimals`、`reference_id`。数值和倍率使用十进制字符串，显示精度为各字段对应的整数位数。倍率是待核验假设。价格和成交量比较考虑显示舍入，金额另考虑 binary32 表示误差。单日匹配不证明整个历史区间的单位、复权口径或授权。

## 准入边界

磁盘记录按小端候选格式检查，保留末字段和金额原始位模式。Raw 分区中的浮点数不保留所有原始位模式，因此精确检查需要原文件。日期顺序、OHLC、金额异常保留标记。终端参考匹配仅供独立复核，不能自动提升准入状态。

来源授权、证券身份、历史适用区间、交易日及字段语义须取得独立证据。缺失时保持 UNKNOWN，禁止 Standard 发布。严格 PIT、复权和交易保持关闭。现有 synthetic-m11 契约不变。

无数据库迁移。工具不会修改原文件、Raw 分区或账本。真实数据及详细报告不得提交 Git。
