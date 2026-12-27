# M2.2 策略与因子研究

## 范围

对应用户 M2.2 方向 E。复用现有因果指标表达式引擎和研究范围依赖解析。定义、参数和适用范围参与内容版本，策略目录采用追加版本与预期版本比较更新。策略声明仅供研究，不授权执行。

## 因子诊断

`pfrt.datasets.factor_research` 提供 `define_factor`、`analyze_factor`、`compare_factors` 和 `evaluate_outcomes`。输入每条记录包含证券、交易日期、字段、可用时间及决策时间。每只证券独立按日期计算。缺失值不补零。报告包括字段依赖、数据版本、输入及结果指纹、覆盖率、分布和缺失数。两因子相关性采用共同非缺失记录，样本不足或常数序列返回空值。

前瞻收益只作为独立标签输入。标签包含结束日期、期限和可用时间，超过报告截止时刻的标签不参与 IC 计算。逐日截面 Pearson IC 及均值仅供实验分析。输入时间、期限和来源由调用者提供，本工具无法证明其真实性，也无法核实交易日历及历史版本。所有结果均标记 EXPERIMENTAL，不开放研究准入、严格 PIT、Standard 或交易。

## 使用

本地 JSON 输入可通过 `python -m pfrt.datasets.factor_research` 的标准输入传递。请求对象包含 `operation` 和 `arguments`，操作为 `define`、`analyze`、`compare`、`outcomes`、`strategy`。认证本地服务提供 `POST /api/v1/factor-research/evaluate`，以及策略目录的 GET/POST 接口。HTTP 请求受已有服务大小和认证限制。

策略定义使用已有回测公式的 C 字段，可用整数周期参数如 `MA(C,N)`，通过 parameters 绑定后生成 resolved_formula。定义保存时重新验证版本和依赖，修改同名策略须提供 expected_version。空市场或证券类型列表表示未限定适用范围，调用方不得视为已验证。执行仍须经原有研究范围和证据门禁。

测试使用生成数据，覆盖因果窗口、未来时间、缺失、版本冲突、标签成熟及命令行。真实金融数据及私有报告不进入仓库。
