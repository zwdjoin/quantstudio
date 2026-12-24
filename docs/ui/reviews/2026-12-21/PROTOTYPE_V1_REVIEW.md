# QuantStudio Prototype V1.0 视觉与交互复核

日期：2026-12-22

工作分支：`feature/ui-workstation-redesign`
证据：由 `node apps/web/tests/prototype_screenshots.mjs` 使用本机 Google Chrome 生成；六页各覆盖 1920×1080 / 1440×900 与深/浅主题。

## 核心页面截图

| 页面 | 运行截图（1920 深色） | 主要观察 | 状态 |
|---|---|---|---|
| Dashboard | [四种模式并列图](./comparison-dashboard.png) · [Chrome 1920 深色](./prototype-v1-dashboard-dark-1920x1080.png) | 补上顶栏品牌、日期、演示市场状态和通知入口；涨跌柱从同一 DEMO 证券目录按涨跌幅分桶，注明样本数；原有指数、任务、自选、热力和资讯模块保留。仍与原型的涨跌分布辅助控件、行情卡细节和资讯密度有差异。 | 未通过视觉验收 |
| 行情分析 | [四种模式并列图](./comparison-market-analysis.png) · [Chrome 1920 深色](./prototype-v1-market-demo-dark-1920x1080.png) | 证券自选、K 线、成交量、独立指标副图、详情摘要及底部研究记录表已实现；MACD/RSI/MA/EMA 随选择重绘，证券及周期切换会重新读取 DEMO 行情。基本面使用明确 unavailable 状态；财务/估值摘要由 DEMO Adapter 生成并带合成来源标识，没有伪装为真实披露；公告页签因 Adapter 无此数据而显示 unavailable。仍与参考图的财务字段密度和公告记录布局有差异。 | 未通过视觉验收 |
| 策略实验室 | [四种模式并列图](./comparison-strategy-lab.png) · [Chrome 1920 深色](./prototype-v1-strategy-demo-dark-1920x1080.png) | 已补信号条件卡、可调 DEMO 止损/仓位配置、收益和回撤曲线；策略/参数/模拟逻辑保留，实验历史持久化。风险输入明确标注不参与固定演示序列计算。仍缺原型中的丰富指标统计列、实验对比布局和更细的参数优化区域。 | 未通过视觉验收 |

其余同页面截图：

- Dashboard：`prototype-v1-dashboard-{dark,light}-{1920x1080,1440x900}.png`
- 行情：`prototype-v1-market-demo-{dark,light}-{1920x1080,1440x900}.png`
- 策略：`prototype-v1-strategy-demo-{dark,light}-{1920x1080,1440x900}.png`
- 研究、QC、数据中心亦保存对应四种组合；均为浏览器运行截图，不是正式原型。

## 统一工作区交互

- 导航打开工作区标签；支持切换、固定/取消固定、关闭、恢复最近关闭标签。
- 右侧属性栏显示当前证券/数据版本上下文，可收起并调整宽度；底部 Dock 可按任务/日志/结果/消息筛选并调整高度。
- 主题、标签、活动页、面板尺寸和开合状态保存至 localStorage；浏览器刷新后恢复。
- 研究、模拟策略、QC、导入动作通过统一事件进入 Dock。模拟回测记录证券上下文与演示实验 ID，QC 展示相关实验引用。

## 自动化验证

- `npm run build --prefix apps/web`：通过（包含 TypeScript 检查；Vite 输出 chunk 大于 500 kB 提示）。
- `node apps/web/tests/workspace_shell_test.mjs`：通过。
- `node apps/web/tests/data_status_component_browser_test.mjs`：通过。
- `node apps/web/tests/data_status_browser_test.mjs`：通过。
- `node apps/web/tests/prototype_screenshots.mjs`：通过；包含根高度、市场自选/详情可见、策略结果面板视口边界断言。
- 本轮最终 `git diff --check` 尚待执行；没有真实后端联调，也不将其视为原型失败或通过依据。

## 差异结论

原型图仍是唯一视觉基准。已实际目视对比运行截图并修复策略区裁切、行情三栏结构与标题样式，但上述主要结构和信息密度差异仍然显著，不能将任何核心页标记为视觉通过。下一轮继续针对 Dashboard、行情、策略各自差异逐项修复并重截图。

## 第二轮调整补记

- 运行时截图发现 WorkspaceShell 的 `main` 全局高度规则令视图高于 Dock 区域；现显式约束工作视图高度并修复行情底部研究记录条被遮挡的问题。
- 行情证券列表标题不再继承全局品牌标题的大字距和字号；列表、图表、详情三栏及研究条现在完整落在工作视口中。
- 策略收益结果内增加独立的 DEMO 回撤曲线；策略参数与结果分区受限于当前面板，仍需进一步按正式图增加信号卡和更丰富的结果分区。
- 最新四主题/分辨率截图已由截图脚本覆盖；其策略结果区尺寸断言和行情桌面两侧面板可见断言通过。


## 本轮视觉收敛记录（2026-12-22）

### Dashboard

- 结构：新增顶部品牌分层、日期、演示市场非实时状态和通知入口；保留现有搜索及工作区交互。市场涨跌柱从 12 个 DEMO 证券的涨跌幅按区间计算并注明样本数；摘要数字与小目录分布分开，避免误读为全市场完整统计。
- 差异：原型卡片密度、行情/交易状态栏和热力图比例仍未完全匹配。
- 结论：视觉验收未通过；交互与数据来源标注通过本轮浏览器流程。

### 行情分析

- 结构：拆为 K 线主图、成交量副图、指标副图三块独立 Lightweight Charts 实例；MACD histogram、RSI(14) 与 30/70 阈值线、MA/EMA 随选择更新。证券列表切换标的后图表、价格和右侧信息同步更新。分钟样本没有接入，分时按钮禁用并说明原因。
- 底部支持分时/资金/财务/公告/指标/研究记录页签。研究记录使用研究池标的；未接入业务数据明确显示 unavailable。
- 差异：右侧暂无可用财务/估值/资金流字段；公告/研究数据密度与原型仍不同。
- 结论：结构与交互显著收敛，但视觉验收未通过。

### 策略实验室

- 结构：代码、信号规则卡、回测配置三列；信号卡展示当前 DEMO 策略条件。止损和仓位参数可调整，实验历史持久化，收益和回撤曲线独立展示。风险参数明确不参与固定演示结果序列计算。
- 差异：当前只有少量策略和摘要指标；没有原型中的多列评价指标、完整实验比较和丰富策略树。
- 结论：视觉验收未通过，模拟运行能力与上下文链路保留。

