# Provider 字段规格与标准化状态矩阵

## 范围与判定方法

本矩阵只覆盖本分支代码、仓库内 M2.2/M2.3/M24 证据、上轮有限连通性记录，以及可定位的公开 SDK/项目源码和文档。没有新增行情请求；本轮没有取得新真实行情样本。文档声明、适配器映射和上轮观测分别标出，不能互相替代。

四个状态必须分开读：

- **单位已知**：特定 provider/interface/version 的字段单位有可定位证据；仅知道字段标签时标为“部分”。
- **换算已验证**：原生单位到目标单位的公式和适用范围均有证据。身份换算也须有证据。
- **Canonical 已生成**：当前 QuantStudio 质量/适配器路径确实写出 canonical 数值；有公式证据但代码未实现时仍为“否”。
- **允许交叉比较**：当前比较路径可在相同标的、交易日、复权口径、canonical 单位和质量条件下比较。它不表示独立来源，也不等于有正式使用许可。

“允许标准化”指当前非持久化 QA/预览模型能否产生规范字段；不代表已批准标准采集、持久化、展示、派生或商业使用。所有 Provider 的正式使用授权状态仍以授权登记为准，本轮未修改这些状态。

## 数值字段规格

| Provider / interface | 原始字段 | 原生单位及证据 | Canonical 目标与换算公式/依据 | 单位已知 | 换算已验证 | QS canonical 已生成 | 当前可交叉比较 |
|---|---|---|---|---|---|---|---|
| Tushare Pro `daily` | `open/high/low/close` | 数值字段为 float；原始币种、scale、precision 和 tick 适用期未由当前证据固定（`M22.TUSHARE.DAILY.DOC`；M2.2 field dictionary） | 目标 CNY/share；没有 source-scale 公式证据 | 部分：字段存在；价格单位/精度未知 | 否 | 价格字段可由 QA 模型映射；单位标签沿用 A 股市场约定，仍属 source-specific 规格缺口 | 仅作同一内部价格单位与 basis 下的探索性价格对照；不计正式规格已验收 |
| Tushare Pro `daily` | `vol` | provider-native 标签“手”；`M22.TUSHARE.DAILY.DOC` / `M24.TUSHARE.DAILY.DOC`；不含盘后成交量 | 目标股；不应用 `×100`，适用证券/日期 lot 规则未证明 | 是，provider-specific label | 否 | 否；native 值保留 | 否 |
| Tushare Pro `daily` | `amount` | provider-native 标签“千元”；同上；币种、精度和舍入语义仍有缺口 | 目标 CNY；不应用 `×1000` | 部分：标签有证据，完整金额单位未确认 | 否 | 否；native 值保留 | 否 |
| AKShare `stock_zh_a_hist_sina` | `date/open/high/low/close/volume/amount/...` | AKShare 公开接口文档列 `volume=股`、`amount=元`；来源标为新浪。复权参数为空/qfq/hfq；复权历史会随因子更新 | 单位目标 shares/CNY；文档定义的 identity `×1`；证据为 AKShare 文档与源码中的该接口输出约定（见下方 S1） | 是（该 AKShare 接口输出契约） | 是（identity mapping；仅该输出契约） | 否：当前 QS adapter/contract 仍标量额 UNKNOWN，且 optional dependency 是开放版本范围，尚未将证据版本绑定到运行环境 | 否：当前 QS canonical 未生成；未来启用也只能与不同上游、相同 basis 的合格样本比较；与 Sina 不能双计 |
| AKShare `stock_zh_a_hist_em`（候选，非当前 QS adapter） | `成交量/成交额` | 文档列成交量“手”、成交额“元”；来源为东方财富（S1） | `volume` 目标 shares：手到股比例未证明，不换算；`amount` 目标 CNY：identity `×1`，文档依据为 S1 | 量：是（手）；额：是（元） | 量：否；额：是（identity） | 当前 QS Eastmoney adapter：否，字段单位 UNKNOWN | 量：否；额：QS canonical 目前未生成，故否 |
| AKShare `stock_zh_a_hist_tx`（Tencent 候选，非当前 QS adapter） | `date/open/close/high/low/volume/amount/turnover` | 文档列成交量“股”、成交额“元”；adjust 支持 raw/qfq/hfq；来源为腾讯（S1） | shares/CNY identity `×1`，依据该 AKShare interface output contract；价格 scale/precision 和稳定覆盖仍待单独核实 | 是（该接口输出契约） | 是（identity mapping；仅该输出契约） | 否：当前没有 QuantStudio Tencent adapter | 否：未注册、未采样、未产生 canonical 数值 |
| BaoStock SDK `query_history_k_data_plus` | `date/open/high/low/close/volume/amount` | `frequency='d'`，`adjustflag='3'` 为不复权、`2` 为前复权（仓库 M24/adapter）；volume 和 amount 单位/precision 仍 UNKNOWN | shares/CNY 目标；无经过验证的公式 | 否（volume/amount）；OHLC scale/precision 也未完整证实 | 否 | 否 | 否 |
| Sina direct `CN_MarketData.getKLineData` | `day/open/high/low/close/volume` | 上轮返回结构和代码 field mapping 可见；直接接口 volume unit 未找到可审查的版本化供应商规格；该 QS adapter 不提供 amount | shares/CNY 目标；无 source-specific 换算依据 | 否（volume）；amount 不提供 | 否 | 否 | 否（volume/amount）；OHLC 只保留探索性同口径比较 |
| Eastmoney direct `push2his.../kline/get` | `f51` date、`f52–f55` OHLC、`f56` volume、`f57` amount；实际响应一次 HTTP 503，未取得样本 | 参数/字段位置有 QS 源码和 AKShare wrapper 代码依据；wrapper 文档将量标“手”、额标“元”，但没有独立官方 endpoint contract | volume 到股：无已证实公式；amount 到 CNY：wrapper 文档支持 identity `×1`，但 direct adapter 未绑定到该版本证据 | 部分：字段位置已知；直连接口量额单位未独立验证 | 否（direct adapter） | 否 | 否 |
| Xueqiu historical K-line | `timestamp/open/high/low/close/volume/amount`（按响应列名选取） | 只由 adapter 代码和接口响应结构预期记录；无本轮真实响应，字段单位及 basis 未验证 | shares/CNY 目标；无证据公式 | 否 | 否 | 否 | 否 |
| 本地 TDX `.day` candidate | 32-byte candidate: date uint32、OHLC uint32、amount float32、volume uint32、tail uint32（QS parser `tdx_real.py`） | 这是项目 candidate parser 的二进制布局，不是官方格式证书；价格 `/100`、量 `×1`、额 `×1` 仅为 candidate hypothesis（`tdx_local_source.py`） | Canonical 只可在逐来源、逐版本、逐标的的 FORMAT/SEMANTICS/identity evidence 经审查后，由 `tdx_research_bridge` 制备 research candidate；候选公式为价格 `/100`、volume `×1`、turnover `×1` | 否（真实文件 units/precision/basis） | 否（目前只有假设；证据登记可按精确 scope 单独证明） | 本地 source 只输出 candidate；正式 Standard 未生成 | 否，除非该 exact source version 的各项 evidence 已通过并且比较样本 basis/unit 兼容 |

