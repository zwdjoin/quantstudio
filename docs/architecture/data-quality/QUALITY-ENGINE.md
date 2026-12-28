# 质量执行

复用 DayStore 的 Manifest 和不可变分区。按分区校验文件指纹，再使用受限内存 DuckDB 执行检查。按分区指纹、规则指纹、执行器版本及日期范围复用结果。中断时已提交分区可供重试使用。全量重检使用 full 参数，已存在的相同输入结果必须一致。

OPS_SYNC 和 OPS_PLAN_EXECUTE 完成原有接入及逐行核对后运行质量检查。检查失败时不修改已写入的 Raw；任务重试可复用已检查分区。LOCAL_QUALITY 支持指定版本、日期范围及全量重检。授权、租约及取消状态在分区边界复核。

命令入口为 `python -m pfrt.data_operations --config CONFIG quality --key KEY`。可用 `--version`、`--start`、`--end`、`--full` 指定范围。任务由现有 Worker 执行。