### 并列评审与证据

- [Dashboard 原图与四种模式 Chrome 对照](./comparison-dashboard.png)
- [行情分析原图与四种模式 Chrome 对照](./comparison-market-analysis.png)
- [策略实验室原图与四种模式 Chrome 对照](./comparison-strategy-lab.png)
- 每张对照板按行显示正式参考图以及 1920 深色、1920 浅色、1440 深色、1440 浅色真实 Chrome 截图。源运行截图保存在同目录 `prototype-v1-*` 文件。
- 已对照真实截图进行人工视觉评审；不以截图尺寸、构建或无溢出代替视觉验收。

### Demo 财务摘要补充（2026-12-22）

行情页右侧估值/财务摘要现经统一 `mockPrototypeAdapter.getFundamentals` 读取，随证券切换变化，明确标记 `SYNTHETIC / DEMO`、来源和版本。它是界面演示数据，不是公司真实披露。公告及资金流仍无 DEMO Service 字段，保持 unavailable 状态。


## 视觉收敛复核（2026-12-22，Chrome 截图复跑）

本轮重新运行截图脚本后，逐页查看正式原型与四种真实浏览器截图。对照板按每种视口/主题一行并列正式原型和 Chrome 结果；原始截图仍单独保留。

### Dashboard 独立结论

- **结构性修复**：涨跌分布摘要现在与当前筛选范围的同一 DEMO 证券样本计算，避免此前样本柱与全市场模拟宽度摘要数值口径不一致；市场范围筛选仍可操作。
- **已检查**：品牌/状态顶栏、五张指数卡、市场分布/走势/任务三栏、自选/热力/告警三栏、资讯/速览底栏，在两种桌面分辨率中均完整呈现。
- **差异**：统一工作区额外呈现工作区标签与工作区资源导航，挤占正式图的业务内容宽度；参考图有更紧凑的顶部证券/任务状态组合、自选列、市场走势刻度和信息密度。热力与任务卡的内容行距也偏疏。
- **结论**：交互和 DEMO 数据口径通过本轮回归；视觉验收未通过。

### 行情分析独立结论

- **已检查**：证券列表、K线、成交量和独立指标子图、右侧摘要/财务、底部研究记录均有实际图表或表格；证券、周期和指标切换运行后会重绘；K线主图叠加 MA5/10/20/60 四条实际 Lightweight Charts 均线。
- **差异**：正式图左证券列表更宽，主图叠加多条移动均线，MACD 与 RSI 同时展示；当前单个指标选择器逐次显示 MA/EMA/MACD/RSI 之一；主图新增 MA5/10/20/60 叠加后，仍与原型中 MA/MA20/MA60/MA120 的图例周期不同。右侧公告/资金流信息和底部有内容的研究记录也缺少对应数据，现以 DEMO 或 unavailable 明确标示。布局相比原图将证券列表收窄并把三图竖向堆叠，信息密度不够。
- **结论**：真实 Lightweight Charts 交互与上下文联动测试通过；视觉验收未通过，下一项是多指标同时配置及图区比例。

### 策略实验室独立结论

- **结构性修复**：调整编辑区、信号卡和参数区宽度比例，降低宽屏下代码编辑区的过度占宽；保留可编辑代码、信号与风控演示输入、模拟运行、持久化历史、收益/回撤图及成交明细。
- **差异**：与参考图相比仍少分层策略树、完整参数优化区、带基准的收益图、统计指标表及独立实验/验证结果列。结果区数据字段限于 Demo Service 实际提供内容；没有计算 Sharpe、胜率等指标，避免虚构模拟结果。
- **结论**：模拟运行、风险输入交互、回撤图和实验历史流程通过；视觉验收未通过。

### 最新证据与独立状态

- Chrome 原始截图：三个核心页面均覆盖 `1920×1080 / 1440×900 × 深色/浅色`，存于本目录 `prototype-v1-*`。
- 并列对照：[`comparison-dashboard.png`](./comparison-dashboard.png)、[`comparison-market-analysis.png`](./comparison-market-analysis.png)、[`comparison-strategy-lab.png`](./comparison-strategy-lab.png)。
- 工程验证：`npm run build --prefix apps/web` 通过（Vite 仍报告 bundle 超过 500 kB）；`workspace_shell_test.mjs`、`data_status_component_browser_test.mjs`、`data_status_browser_test.mjs`、`prototype_screenshots.mjs` 通过。`git diff --check` 另行执行后记录于交付报告。
- 页面交互/DEMO 数据真实性：本轮浏览器流程通过；截图使用显式 SYNTHETIC / DEMO 适配器，不代表真实 API 联调。
- 正式视觉验收：Dashboard、行情分析、策略实验室分别均未通过；UI Prototype V1.0 尚未验收。API Integration Accepted 与 Product Accepted 仍是独立、未验证状态。


## 六工作区全局视觉回归

| 工作区 | 本轮截图观察 | 结论 |
|---|---|---|
| Dashboard | 多区块完整可见，涨跌分布口径已一致；工作区导航占宽，自选/行业/任务/资讯密度仍偏低。 | 视觉未通过 |
| 行情分析 | K线、量、指标图均可见且证券切换联动；左证券列偏窄，主图均线叠加及公告信息缺失。 | 视觉未通过 |
| 研究中心 | 筛选条件、保存/恢复、研究池及结果表操作可用；结果表容器过宽，内容聚集在中部，视觉留白大。 | 视觉待评审/未通过 |
| 策略实验室 | 编辑、信号、配置及收益/回撤区可见；分区比例本轮调整后更均衡，仍缺丰富参数优化/绩效比较。 | 视觉未通过 |
| QC 验证中心 | 任务、检查项、演示证据及关联实验可读；长证据区域占用主要版面，列表与详情比例仍需改善。 | 视觉待评审/未通过 |
| 数据中心 | 数据集、CSV 预览和 DEMO 导入入口清楚；窄数据集列与宽预览区域在暂无文件时留白明显。 | 视觉待评审/未通过 |

六个页面已重生成两分辨率、深浅主题的真实 Chrome 截图，脚本检查根页面无垂直溢出；脚本视口/溢出检查只证明布局边界，不代表视觉验收。当前没有足够逐页设计基准来宣告研究/QC/数据视觉通过。

## Prototype V1.0 总体结论