### 规格解读

- 价格字段存在不等于价格单位、scale、precision 或 tick 规则已经证明。当前 `provider_quality` 使用 `CNY_PER_SHARE` 是 A 股市场约定标签；它不是六个上游分别提供的价格单位证据。
- AKShare 的公开文档明确给出三个不同源接口的输出单位，但当前 QS adapter 只用 `stock_zh_a_hist_sina`，且依赖声明没有锁定单一版本。因此这是可审查的 wrapper contract，不是已完成的 QS runtime evidence binding，也不自动给 direct Sina/Eastmoney adapter 背书。
- `stock_zh_a_hist_sina` 与 direct Sina 属同一上游；AKShare/Tencent 与直接 Tencent 若未来接入应使用新的 provider/upstream key，不能因同由 AKShare 包装而改写来源血缘。
- Eastmoney 文档中的“手”不能直接乘 100 转为股，除非适用证券类别和日期范围的 lot 规则另有证据；金额 identity 也只能在 direct endpoint 输出契约得到绑定后启用。
- 上轮 `PUBLIC_CONNECTIVITY_20261229.md` 的真实样本只证明当次 Sina/AKShare 请求可返回数据及其 OHLC 初检；它没有补足直接 Sina volume unit、长期覆盖、修订、许可或独立性证据。本轮未复制或持久化行情样本。

