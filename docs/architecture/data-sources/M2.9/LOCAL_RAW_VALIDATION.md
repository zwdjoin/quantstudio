# 本地 TDX Raw-only 验收

真实报告、原始数据和恢复副本只保存在授权本机目录，禁止提交仓库。验收范围需有用户明确授权，脚本只接受既有单文件 Raw-only 回执指定的内容指纹。必须显式传入 `--acknowledge-local-raw-backup`。该确认仅代表本地操作同意，不能证明供应商许可或标准金融语义。

`scripts/validate_tdx_local_raw.py` 通过现有 TDX Provider 授权门禁、TaskQueue、Worker、LocalDayUpdateHandler 和 DayStore 执行。脚本先验证匹配文件并使用现有 Analyzer 检查隔离副本。每次使用新的私有目录，报告以 0600 创建。备份和恢复到独立位置，核对所有分区哈希、查询计数与查询摘要，并复核源文件身份、大小、时间戳和内容哈希。

使用 `--source` 指定授权目录，`--source-file` 显式指定其中获准的单个普通文件，`--prior-receipt` 指定之前的本地单文件回执，`--output-root` 指定仓库和源目录之外的私有目录。必须传入 `--acknowledge-local-raw-backup`。授权范围和源文件指纹不匹配时安全失败。目录枚举用于验证文件布局，只有选中的源文件会被读取内容。成功输出中的回执路径相对于输出根目录。报告不包含原始行情。原始文件及旧回执均不覆盖。未开启标准发布和严格 PIT。