- 工作区交互、DEMO Service 流程和核心浏览器回归处于可演示状态。
- Dashboard、行情、策略与正式原型逐区对照后仍存在明显结构/信息密度差异，均未达到正式视觉验收。
- 研究、QC、数据中心已做全局浏览器截图检查，但没有对应的正式高保真原图；本轮仅记录布局观察，不宣称视觉验收通过。
- 因核心页面视觉门槛未满足，**UI Prototype V1.0 暂不 Accepted**；API Integration Accepted 和 Product Accepted 仍为独立未验证状态。

## 本轮结构整改追加

Dashboard 改为跨行任务栏：指数条和市场分布/走势占中央列，研究任务跨越两行；自选/热力/告警和资讯分别独占后续整行。一级导航收窄，涨跌摘要移到柱形右侧并修正红涨绿跌柱色。行情调整证券/图表/摘要列比例及成交量/指标高度，研究记录提升为 160px；策略目录新增可展开集合层级，编辑/结果区改为约 57/43，并修复元数据输入宽度。

构建、workspace_shell_test、DataStatus 七态测试、DEMO 跨页面浏览器回归、24 张真实 Chrome 截图和 git diff --check 均通过。现有 comparison 板尚未同步本轮截图，因此不可作为本轮最新视觉评审证据。尚未完成三页四种模式逐区域目视复核，不标记 Accepted；研究/QC/数据布局优化和多指标同时子图仍未完成。

## 最新对照板复核与次级工作区整改

本轮已用最新 Chrome 截图重新生成三张正式对照板，工具保存在 `../tools/compare.py`，原始设计图未改动。逐区观察 Dashboard：跨行任务栏已恢复，但品牌尺寸、自选字段密度、走势细节仍偏离；行情：证券/主图/成交量/指标/摘要/研究记录均可见，但少同时显示的 RSI、副图曲线及完整信息字段；策略目录目前仅单层可折叠集合，分类层级、绩效比较仍未完整还原。三页视觉均未通过，不能因结构出现就标记 Accepted。

研究结果区确认受到全局 main 三列 grid 污染，已显式改为纵向结果标题与满宽紧凑表；数据预览主区域同样隔离旧 main grid，改为导入向导和可滚动预览纵向布局；QC 原始证据改为有高度边界的滚动区，防止长 JSON 占据整页。复用现有业务及 DEMO 数据，未补造指标。

工程与交互：build、workspace_shell_test、data_status_component_browser_test、data_status_browser_test（包含跨页业务链）、prototype_screenshots 和 diff 检查通过；Vite 大 chunk 提示仍在。24 张 Chrome 截图及三张对照板已更新。次级工作区修改后尚缺逐张人工视觉复核；六页整体视觉验收未完成，Prototype V1.0 仍未 Accepted。

## 六页最终复核检查点（本轮）

已查看三张正式对照板和研究/QC/数据/策略四模式汇总图，涵盖24张Chrome截图。发现研究1920深色和数据1920深色首张截图发生异步加载竞态，修复截图脚本为等待筛选结果12条及数据集名称，重新生成24张截图及三张对照板。修复浅色导航、策略/QC选中项及QC证据文字对比度；修改文件为 style.css、prototype_screenshots.mjs。修复后QC浅色1440截图已目视检查，证据文字清晰，选中记录可读。

| 页面/区域 | 依据与实际差异 | 当前结论与证据 |
|---|---|---|
| Dashboard品牌/内容 | dashboard.png：品牌偏小，自选字段少、走势层次不足 | 未Accepted；comparison-dashboard.png四模式 |
| 行情多图/摘要 | market-analysis.png：缺同时显示RSI，摘要字段及研究记录密度不足 | 未Accepted；comparison-market-analysis.png四模式 |
| 策略树/绩效 | strategy-lab.png：仅单集合层级，缺分类与绩效比较布局 | 未Accepted；comparison-strategy-lab.png四模式 |
| 研究加载/结果 | 统一规范要求同场景可比较，原首张数据未加载；已修复等待条件 | 截图竞态已修复；prototype-v1-research-demo-*；整体未冻结 |
| QC浅色证据/选中行 | 统一规范要求清晰可读；旧文字过浅，已设置前景色并目视检查1440浅色 | 对比度缺陷已修复；prototype-v1-qc-demo-light-1440x900.png；整体未冻结 |
| 数据加载/预览 | 统一规范要求数据版本和列表稳定；首张列表未加载，已修复等待条件 | 截图竞态已修复；prototype-v1-data-demo-*；整体未冻结 |

本轮 build、workspace_shell_test、DataStatus七态、跨页DEMO浏览器测试、六页截图脚本及git diff --check通过。Vite大chunk提示保留。核心结构缺陷仍开放，六页最终视觉验收未闭环，没有冻结或标为Accepted；API/Product验收未进行。

## 核心结构整改最新增量

行情新增第四个实际 Lightweight Charts RSI(14)子图，与K线、成交量和可切换指标并列存在；四图时间范围联动，证券/周期变化重建对应序列。1440深色运行截图目视确认四图完整可见，研究记录保留。策略目录新增趋势/反转/低波动分类层级，实验绩效表仅引用现有历史的收益和最大回撤，点击历史实验可切换结果。Dashboard缩小网格间距并令研究任务和热力内容填充区域；保留筛选口径。

修改：PrototypeMarketView.tsx、PrototypeStrategyView.tsx、style.css、data_status_browser_test.mjs。build、workspace_shell_test、DataStatus七态、DEMO跨页测试、六页截图测试及diff检查通过；24截图和3对照板更新。核心页仍未Accepted：Dashboard品牌/字段密度、行情右侧及研究记录内容、策略编辑器与完整绩效布局仍偏离正式图；本轮未冻结视觉基线。四图时间范围联动代码已实现，鼠标缩放同步尚缺专门自动化断言，不宣称完整图表联动验收。

## 四图真实鼠标专项验证

新增 market_chart_interaction_test.mjs：真实Chrome在1440视口对K线执行mouse.wheel和按下拖动，断言时间跨度确实改变、四图可见逻辑范围误差小于0.1；调整为1920后断言图表宽度实际增加。专项测试通过。新增跨图光标传播逻辑，目前仅价格/成交量/RSI支持目标定位，可切换指标图没有目标series绑定，四图十字光标同步仍未完成，未标记专项整体验收通过。MA参数编辑、面板拖动后的联动、RSI切换数据数值专项断言仍待完成。构建通过，Vite保留大chunk提示。本轮未更改Dashboard和策略布局；两页视觉仍未Accepted，不宣称最终收敛完成。