## Provider 能力与待核字段

| Provider / interface | 复权口径 | 历史覆盖能力（代码/文档声明 vs 实际证据） | 上游来源与独立性 | 尚未验证字段/行为 | 正式/标准持久化 |
|---|---|---|---|---|---|
| Tushare Pro `daily` | endpoint 为不复权；SDK `pro_bar` 另有 qfq/hfq helper，不能混为同一 raw endpoint | API 可按起止日分页；QS 约束每窗口≤300 calendar days；完整全历史、修订和 row availability 未验证；无 token/live sample | Tushare Pro service；与 SDK 同一服务；相对其他 provider independence 未证实 | price units/scale/precision、volume shares conversion、amount currency/precision、revision/PIT、actual complete coverage | 不允许：授权/retention 未验证 |
| AKShare `stock_zh_a_hist_sina` | `adjust=''` raw；qfq/hfq wrapper available；adjusted history may change | 日期范围参数；文档称可取指定日期间日频，且大量请求容易封 IP；QS 上轮各标的 10 行 | Sina upstream（AKShare docs/source + previous observation）；与 direct Sina not independent | QS dependency version-to-doc binding、实际每版输出契约、历史修订和完整性、许可 | 不允许正式持久化；本轮只是规格审查 |
| AKShare `stock_zh_a_hist_em` | `''` raw、qfq、hfq；官方 wrapper docs explain price adjustment | 指定日期窗口；wrapper implementation uses Eastmoney `push2his`; QS direct equivalent got one 503; no present success sample | Eastmoney endpoint group; same upstream as efinance/Eastmoney, not independent | direct f56/f57 unit binding, response completeness/rate limits and revisions, real sample | 不允许 |
| AKShare `stock_zh_a_hist_tx` | `''` raw、qfq、hfq | docs say specified date window, SDK source batches about two years per request below per-call count; no QS or Tencent live sample | Tencent endpoint as declared by AKShare; candidate independent source, not yet independently corroborated | response stability, returned rows and units across versions, range completeness, service terms/license | 不允许；candidate only |
| BaoStock | `adjustflag=3` raw; `2` front adjusted; other mapping must follow SDK docs | start/end date query and SDK result iterator; no actual rows; current single login failed with Broken pipe | BaoStock service via public SDK; independence vs others unverified | SDK current version support matrix, amount/volume units, timezone/date, page completeness, macOS runtime and permission terms | 不允许 |
| Sina direct | current QS request is raw/unadjusted endpoint; adapter bounds returned data to requested range | endpoint query uses a bounded `datalen=1970`; actual recent range succeeded for 10 rows in prior observation, not full history guarantee | Sina baseline; AKShare-Sina same upstream | direct volume unit, amount unavailable in adapter, pagination/completeness, row update/revision | 不允许 |
| Eastmoney direct | QS `fqt=0` (raw); fqt=1/2 are not used by current adapter | bounded start/end + `lmt`; 503 observation means no response shape/coverage sample | Eastmoney public endpoint; AKShare EM/efinance call same endpoint family; one upstream group | f56/f57 source unit, endpoint contract, pagination/truncation, adjustments in historical responses, revision behavior | 不允许 |
| Xueqiu | QS request sends `type='normal'`; exact returned price basis is not verified by source docs/sample | bounded lookback ≤10,000 and response count check; no credential or sample | Xueqiu endpoint name only; independence unverified | exact type semantics, units, adjustment and entitlement, pagination, coverage, stability | 不允许 |
| Local TDX `.day` | source file has no adjustment-factor field; current status `ORIGINAL_FILE_CANDIDATE; adjustment status UNKNOWN` | only files actually present in authorized local root; no historical completeness claim; file mtime is not availability | local user-provided TDX bytes; not a network data-source vote | official binary format, actual units/precision, identity and validity dates, adjustment, PIT/revision, permission | current candidate only; no Standard or persistent publication from this matrix |