## 图表专项续验

补齐可切换指标的series绑定，指标切换重建后重新绑定光标同步。增加可操作MA周期输入，首条叠加均线使用该周期；原固定MA5图例尚未动态改名，属于待修显示问题。真实Chrome测试在切换EMA后移动鼠标并核对四图传播的时间，修改MA周期输入，打开属性栏改变宽度并打开Dock，验证图表实际宽度/高度缩小；轮缩、拖动、时间范围同步和1440到1920Resize继续通过。该光标断言证明事件时间传播，不等同逐图绘制像素验收；MA曲线数值、RSI证券/周期变化后的数值独立验算仍未完成。

构建、四原型浏览器脚本、图表专项及六页截图通过，三对照板更新；diff检查通过。未运行依赖真实后台的历史HTTP测试，不能称所有仓库浏览器测试通过。本轮没有修改Dashboard/策略视觉，二者仍未Accepted；行情整体也未冻结。后续需修复动态MA图例并完成数值专项，再继续两页视觉收尾。

## MA / RSI 数据专项闭环

修复动态MA图例与主图无障碍名称，首条均线随输入周期计算。新增 market_indicator_data_test.mjs，通过DOM诊断属性读取Lightweight Charts series.data()实际接收的数据，而非fixture或输入状态；在Chrome修改MA为8，独立平均最后8根实际蜡烛收盘验证末值。切换证券300750及周K，分别断言RSI实际序列变化，再独立累计末14个涨跌验算RSI末值。以上专项通过；诊断属性只用于自动化观察，不影响Service契约。

build、五个已有原型浏览器脚本、新MA/RSI专项、六页截图与diff通过，三对照板已同步。Dashboard与策略本轮没有视觉修改，仍未完成用户要求的视觉收尾；行情视觉比例/摘要差异仍未关闭。未冻结任何页面视觉基线，未提交/合并。

## Dashboard / 策略实际视觉修改

本轮替换文字块品牌为四根实际柱形标记并提高品牌字号；Dashboard自选增加Service已有的涨跌额和行业列，保留移除操作，不补造成交/换手字段。策略编辑器新增与代码行数一致的行号栏，目录宽度调整为230px（1440下200px），结果区占比提高为46%，收益/回撤分配为明确网格。修改main.tsx、DashboardView.tsx、PrototypeStrategyView.tsx、style.css。原金融及DEMO Service不变。

构建、workspace_shell_test、DataStatus组件、DEMO跨页、图表鼠标专项、MA/RSI数值专项、六页截图及diff通过。24截图与三对照板同步。实际查看Dashboard及策略1440深色截图，品牌、自选新增字段、编辑器行号和结果分区已落地；其余主题/视口本轮未逐张人工复评，不能宣称正式视觉通过。Dashboard走势与市场字段密度、策略丰富结果及配置仍与原图不同。行情本轮未改交互。三页继续未Accepted，六页总体验收未完成。

追加实际截图缺陷：策略1440深色收益SVG撑高导致回撤不在可见区，已限制结果网格及SVG高度，绩效明细改内部滚动。修复后重跑build、DEMO跨页和截图脚本，更新对照板；尚未完成修复后四模式逐张视觉复评，禁止按此前观察宣称无裁切。

## 正式视觉复核结果：六页四模式

本轮先从最后修复后24张截图建立 final-review-{页面}.png 四模式汇总，逐一目视查看；汇总标明每张源截图mtime。源图均来自收益SVG高度修复后，研究结果12条、数据集2项均已加载，策略有已完成演示实验，QC有3通过1演示失败。随后重新执行完整原型回归并刷新截图/对照板。

| 工作区 | 功能交互 | 工程 | 视觉结论 | 当前缺陷分级 |
|---|---|---|---|---|
| Dashboard | 已覆盖搜索/自选/筛选 | 通过 | 未Accepted | 重要：1440自选末行被内容区截住；市场走势/信息密度与正式图差异；非阻塞：图标细节 |
| 行情 | 鼠标及MA/RSI专项通过 | 通过 | 未Accepted | 重要：证券摘要及研究记录信息密度与原图差异；非阻塞：图例色细节 |
| 策略 | 模拟运行/实验比较入口通过 | 通过 | 未Accepted | 重要：1440风险/参数下部需内部滚动，正式图关键参数首屏比例仍有差异；收益/回撤修复后四模式均可见 |
| 研究 | 筛选/保存/恢复/研究池通过 | 通过 | 当前正常列表场景视觉通过，未冻结全页面 | 无阻塞布局缺陷；完整空/错误场景视觉证据未齐 |
| QC | 模拟检查/失败证据通过 | 通过 | 当前结果场景视觉通过，未冻结全页面 | 无阻塞布局缺陷；长内容可内部滚动，空/错误视觉场景待补 |
| 数据 | 本机预览/模拟导入通过 | 通过 | 当前数据列表/预览场景视觉通过，未冻结全页面 | 非阻塞：小样本预览下方留白；导入中/失败视觉场景证据未齐 |

本表仅对已查看的场景作结论，研究/QC/数据不因没有正式PNG而自动失败，但现有四截图不足以冻结完整页面。三核心页仍有重要差异，因此UI Prototype V1.0最终验收未通过。没有将构建和截图成功认定为视觉通过。缺陷继续开放；本轮仅完成复核和回归，没有修复表内剩余重要差异。未提交/合并，保留既有改动。

## 定点整改与实际Chrome证据

Dashboard自选新增独立watch-table-scroll容器，表头固定，元数据置于滚动区外。visual_target_test.mjs在1440实际将末行滚入视口，核对整行边界均在容器内，保存dashboard-last-row-1440.png并目视查看：迈瑞医疗末行和移除操作可完整访问。此阻塞缺陷关闭。

策略1440编辑/结果比例改为61/39，压缩信号卡和配置控件间距；Chrome专项确认仓位上限输入在信号面板首屏范围内，截图实际查看收益与回撤仍完整。该风险输入首屏缺陷关闭。行情仅重排既有摘要字段间距、研究表行高及容器，未改四图计算/同步。

build、原5浏览器脚本、MA/RSI专项及新增visual_target_test通过；截图/对照板重生成，diff通过。研究/QC/数据loading、empty、error、success、长内容完整状态截图仍未补齐，DataStatus七态组件测试不能替代页面状态验收。核心页已关闭上述定点缺陷，整体原型密度差异和四主题逐张复评尚未全部关闭，仍未Accepted。未提交/合并，既有research_workbench_http_test修改保留。

## 最终冲刺回归（2026-12-23，未提交工作树）

构建、workspace_shell、data_status_component、data_status_browser、market_chart_interaction、market_indicator_data、visual_target 六项浏览器脚本全部通过。prototype_screenshots 重生成六工作区四模式24张截图；diff检查通过。Vite主包557.71kB提示保留。

|工作区|功能|工程|视觉|状态覆盖|
|---|---|---|---|---|
|Dashboard|导航、搜索、1440末行滚动通过|通过|最新1440深色目视，其余待逐张复评|正常场景|
|行情|四图、MA/RSI数值通过|通过|最新四模式待逐张复评|正常场景|
|策略|执行、历史、参数可见通过|通过|最新四模式待逐张复评|正常场景|
|研究|筛选、保存、池及联动通过|通过|正常场景历史结论保留|页面Loading/Empty/Error/长内容待补|
|QC|验证与实验关联通过|通过|正常场景历史结论保留|页面Loading/Empty/Error/长内容待补|
|数据中心|预览和模拟导入通过|通过|正常场景历史结论保留|页面Loading/Empty/Error/长内容待补|

DataStatus七状态组件测试不能代替页面状态证据。当前不能标记UI Prototype V1.0 Accepted或冻结基线。没有提交或合并。

## 状态验收冲刺追加

核查发现三个次级页面的异步运行失败原先没有页面级捕获；本轮为研究筛选、QC模拟请求、数据模拟导入增加catch及DataStatus错误/重试入口，研究运行中增加loading。新增prototype_error_state_test，通过浏览器动态访问同一DEMO Adapter进行明确的合成拒绝注入，验证真实页面错误UI和两主题截图；不是实际后端失败验收。初始加载失败、完整empty/loading/长内容场景仍未全部覆盖，不能据此冻结页面。

构建、六个交互/组件/图表/可见性脚本及六页截图通过，三对照板已更新；Vite大chunk警告仍存在。研究、QC、数据错误态截图保存为state-*-error-{dark,light}.png。

| 页面 | 功能 | 工程 | 视觉 | 状态覆盖 |
|---|---|---|---|---|
| Dashboard | 当前原型链通过 | 通过 | 核心差异待最终复评 | 部分 |
| 行情 | 图表/MA/RSI通过 | 通过 | 摘要密度待最终复评 | 部分 |
| 策略 | 模拟运行及可见性通过 | 通过 | 当前收益回撤可见，未冻结 | 部分 |
| 研究 | 筛选链通过 | 通过 | 正常场景已复核 | 新增错误态，未全覆盖 |
| QC | 演示检查链通过 | 通过 | 正常场景已复核 | 新增错误态，未全覆盖 |
| 数据 | 演示导入链通过 | 通过 | 正常场景已复核 | 新增错误态，未全覆盖 |

UI Prototype V1.0仍未Accepted；本轮未声称完成未执行的状态和视觉复评。未提交/合并。

## 初始失败/重试续验

新增useInitialDemoLoad，为研究初始化读取和数据集初始化读取提供loading/error/重试及单请求锁。initial_retry_test在真实Chrome注入首请求失败，恢复原Adapter并连续点击重试三次，验证恢复数据且总调用数为2，研究和数据均通过。QC没有初始读取接口，仅按操作启动模拟验证；不能将运行验证当初始读请求，也未为验收虚造接口，QC初始失败用例保持Pending，待确定列表读取契约。

本轮build、页面错误态测试、跨页DEMO、截图脚本、初始重试测试及diff通过；没有重跑全部其他脚本，不宣称本提交状态全套回归通过。完整empty/long-content/theme组合及跨页污染测试尚未补齐，核心页四模式本轮未目视复评。六页最终状态均Pending；正常场景历史观察保持，UI Prototype V1.0未Accepted。未提交/合并。

## 状态矩阵与最新视觉复评（2026-12-23）

本轮增加 `apps/web/tests/workspace_state_matrix_test.mjs`。测试通过注入同一页面使用的确定性合成 Adapter 控制加载延迟、空结果、失败、恢复和长列表；没有新增后端端点。研究初始读取延迟期间验证 Loading，正常读取为 Success，筛选无结果显示 DataStatus Empty，显式拒绝显示 Error，重试恢复正常；160 行结果在 1440×900 / 1920×1080 内部滚动，表头 `th` 使用 sticky，运行按钮仍可访问。QC 现有契约没有初始列表读取，故 Initial loading failure/retry = **N/A（无初始读取操作）**；其初始空记录、验证进行中、结果成功、请求失败、重试成功及80项证据长内容滚动均由 Adapter/真实操作驱动。数据集首次读取 Loading/Success/Empty、初始 Error/Retry 在既有 `initial_retry_test.mjs` 中失败恢复并防三连点重复请求；导入操作 Error/Retry success，以及100数据集长列表滚动得到验证。上述矩阵覆盖深浅主题和1440×900、1920×1080；主题覆盖确认页面仍渲染且状态不丢失，并非独立色差或 WCAG 对比度测量。

导航隔离专项通过：研究错误切换至 QC 不继承；导入错误切换至 Dashboard 不显示；Dashboard 选择贵州茅台后打开行情，证券标题上下文一致。完整 DEMO 流程脚本另验证研究/策略/QC/数据的常规任务链。没有断言“研究配置、所有策略运行历史和 QC 记录在所有标签/刷新/关闭重开组合下均无交叉污染”；此扩展覆盖仍是 Pending。

工程执行结果（本轮实际运行）：

- `npm run build --prefix apps/web`：通过（包含 TypeScript）；Vite 仍提示主 JS bundle 559.11 kB 超过 500 kB 建议值。
- 通过：`workspace_shell_test.mjs`、`data_status_component_browser_test.mjs`（七态）、`initial_retry_test.mjs`、`prototype_error_state_test.mjs`、`workspace_state_matrix_test.mjs`、`data_status_browser_test.mjs`、`market_chart_interaction_test.mjs`、`market_indicator_data_test.mjs`、`visual_target_test.mjs`、`prototype_screenshots.mjs`、`preview_browser_test.mjs`。
- `preview_browser_test.mjs` 根据实际导航增加“数据中心 → API 集成页面”入口步骤后通过；只修正测试导航，没有放宽文件字节、哈希、合成许可或图表断言。
- `import_http_browser_test.mjs`：系统默认 Python 3.9.6 无法导入使用 `str | None` 的后端模块；指定现有 Python 3.11 后，测试等待初始 `/api/v1/bars` 30 秒超时。该旧原生/API 工作流目前与默认 DEMO 原型入口不一致，保持 Pending；脚本未改写。
- `research_workbench_http_test.mjs`：指定 Python 3.11 启动测试后端，但 Python ResearchClient 查询收到 HTTP 401 `AUTH_REQUIRED`，在进入浏览器交互前失败；原因未查明，保持 Pending。其既有未提交内容保留。
- `git diff --check`：通过。