## 交叉验证准入规则

当前比较器须满足：same `instrument_id`, exact trade date, same known adjustment basis, same canonical units for each compared field, and acceptable row quality. A missing or unknown quantity unit means no volume/amount comparison. A basis mismatch blocks all field comparisons for that date. Same upstream groups remain one evidence source; `lineage_summary` counts only explicitly reviewed `VERIFIED_INDEPENDENT` sources. Differences are reported as observed; no automatic correction, outlier replacement or source overwrite is allowed.

## 公开来源索引

- S1 AKShare, reviewed commit `ed6760b452e983f331167291379233f3954a6714`: [history docs](https://github.com/akfamily/akshare/blob/ed6760b452e983f331167291379233f3954a6714/docs/data/stock/stock_quote.md), [Sina source](https://github.com/akfamily/akshare/blob/ed6760b452e983f331167291379233f3954a6714/akshare/stock/quote/stock_zh_a_sina.py), [Tencent source](https://github.com/akfamily/akshare/blob/ed6760b452e983f331167291379233f3954a6714/akshare/stock/quote/stock_hist_tx.py), [Eastmoney source](https://github.com/akfamily/akshare/blob/ed6760b452e983f331167291379233f3954a6714/akshare/stock/quote/stock_hist_em.py), and [source registry](https://github.com/akfamily/akshare/blob/ed6760b452e983f331167291379233f3954a6714/scripts/registry_alternatives.json).
- S2 Tushare docs/source evidence registered in repo: `M22.TUSHARE.DAILY.DOC`, `M22.TUSHARE.API.INTRO`, `M24.TUSHARE.DAILY.DOC`; current SDK code reviewed at [waditu/tushare commit 0938569](https://github.com/waditu/tushare/blob/093856995af0811d3ebbe8c179b8febf4ae706f0/tushare/pro/data_pro.py). This GitHub source is older than the reported PyPI 1.4.30 and does not certify that wheel.
- S3 BaoStock specs/entitlement: M24 `bp`, PyPI `baostock` 0.9.4 source/wheel notes and [`SOURCE_AND_AUTHORIZATION_RESEARCH.md`](../../architecture/data-sources/M2.2/SOURCE_AND_AUTHORIZATION_RESEARCH.md). No official source artifact sufficient to prove volume/amount units or macOS compatibility was found.
- S4 QS endpoint/field mapping: [`multi_source_providers.py`](../../../backend/src/pfrt/datasets/multi_source_providers.py), [`tushare_daily.py`](../../../backend/src/pfrt/datasets/tushare_daily.py), [`tdx_real.py`](../../../backend/src/pfrt/datasets/tdx_real.py), [`tdx_local_source.py`](../../../backend/src/pfrt/datasets/tdx_local_source.py), and [`tdx_research_bridge.py`](../../../backend/src/pfrt/datasets/tdx_research_bridge.py).
- S5 Prior bounded observations: [`PUBLIC_CONNECTIVITY_20261229.md`](PUBLIC_CONNECTIVITY_20261229.md); existing authorization blockers: [`REAL_PROVIDER_PRECHECK_BLOCKED.md`](REAL_PROVIDER_PRECHECK_BLOCKED.md).