真实 Chrome 重拍 24 张正常场景图，文件名 `prototype-v1-{dashboard,market-demo,research-demo,strategy-demo,qc-demo,data-demo}-{dark,light}-{1920x1080,1440x900}.png`，尺寸均核对正确；三个核心对照板已由最新四模式源图重建。逐板目视复核结论：

| 核心页面 | 逐区域复核结论 | 视觉状态 |
|---|---|---|
| Dashboard | 自选末行可在内部滚动完整访问；筛选分布有数值和样本展示。但顶栏/导航与正式原型占比不同，Shell 增加额外工具和标签层，1440 下内容层级密集，分布图和中央网格仍不符合参考图的尺寸关系。 | Pending；存在重要差异 |
| 行情分析 | 价格、成交量、MACD、RSI 四个真实 Lightweight Charts 子图工作；MA/RSI 实序列专项通过，右侧摘要和底部研究记录可见。外层 Shell 多出标签/工具带，左证券栏、图表区域和右侧信息栏比例与基准图仍显著不同；底部记录密度低于原型。 | Pending；存在重要差异 |
| 策略实验室 | 三级策略树、参数、信号、收益/回撤及历史表均可见；1440 参数输入和收益/回撤专项通过。外层 Shell 额外占高，编辑/信号/配置的横向切分与正式原型不同，收益/比较历史区的密度和分配仍不一致。 | Pending；存在重要差异 |

因此没有冻结任何核心页面，也不形成 Prototype V1.0 Accepted 结论。

| 工作区 | 功能验收 | 工程验收 | 正常视觉 | 异常状态覆盖 | 总状态 |
|---|---|---|---|---|---|
| Dashboard | DEMO 搜索/跳转、自选、分布和导航测试 Passed | 原型相关通过；历史 Import/Research HTTP 未通过，且不是该页 API 集成测试 | 四模式已目视，重要结构差异 | 正常场景/主题有证据；Dashboard 自身 loading/error 与空状态专项 Pending | Pending |
| 行情 | 证券/周期、滚轮、拖动、四图范围/十字线、MA/RSI真实序列 Passed | 浏览器专项及构建 Passed | 四模式已目视，比例差异 | 指标与行情数据状态以 DEMO 正常场景为主；失败/空场景 Pending | Pending |
| 研究 | 筛选成功/空、错误重试、保存/研究池及导航 Passed | 状态矩阵/原型回归 Passed；旧 HTTP 研究服务测试失败 | 现有页面场景已截图；本轮未宣称全页面视觉通过 | Loading/Success/Empty/Error/Retry/Long、深浅和两尺寸 Passed | Pending |
| 策略 | DEMO运行、结果、比较/历史路径及上下文回归 Passed | 构建/原型回归 Passed | 核心四模式已目视，结构比例差异 | 常规 DEMO 运行；Adapter失败/空/长内容全矩阵 Pending | Pending |
| QC | 空记录、运行、失败、重试、结果/证据 Passed | 状态矩阵 Passed；无初始读接口 | 正常运行截图已产出，未完成独立冻结评审 | Loading/Empty/Success/Error/Retry/Long、主题/尺寸 Passed；初始读取 N/A | Pending |
| 数据中心 | 初始数据读取/导入预览/失败重试 Passed | 状态矩阵 Passed；历史 HTTP Import 脚本旧入口等待 bars 超时 | 正常截图已产出，未完成独立冻结评审 | Loading/Success/Empty/Error/Retry/Long、主题/尺寸 Passed | Pending |

以上 PASS 仅指列出的确定性合成原型测试，不是 API Integration Accepted。全局回归没有全绿，故工程总验收仍 Pending。API Integration Accepted 与 Product Accepted 均未声称通过。

## 统一壳层几何与 HTTP 浏览器回归复核（2026-12-23）

### 正式原型几何基线

三张正式 PNG 均为 1672×941。本轮在原始像素图上复测关键边界，几何值取近似像素（边框抗锯齿会造成约 1–2 px 差异）：

| 页面 | 品牌/顶栏 | 左侧导航 | 页面标签/工具带 | 主体边界 | 右侧属性/详情 | 底部 Dock/状态栏 |
|---|---:|---:|---:|---|---:|---:|
| Dashboard | 约 60 px（6.38%） | 约 194 px（11.6%） | 约 42 px（4.46%） | x≈194、y≈102 至底栏上沿 | 原型右侧任务栏约 303 px（18.1%，业务区） | 状态栏约 36 px（3.8%）；无独立可调 Dock |
| 行情分析 | 约 46 px（4.89%） | 主导航约 126 px（7.54%）；证券列表另约 274 px（16.4%） | 顶部行情操作带约 58 px | 中央行情图约 934 px（55.9%）；证券列表/图/详情三栏 | 证券信息约 331 px（19.8%） | 研究表约 200 px（21.3%） |
| 策略实验室 | 约 46 px（4.89%） | 主导航约 154 px（9.2%）；策略目录另约 239 px（14.3%） | 策略工作区标题/参数带约 45 px | 编辑器、信号、配置上区；结果分析下区 | 回测配置约 394 px（23.6%） | 结果区约 420 px（44.6%） |

### 当前统一 Shell 实测

新增 `apps/web/tests/shell_geometry_test.mjs` 以真实 Chrome 在 1440×900、1672×941、1920×1080 读取实际 DOM `getBoundingClientRect()`。三种视口均通过：品牌顶栏 60 px；一级导航为 `clamp(166px, 11.6vw, 220px)`；统一标签带 34 px；全宽底部状态栏 38 px；默认右属性栏 210 px；展开 Dock 最小 100 px 且位于状态栏上方。Dashboard 自身的页面子标签带 42 px，保留既有页面交互。尺寸证据不是截图比例推断。

这组参数建立了页面间一致的通用 Shell 基线，但原型本身并没有一致的导航结构：行情与策略原图使用较矮的横向业务导航和更窄左 rail，而 Dashboard 原图有约 194 px 左导航。因此统一 Shell 仍与行情/策略参考图存在重要结构差异；34 px 通用标签带、60 px 顶栏和右属性栏也增加了原型没有的垂直/水平占用。此轮没有删去已授权的多标签/属性栏/Dock，也没有以改原型为方式消除差异。三核心页视觉继续 Pending，不冻结。

### HTTP 浏览器测试根因及修复

- **导入 HTTP 测试**：旧测试默认打开独立 DEMO Dashboard，却等待 `/api/v1/bars`。检查当前 UI 路由和请求触发条件后确认，bars 是既有“API 集成工作区 → 行情”页面进入并配对证券时触发的，不是 Dashboard 初始化请求。测试现在显式导航到该现有 API 工作区/行情页后验证真实请求；没有在 UI 新增无业务依据的请求或伪造 bars。测试还发现历史数据版本选择与正在完成的 bootstrap `connect()` 竞争：连接响应可能覆盖用户刚选的版本。修复为连接重试先清 `ready` 并展示连接中，版本选择在 ready 前禁用；测试等真实连接完成后才选版本。
- **研究 HTTP 测试 401**：复现时 8785 端口仍有前一条失败导入测试遗留的合成服务进程。旧测试以“端口可连”当作自己的服务启动完成，实际向另一测试实例及其 token 发请求，得到 `401 AUTH_REQUIRED`；不是关闭认证可修复的问题。测试启动态改为确保独立 `work/` 目录存在，并修正退出逻辑：即使 npm 父进程先退出，也继续终止其测试进程组，避免服务串扰。对真实认证要求未作任何放宽。
- 两条 HTTP 浏览器测试均在指定现有 Python 3.11 与本机 Chrome 后通过；默认 Python 3.9.6 对现有后端 `str | None` 类型语法不兼容，因此该验证明确使用 Python 3.11。测试用临时合成服务，不代表真实生产 API 联调或 API Integration Accepted。

### 本轮回归和视觉结论

构建 `npm run build --prefix apps/web` 通过（Vite 提示主 bundle 约 560 kB 高于 500 kB 建议阈值）。通过：`workspace_shell_test.mjs`、`shell_geometry_test.mjs`、`data_status_component_browser_test.mjs`、`initial_retry_test.mjs`、`prototype_error_state_test.mjs`、`workspace_state_matrix_test.mjs`、`data_status_browser_test.mjs`、`market_chart_interaction_test.mjs`、`market_indicator_data_test.mjs`、`visual_target_test.mjs`、`prototype_screenshots.mjs`、`preview_browser_test.mjs`、`import_http_browser_test.mjs`（Python 3.11）、`research_workbench_http_test.mjs`（Python 3.11）；`git diff --check` 通过。三张对照板用最新截图重生成并实际查看。

最新真实截图中 Dashboard、行情、策略均保留显著 Shell/原型结构和内容区域比例差异；未把统一尺寸测试或截图生成成功当视觉验收。研究、QC、数据中心状态矩阵证据仍按上一节范围有效。Dashboard、行情、策略视觉 Pending；六工作区 Prototype V1.0 总验收 Pending；API Integration 与 Product 验收未声称通过。

## 页面级几何配置复评（2026-12-23，最新 Chrome 对照）

在保留 WorkspaceShell 及其标签、固定/关闭/恢复、属性栏宽度调整和 Dock 控件的前提下，新增 `apps/web/src/workspace/layouts.ts` 页面布局配置，并由 App 按当前工作区应用。配置包含导航样式/宽度、主体网格标识、属性栏模式/默认宽度/默认显隐、Dock 默认开合/可见性和响应式阈值。工作区偏好仍使用原有 localStorage 权威值；页面 preset 只提供首次默认值，不覆盖用户保存的打开状态或尺寸。

| 页面 | 本轮布局配置及实测 | 复评结论 |
|---|---|---|
| Dashboard | 竖向业务导航；1440/1920 按公共 clamp 基线（166/220 px）；dashboard-reference-grid；属性栏 210 px 参与布局；Dock 默认收起。原有自选内部滚动和信息网格保留。 | 导航方向和密度接近原图，Shell 额外标签/全局控制带仍抬高内容起点；卡片分布与原型边界仍有差异。视觉 Pending。 |
| 行情分析 | 一级业务导航改为全宽 34 px 横栏；market-three-column；证券列表/图/摘要按约 18/61/21 分区，并设最小宽度；1440/1500 CSS 断点重新分配最小列宽；210 px 属性栏保持 inline，实测开启后主视图区变窄且四图 Resize 专项仍通过；Dock 默认收起。 | 一级导航形式已向原图收敛，证券列表/中央图/摘要更接近目标比例。仍有品牌顶栏和 WorkspaceShell 标签带叠加、市场控制区高度及底部研究区密度差异；视觉 Pending。 |
| 策略实验室 | 一级业务导航改为全宽 34 px 横栏；strategy-ide-grid；策略目录使用 `clamp(205px, 14.3vw, 239px)`；工作区编辑/信号/配置按最小宽度和弹性比例分配，1500 px 以下采用 330/190/240 px 最小列；属性栏 210 px inline；Dock 默认收起。 | 原型顶部横向导航、策略目录宽度及 IDE 主区形态更接近；仍比原图多品牌顶栏/标签带，编辑器/信号/参数及结果区垂直分配和实验历史密度有差异；视觉 Pending。 |

完成属性栏的真实参与布局验证后保留了 inline 模式：首次改成 overlay 时，`market_chart_interaction_test.mjs` 失败，明确证明 Resize 联动被破坏；已回退 overlay 并重跑滚轮、拖动、四图范围同步、跨图光标和属性栏/Dock Resize 专项，均通过。未以“腾出空间”为由牺牲图表行为。

最新四模式（1920×1080 / 1440×900、深/浅）真实 Chrome 截图已重生成，三张 `comparison-*.png` 已更新并目视复核。布局变更是有实际可见差异的结构修改，但没有足够证据将任何核心页提升为 Accepted；没有改动正式设计 PNG，也没有冻结视觉基线。

最终代码状态回归：`npm run build --prefix apps/web`、`workspace_shell_test.mjs`、`shell_geometry_test.mjs`、DataStatus 七态、初始 retry、错误态、状态矩阵、DEMO 功能链、图表交互、MA/RSI、Dashboard 可见性、preview、截图测试、导入 HTTP、研究 HTTP 全部通过；最新代码后再次运行 build、Shell/几何、图表/MA-RSI、截图和 `git diff --check` 通过。HTTP 两项使用 Chrome 及 Python 3.11 的合成服务环境；不是生产 API 验收。Vite 主 bundle 约 561 kB，仍有 >500 kB warning。

### 当前三核心页状态

- Dashboard：功能/交互与本轮布局回归 Passed；四主题真实截图已逐区复核；正式原型结构差异仍在，视觉 Pending。
- 行情分析：证券切换、周期、MA/RSI、四图同步和 panel Resize Passed；四主题截图已逐区复核；剩余 Shell/空间比例差异，视觉 Pending。
- 策略实验室：三级目录、模拟运行/结果、参数和历史交互保持；四主题截图已逐区复核；Shell 与结果区比例差异，视觉 Pending。
- 因核心页仍 Pending，Prototype V1.0 不 Accepted；保留全部现有未提交文件，不提交、不合并。

## 品牌、标签带及主体比例最终复评（2026-12-23）

### 品牌顶栏实测与对照

三张参考图中 Dashboard 顶栏约 60 px，行情/策略约 46 px；原型的品牌图形分别约 32–40 px，品牌字标宽约 140–165 px。Dashboard 搜索约 536 px；行情有独立较窄证券搜索控件；策略没有同样的全局搜索占位。当前统一品牌顶栏在三页保持 60 px、品牌 mark 40×36 px（x=18,y=12），品牌字标 x=70，在 1440 下宽 160 px、1920 下 185 px；实际 Chrome 下全局搜索宽度为 Dashboard 520 px、行情 320 px、策略 300 px。右侧主题/通知/保存/DEMO 控件仍按统一 Shell 显示。

结论：Logo 高度、深色底、文字层次与 Dashboard 接近，页面级搜索宽度已收敛；行情/策略仍比各自 46 px 参考顶栏高 14 px，且额外全局操作项及搜索位置不同。保留 60 px 是既有统一几何基线要求；此项有明确差异记录，不能判为完全匹配。

### 标签带

Dashboard：全局 Shell 标签带从 y=60 开始，高 34 px；其后原型式 Dashboard 子标签仍保留 42 px，因此主体从 y=136 开始，正式 Dashboard 原图业务页标签后主体约 y=102，当前多占一行 34 px。

行情/策略：横向一级导航在 y=60–94，高 34 px；WorkspaceShell 标签带在 y=94–128，高 34 px。标签活动态有蓝色下边线、深浅主题均可见，关闭/固定/恢复控件保留；但正式行情图没有同样 Shell 标签带，策略原型工作标签约 42 px，当前 34 px 且其上多一条一级 nav row。

1440 下标签和控制区仍会挤压主图/编辑器首屏；没有隐藏或删除标签能力。继续记录为视觉差异，不判 Accepted。

### 页面主体 DOM 边界与真实比例

真实 Chrome DOM（最后一次变更后）：

| 页面/视口 | 主体区域边界或列宽 | 侧栏与底部 |
|---|---|---|
| Dashboard 1440×900 | dashboard grid x=167,y=136,w=1273,h=675；主网格右研究任务列最小 245 px | 左 nav 167 px；全宽 status y=862,h=38；属性栏默认关闭，可打开 210 px |
| Dashboard 1920×1080 | grid x=220,y=136,w=1700,h=855 | 左 nav 220 px；status y=1042,h=38 |
| 行情 1440×900 | market grid x=6,y=187,w=1428,h=489；列 253/858/295 px（证券列表/图表/详情） | 横向 nav 34 px；shell 标签 34 px；status y=862,h=38；210 px property inline，打开时图表同步 resize；Dock 默认关闭 |
| 行情 1920×1080 | grid x=6,y=187,w=1908,h=669；列 336/1145/406 px | 同上；真实 K线、成交量、MACD、RSI 子图在缩放和 resize 后联动 |
| 策略 1440×900 | strategy grid x≈6,y≈187,w≈1428,h≈644；目录 clamp 205–239 px；编辑/信号/参数各自成列 | 当前配置下 workarea 实测约 530/275/381 px；属性栏可开且 resize；Dock 默认关闭 |
| 策略 1920×1080 | strategy grid x≈6,y≈187,w≈1908,h≈824 | workarea 实测约 745/372/516 px；收益/回撤结果区保持完整 |

行情证券信息与周期/指标控制已合并为一行，图表网格起点由上一轮的 y=227 前移到 y=187。策略已压缩页内外边距和页头，使编辑区整体前移约 11 px。Dashboard 保持参考 grid、右研究任务栏及自选滚动。属性栏始终为 inline：开启时明确减少主体宽度，符合原有 Resize 交互。

### 最新视觉结论（逐板复核）

三张正式对照板为 `comparison-dashboard.png`、`comparison-market-analysis.png`、`comparison-strategy-lab.png`，右列包含真实 Chrome 最新四种视口/主题。Dashboard 网格和导航方向仍最接近参考，但多出 Shell 标签行；行情横向导航、三栏比例和压缩后的统一行情信息工具行更接近，仍多出品牌全局操作/标签两带，主图区 y 187 对原图约 y 144；策略一级 nav 已横向，目录和三列 IDE 比例实际适配，但全局导航/标签使主体从 y 187 开始，原图编辑区域约 y 137，主要操作/编辑结果区的垂直差仍明显。三页均未达到完整视觉验收，状态仍 **Pending**。

### 最后代码回归

最新页面结构/品牌 CSS 变更后通过 `npm run build --prefix apps/web`；`workspace_shell_test.mjs`、`shell_geometry_test.mjs`、DataStatus、initial retry、错误态、状态矩阵、DEMO 页面流程、图表 Resize/同步、MA/RSI、Dashboard 可见性、preview、24 张截图和两项 HTTP 浏览器测试通过。HTTP 测试使用 Python 3.11 和本地合成测试数据/服务，不宣称真实后端联调。三板已在本次截图后重建并查看；`git diff --check` 通过。Vite bundle 约 561.5 kB，保留既有 >500 kB 警告。

## 2026-12-24 Release Candidate 复核

Chrome 四模式截图及对照板见 [本轮证据](../2026-12-24/)。指数卡片已将价格、涨跌与折线分行。三核心页仍有原型密度及 Shell 占用差异，视觉保持 Pending。工程与交互通过，主线试合并有冲突，详见 [RC 评审](../../../UI_RELEASE_CANDIDATE_REVIEW.md)。
