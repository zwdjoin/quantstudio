# API Integration V1.1 Backlog — 证券主数据、日线行情、自选与基本面

状态基线：2026-12-24；UI 分支 `feature/ui-workstation-redesign`；当前阶段包括证券主数据、日线历史行情、自选与基本面 Adapter。Prototype V1.0 视觉验收仍为 **Pending**，本阶段不据此宣称原型 Accepted。

## 需求追踪

- `REQ-UI-0048 / TASK-UI-0048 / TC-UI-0048 / AC-UI-0048`：全局证券代码搜索；本轮完成合成 API contract fixture 下的成功、多结果、无结果、错误/重试及上下文浏览器验证。仓库登记仍标注“转录待复核”，因此不能据此改写正式需求验收状态。
- `REQ-UI-0049 / TASK-UI-0049 / TC-UI-0049 / AC-UI-0049`：证券名称及拼音首字母搜索；后端 `/master` 只匹配代码和名称子串，不支持拼音。名称搜索已实现，拼音能力 Pending，未伪装为 API 已支持；该差异需后续通过获准的 API 契约演进或单独确认的客户端能力解决。

## 后端已核实契约

证据来源：`backend/src/pfrt/market/api.py`、`backend/src/pfrt/market/contracts.py`、`backend/src/pfrt/master/__init__.py`、`packages/contracts/market-openapi-v1.json`。

### `GET /api/v1/master`

- 必填 `on=YYYY-MM-DD`：证券主数据有效时点。
- 可选 `search`（最长 80 字符）：代码或名称子串匹配，不区分大小写；后端检查各 alias 的 `code` 和 `name`。
- 可选 `version_id`：32 位小写十六进制版本标识；省略时使用活动版本。
- 可选 `offset`（0–10000，默认 0）、`limit`（1–1000，默认 1000）。
- 响应为 `{version, rows, offset, limit, total_count, returned_count, has_more, completeness}`。每行采用 snake_case：`instrument_id`、`issuer_id`、`exchange`、`market`、`asset_type`、`timezone`、`listed_on`、`delisted_on`、`status`、`aliases[]`；别名字段为 `code`、`name`、`valid_from`、`valid_to`。
- `/master` 仅返回版本 ID，不含来源/许可/更新时间/质量字段。`/api/v1/versions` 可返回版本清单元数据，但当前 UI 尚未将其与单项主数据查询联查，因此结果质量元数据在 UI 显示为待接入。
- **当前后端实现仅允许** schema v2、`source=synthetic-m11`、`license=project-test-only`、`quality_status=VALIDATED_SYNTHETIC`；该接口当前数据是合成验证样本，不是生产证券主数据。API transport 来源与数据真实性分别标记，页面明确显示 API + 合成样本。

### 认证与错误边界

- 后端限制 Host 为 `127.0.0.1:8785`，Web Origin 精确为 `http://127.0.0.1:5184`；不从 UI 扩大 CORS。
- Web 使用 `POST /session`，body `{enrollment_code}`；成功响应 `{authenticated:true, expires_seconds:3600}`，后端设置 HTTP-only、SameSite Strict、1 小时 Cookie。配对码为一次性值。前端只保存在输入控件内，成功后清空，不存储或记录。
- Native 使用 `Authorization: Bearer …`；应用通过既有 Tauri `market_session` invoke 获取 bearer，API Adapter 发 Bearer header；Native 不展示 Web 配对码入口。浏览器模式使用 `credentials: include` Cookie。
- 认证失败为 HTTP 401 `{code:"AUTH_REQUIRED"}`；Host/Origin 拒绝 403；输入校验为 422；后端容量限制 503、请求截止 504。UI 展示错误，并提供重试；401 额外提供会话配对入口。无任何 API 失败到 DEMO 的 fallback。

### 行情与自选后端契约核查

- 行情历史为 `POST /api/v1/bars`，请求体包含 `instrument_id`、`start`、`end`、`as_of`、`price_view`、`anchor`、`version`；响应含 `version`、`source`、`quality`、`synthetic:true`、`as_of`、`price_view`、`rows`、`returned_count`、`completeness`。当前 handler 同样只接受合成测试数据，且历史 bars 不是实时行情。
- 当前只有 `period=1d` 日线。API 没有 period 请求字段，行记录带 `period`；未发现周线、月线或分钟线 bars 契约，也没有分页游标。服务端使用 10,001 行哨兵限制，预期最多 10,000 条；超限按错误处理，当前 Adapter 不拆页或伪造聚合。
- `raw` 与 `adjusted` 是 API 接受的价格口径；adjusted 由复权因子和 `anchor` 计算，响应行声明 `adjusted_research_only`，只能用于研究展示，不可当作账户成交价。复权数据依赖同版本的有效复权因子。
- 行记录含 instrument id、period、trade date、OHLC、volume、turnover、status、source、currency、quality、event/availability time 和 revision。TRADING 行须有合法正 OHLC、high/low 包含 open/close；SUSPENDED 行价格为空且量额为零。零成交量合法且被单独统计。后端按 `available_at <= as_of` 筛选并按修订择优，但同交易日跨 source 的记录仍可能形成重复；Adapter 对前端交付记录再执行重复日期拒绝，不自行选择或覆盖来源。
- `GET /api/v1/calendar?on=...` 返回 sessions 和活动版本，但不接受所请求版本 ID。只有日历版本和 bars 版本匹配时才能判断缺失交易日；不匹配或日历不可用时缺日状态标为未知并产生 warning，不猜测节假日或把缺日补成行情。
- `GET /api/v1/versions` 存在，可提供版本清单元数据，但 bars Adapter 目前接收调用方传入的版本，不自动选择/切换活动版本。bars envelope 没有独立更新时间；界面显示请求 as-of、版本和本地响应接收时间，不把接收时间冒充源数据更新时间。
- Bars 认证沿用 `/master` Web enrollment cookie / Native bearer 机制。真实服务当前未启动，因此本轮没有真实凭证或真实市场数据联调。
- 未发现独立 watchlist endpoint。自选组位于 `Workspace.groups: Record<string,string[]>`，由 `GET/PUT /api/v1/preferences` 一并读取/保存；PUT 需要 `expected_revision`，后端校验 instrument id、组数/长度/重复项并做 revision 冲突控制。因此后续自选接入应通过 Preferences Service/Adapter，不得补造 `/watchlist` 路由。
- 证券日历由 `GET /api/v1/calendar?on=...` 提供 sessions/previous/next；版本清单由 `GET /api/v1/versions?limit=...` 提供。它们尚未进入本次证券搜索调用链。

## Adapter 设计与本轮实现

- 新增 `apps/web/src/services/securityMaster.ts`，定义 `SecurityMasterService`、查询/结果/记录类型、API Adapter 和 DEMO Adapter。Dashboard 只调用 Service。
- 模式选择为显式持久化 `DEMO` / `API`，localStorage key `qs.integration.security-mode`。API 选择不改变 Dashboard 其余演示模块的数据来源标记。
- API Adapter 映射后端 snake_case 与有效时点 alias 到统一前端记录；携带 version/as-of/receivedAt/source/quality/synthetic/totalCount/hasMore 元数据；支持 AbortSignal、请求超时和可取消的查询；Dashboard 以 180 ms 延迟并在输入变化时取消旧请求。
- DEMO Adapter 实现相同 search 契约，保留既有 mock service 和明确 `SYNTHETIC / DEMO` 标记。
- API 搜索成功后转入独立主数据详情页，显示标识、交易所、市场、状态、别名和版本。行情/图表显示 `unavailable`，不会复用 DEMO candles/fundamentals。
- 新增 `apps/web/src/services/market.ts`，统一 `MarketService`、`MarketQuery`、`MarketBar`、`MarketDataResult`；DEMO Adapter 映射既有 candles，API Adapter 请求真实契约路径 `/api/v1/bars`。拒绝非日线、版本/as-of/价格口径/完整性不匹配、错误证券 ID、重复/逆序交易日、非法数值/ OHLC、未知状态和不合约的暂停交易行。
- API 模式从主数据选择后的同一证券上下文进入现有 Lightweight Charts 四图工作区；bars 结果映射至 K 线、成交量、现有 MA/RSI 计算和联动。没有 fallback 到 DEMO；空响应保持空状态，失败提供重试；挂起交易行以无价格 bar 表示。DEMO 周/月功能仍走既有合成序列，API 周/月选项明确禁用，防止将日线伪装为聚合行情。
- 复权切换传递 `price_view` 与 `anchor`。元数据显示 API synthetic 来源、版本、as-of、响应接收时点、quality、缺日核对结果和零成交量计数。API 回包中的 bars 本身仅允许合成验证数据，页面明确显示 SYNTHETIC，不属于真实行情接入验收。
- 请求支持 AbortSignal、超时与重试；失败不转用 DEMO。日历是可选质量核对：版本相同才返回 `missingTradingDates`，其他情况使用 unknown/null 并 warning。
- 浏览器 API 搜索需要使用 `http://127.0.0.1:5184`，否则后端 Origin 校验拒绝。未加入静默切换或模拟凭证。

## Backlog 与证据

| ID | 工作 | 状态 | 证据 / 边界 |
|---|---|---|---|
| INT-SEC-01 | 依据后端实现确认 `/master` schema、参数和错误语义 | Done | 本文契约段及上述源码 |
| INT-SEC-02 | DEMO/API 同契约 Service、显式模式和取消/超时 | Done | `services/securityMaster.ts`；浏览器契约断言 |
| INT-SEC-03 | Dashboard 代码/名称搜索、无结果、多结果和重试 | Done（确定性合成 API 夹具） | `tests/security_master_api_browser_test.mjs` |
| INT-SEC-04 | 选择后传递证券 ID、主数据版本和时点；隔离 DEMO 行情 | Done（确定性合成 API 夹具） | 浏览器断言详情页上下文和不存在 `.prototype-market-chart` |
| INT-SEC-05 | 真实服务、认证、数据根目录和主数据版本联调 | **Pending / 外部阻塞** | 127.0.0.1:8785 未监听；`PFRT_NATIVE_TOKEN`、`PFRT_WEB_ENROLLMENT`、`PFRT_ROOT`、`PFRT_DATA_ROOT` 均未配置；无可核实运行数据根目录。本轮没有真实联调。 |
| INT-SEC-06 | `/versions` 元数据联查并呈现 source/license/quality/update time | Pending | `/master` 不返回这些字段；需按真实契约联查版本清单后增量实施。 |
| INT-SEC-07 | API 证券搜索以外的行情、自选、基本面逐模块替换 | Pending | 不在本轮范围；目前仍是独立 DEMO 能力，不随 API 主数据选择被冒充为真实数据。 |
| INT-MKT-01 | 核实 bars、calendar、period、复权、版本、质量、认证和上限契约 | Done | `backend/src/pfrt/market/api.py`、`backend/src/pfrt/market/contracts.py`、`backend/src/pfrt/datasets/center_model.py`；仅日线、合成数据、无 bars 分页。 |
| INT-MKT-02 | DEMO/API 同契约 MarketService 与映射/质量检查 | Done | `apps/web/src/services/market.ts`；API 失败隔离 DEMO；日历版本未知时不推断缺日。 |
| INT-MKT-03 | 接入 API bars 至现有四图和证券上下文 | Done（合成 API fixture） | `PrototypeMarketView.tsx`、`main.tsx`；K线/成交量/MA/RSI 复用既有图表和同步逻辑。不是生产行情联调。 |
| INT-MKT-04 | 行情 Service/Adapter/数据质量契约浏览器测试 | Done（确定性合成 fixture） | `npm run test:market:service --prefix apps/web`；含缺日、重复、逆序、非法 OHLC、零成交量、暂停行、空结果、复权、非日线、401、timeout/cancel、DEMO。 |
| INT-MKT-05 | API 主数据选择后加载行情图表上下文 | Done（确定性合成 fixture） | `npm run test:security-master:api --prefix apps/web`；检查 bars/calendar 请求、四图及 API/SYNTHETIC 来源，不是真实后端联调。 |
| INT-MKT-06 | 真实 bars/calendar 联调及真实数据质量核验 | **Pending / 外部阻塞** | 127.0.0.1:8785 未监听；PFRT 凭证/数据根目录未配置；后端 bars handler 当前只接受 `synthetic-m11` project-test-only 数据。无真实市场行情可验证。 |
| INT-MKT-07 | 周线、月线、分钟线与 bars 分页 | Pending（接口能力不存在） | 当前 API 仅日线且无分页；不在客户端自行聚合或拼接以伪装 API 已支持。 |
| INT-MKT-08 | API 侧 MA/RSI 计算接入 | Pending / 当前未接入 | 后端 `/indicators/evaluate` 有 MA/EMA/RSI 公式能力；现有 UI 保留已经验证的前端计算和四图交互，本轮不改动该既有实现。 |

## 本轮验证状态

- `npm run build --prefix apps/web`：通过；bundle size 仍有 Rollup 500 kB advisory warning。
- `npm run test:security-master:api --prefix apps/web`：通过；真实 Chrome + Playwright，使用明确标记的合成契约 fixture。覆盖代码/名称样例匹配、multi-result、empty、401、重试、选择与证券/版本上下文、无 DEMO 图表混用、DEMO 同契约、取消和 timeout。该结果不是后端联调。
- `npm run test:market:service --prefix apps/web`：通过；真实 Chrome + Playwright + deterministic synthetic API fixture。覆盖 normalized bars、日线能力、calendar gap/version mismatch、duplicate/order/OHLC validation、zero volume、suspension、empty、adjusted、unsupported period、401 isolation、timeout/cancel 和 DEMO adapter。该结果不是后端联调。
- `npm run build --prefix apps/web`：通过；包含行情 Service 的 TypeScript 检查和 Vite build。
- `node apps/web/tests/market_indicator_data_test.mjs`、`node apps/web/tests/market_chart_interaction_test.mjs`：行情映射/MA-RSI 与四图交互回归（本轮执行状态以当前轮最终汇总为准）。
- 真实后端：未通过/未执行，外部服务与授权数据环境缺失；未伪造成功。
- 原始 UI 工作区及视觉验收状态未变，Prototype V1.0 视觉仍 Pending。

## 后续模块次序

1. 真实主数据环境可用后，在 5184 Web Origin、安全的一次性配对码和真实数据根目录下联调 `/session`、`/versions`、`/master`；确认生产数据许可/来源后再界定数据真实性。
2. 可用真实服务与获准数据集后，联调 `/bars`、版本和日历，并确认它仍是合成验证数据还是已存在许可覆盖的真实数据源。
3. 周/月/分钟和分页只有后端契约具备后才接入；API Indicator、Preferences、基本面等模块各自单独验收，失败绝不 fallback 到 DEMO。

## Phase 3 — Watchlist 与 Fundamentals（2026-12-24）

### 自选契约核查

- **已实现**：没有独立 Watchlist 路由。复用 `GET/PUT /api/v1/preferences`；`Workspace.groups` 是 `Record<string,string[]>`，数组顺序保留。PUT 需携带 `expected_revision`，后端 SQLite `BEGIN IMMEDIATE` 做 revision compare-and-swap；冲突返回 409 `PREFERENCE_CONFLICT`。服务在首个冲突后重新读取 Preferences、按操作重放一次，仍冲突则向 UI 报错。
- **部分实现/边界**：该 Preferences 存储是一个 SQLite 单行 `id=1`，没有用户或命名工作区隔离语义；当前运行环境下所有使用该服务的客户端共享同一组偏好。groups 仅持久化稳定 `instrument_id`，不持久化 code/name/exchange/master version；Adapter 在每次读取时按 workspace `as_of` 向 Master Service 解析目录，并标明本次解析到的主数据版本，不能声称原始保存时版本被固定。
- **后端数据机制**：Preferences 通过既有配置存储 SQLite 持久化。后端校验证券 ID、重复项、组数量和数组上限；未发现独立添加、删除或排序 API。添加/删除/排序由前端读取 workspace 后改 groups 全量 PUT。任意保存失败明确展示；重试重放原操作，不静默转用 DEMO。
- **身份认证**：Adapter 使用已有 Web Cookie，并支持现有 Native Bearer provider；没有引入新的认证方式。

### WatchlistService 实现

- 新增 `apps/web/src/services/watchlist.ts`，统一 DEMO/API `load/add/remove/move`；有序组、去重、主数据补全、版本冲突重试、超时、取消、错误语义和元数据。
- Dashboard 和行情页使用同一 Adapter/Preferences workspace；Dashboard 可添加、移除、上移并打开证券；行情页读取相同自选并可添加/移除，证券代码、名称、交易所、主数据上下文和版本传递沿用主数据 Service。
- DEMO 自选保存在既有原型 Adapter 的本地持久层并标记 `SYNTHETIC / DEMO`；API 路径仅使用 Preferences/Master API，不会在 API 失败后回退。
- 自选 API 返回只包含 ID 的组，因此 API 模式不显示虚构行情价格，显示状态/标识信息。

### Fundamentals 契约能力矩阵

| 能力 | 后端核查结果 | UI Adapter 状态 |
|---|---|---|
| 读取端点 | 已实现 `POST /api/v1/query`，`dataset=facts`，显式 version/as_of/instruments/limit | 已接入 `FundamentalsService` API adapter |
| 可用报表字段 | facts 字段实际包括 income revenue/net_income、balance assets/liabilities、cashflow operating_cashflow | API 响应按后端字段校验并显示；不补造字段 |
| 时间语义 | period_end、event_time、published_at、available_at、revision 分开存在；Center 依据 `available_at <= as_of` 过滤并选择可见修订 | Adapter 再检查 published/available/event 与请求 PIT，发现未来可用行拒绝；UI 单独显示报告期/披露时间/可用时间/修订 |
| 版本及真实性 | 当前 facts API 限定 synthetic-m11、project-test-only、VALIDATED_SYNTHETIC | 返回源与质量明确标为合成测试数据；不是生产财务信息 |
| 暂无 API 指标 | ROE、资产负债率、PE、PB、PS、股息率、毛利率等没有对应 facts contract 字段 | 不显示或计算这些字段，不将其他字段推导为生产指标 |
| 缺失值 | value 可为 null | 保留为“缺失”，不补零 |

### Phase 3 测试证据与状态

- `npm run build --prefix apps/web`：通过，TypeScript 与 Vite 构建通过；仍有既存 Rollup 500 kB advisory warning。
- `node apps/web/tests/watchlist_fundamentals_contract_test.mjs`：通过，Chrome 内实际导入 TS Service；验证 Preferences 读取、冲突 rebase、排序、重复添加、移除、写失败、API 不回退；fundamentals 正常/时间边界/PIT 拒绝/401；Demo 来源隔离。所有后端响应均为确定性合成契约夹具。
- `node apps/web/tests/security_master_api_browser_test.mjs`：通过，真实 Chrome/Playwright；覆盖 Dashboard 搜索结果加入自选，经 Preferences fixture 持久化，行情页显示同一证券并移除，确认 Dashboard/行情共享同组状态；同时回归主数据多结果、无结果、401 重试及证券上下文。测试中的行情/主数据/财务响应是合成夹具。
- `node apps/web/tests/market_service_contract_test.mjs`：通过，日线 API/DEMO adapter 回归；行情图表组件和 MA/RSI 计算代码未改。
- `git diff --check`：通过。
- 真实后端联调：**Pending**。没有运行真实 127.0.0.1:8785 服务/授权凭证/可核实主数据运行根目录。本阶段测试不能等同生产联调，Facts API 当前也只提供合成验证数据。

### 未解决事项

1. Preferences 当前单行存储不支持用户和工作区隔离；如多用户需求成为正式要求，需先修订后端契约与存储模型，当前 UI 不自行假设隔离能力。
2. saved group 无主数据版本 pinning；读时只显示当前 `as_of` 对应版本。
3. 基本面生产字段/生产数据许可尚不存在；真实财务接入待后端提供受支持契约与已许可数据。
4. 真实 HTTP 后端联调仍待凭证、数据根目录和可运行服务环境。

### 回归测试脚本调整

- `security_master_api_browser_test.mjs` 增加 Preferences GET/PUT、Facts query 合成路由及 Dashboard 添加/行情移除的共享状态断言；明确点击搜索行的证券选择按钮，避免对含多个操作按钮的行做中心坐标点击。
- `data_status_browser_test.mjs` 同样改为选择证券操作按钮，并先将测试证券状态归一为未加入，再验证加入，避免依赖浏览器上下文中的原型自选初始状态。
- `import_http_browser_test.mjs` 在调用 API 基本面查询前显式选择 API 模式；响应断言改为 adapter 输出的 `API · project-test-only`。HTTP 服务仍为该脚本创建的合成测试服务。

## Phase 4 — ResearchService 与研究中心（2026-12-24）

### 后端研究能力契约矩阵（以实际路由、执行代码、SQLite 存储和测试为准）

| 能力/实体 | 契约和结果语义 | 状态 | 证据 |
|---|---|---|---|
| A. Screen 条件筛选 | `POST /api/v1/screen`，请求为 `ScreenRequest`：32 位小写 hex `version`、`as_of`、`effective_on`、`price_view`、`anchor`、最多 100 个 `instrument_ids`、AND/OR、1–8 条 `{field,operator,value}`、sort_by、descending。字段为 close/revenue/sma3；同步读取版本化 master/bars/facts，返回筛选行及 source/license/quality/synthetic/coverage、版本和 PIT、条件、缺失策略。 | 已实现且有测试 | `backend/src/pfrt/market/api.py:62-72,311-381`；`backend/src/pfrt/research.py:155`；`backend/tests/research/test_research_api.py`。仅接受当前合成验证数据集。 |
| B. Screen 配置管理 | `GET/POST /api/v1/screens`、`PUT/DELETE /api/v1/screens/{id}`。POST/PUT body 为 `{name,definition,expected_revision?}`；创建禁止 expected_revision，更新/删除要求当前 revision。名称 1–80 字、大小写不敏感唯一；更新采用 SQLite revision compare-and-swap。配置响应含 id/name/definition/revision/created_at/updated_at，不包含执行结果。 | 已实现且有测试 | `api.py:74-78,383-396`；`backend/src/pfrt/market/configuration.py:80-110`；`backend/tests/research/test_research_api.py` 检查冲突、重启恢复及 revision 递增。 |
| C. Research Run Snapshot | `POST /api/v1/research-runs` 接收 `{name,definition}`，请求内同步执行 screen 后追加持久化运行记录；返回 UUID、COMPLETED、started_at/completed_at、definition 和完整 result。每次 POST 都是新快照；契约没有幂等键。 | 已实现且有测试 | `api.py:397-408`；`backend/src/pfrt/market/configuration.py:112-151`；`backend/tests/research/test_research_api.py::test_research_run_snapshot_replay_and_restart`。 |
| D. Research Task | 后端没有独立异步任务资源、排队、取消、进度生命周期或 task 状态查询。同步 Screen/Run 不映射为异步任务。 | 未实现 | 已检查研究路由和测试；没有 task/cancel 端点。前端不显示伪造进度、取消或日志。 |
| E. Research Result | 筛选结果直接在 `POST /screen` 响应中返回；Run 的结果作为不可变快照一起保存，并随 Run detail 返回。它不是回测结果。 | 已实现且有测试 | `api.py:311-381,402-408`；Research Run API 测试断言结果证券、PIT、synthetic 范围。 |
| F. 实验历史 | `GET /api/v1/research-runs?limit=1..100&offset=0..10000` 返回摘要分页；`GET /{run_id}` 返回完整快照；重启后 SQLite 可恢复。 | 已实现且有测试 | `api.py:397-400`；`configuration.py:112-151`；研究 API 测试含分页/重启恢复。 |
| G. 研究池 | `GET /api/v1/pool` 是版本化证券池，不等同研究候选池 CRUD；未发现研究池候选集合独立保存/管理契约。 | 部分实现 | 证券池接口可供范围选择；候选集合持久化未实现。前端暂不伪造研究池管理能力。 |
| H. 运行日志 | 无独立日志端点或逐条日志持久化。Run 只有开始/完成时间、状态及结果快照。 | 未实现 | 路由与 SQLite Run 模型未发现日志契约。 |
| I. 结果复现 | `POST /api/v1/research-runs/{id}/replay` 同步用原定义重跑并产生新的 `replay_of` 快照，返回 `matches_original`；它是重新执行，不是重播后台日志。 | 已实现且有测试 | `api.py:408+`、`configuration.py:112-151`、研究 API 测试复现结果一致及持久化。 |
| J. PIT/版本 | `as_of` 与 `effective_on` 分开传递；Screen 的 facts 查询经 Center 按 `available_at <= as_of` 取可见修订，行情筛选也绑定 version/as_of，adjusted 需要 anchor。财务报告期不替代披露/可用时点。当前允许的版本为 synthetic-m11/project-test-only/VALIDATED_SYNTHETIC。 | 已实现且有测试（合成范围） | `api.py:311-381`、`backend/src/pfrt/datasets/center_model.py`、研究 API PIT 用例。生产数据集和生产联调仍 Pending。 |
| 认证与错误 | API 复用已存在 Web Cookie / Native Bearer 边界；输入/版本/范围错误由 HTTP 错误返回，更新冲突会失败关闭。无 UI fallback。 | 已实现且有测试 | 市场 API auth middleware、`api.py`、后端研究 API 测试；本轮浏览器 fixture 验证 401 透传及无 DEMO 回退。 |

### 实体边界

- **Screen** 是一次同步条件筛选及其即时响应，不是持久任务。
- **Saved Screen** 是 ScreeningAssets 中带 revision 的筛选定义配置，不保存结果。
- **Research Run** 是执行一次同步筛选后保存的 append-only definition/result snapshot。
- **Research Task**、独立异步进度和日志当前不存在，不由 UI 创造。
- **Experiment**、研究候选池 CRUD 也没有在此 API 范围实现；不要把 Run 记录命名或呈现为完整实验管理。

### ResearchService 与页面接入

- 新增 `apps/web/src/services/research.ts`：DEMO/API 同一 `ResearchService`；API 通过真实路由映射 snake_case、传递认证、version/as-of/effective date/price view/anchor/证券范围/条件；支持 AbortSignal、15 秒默认 timeout、错误语义和结果上下文校验。API 请求失败不会切换 DEMO。
- Research Run 列表严格映射后端 summary schema；选择历史后按 ID 加载完整 definition/result。真实页面 HTTP 验证曾暴露 summary 被误当详情的错误，已拆分 `ResearchRunSummary` 与 `ResearchRun` 并加回归。Screen response 校验 transport、`synthetic-m11` 数据源、许可/质量/coverage、版本/PIT、adjustment anchor、条件、证券范围与返回行数。
- DEMO 只从现有原型证券 Service 取证券，并明确 `SYNTHETIC / DEMO`。现有原型数据没有 MA(3)/revenue 字段，DEMO 条件筛选对此两项按未知不匹配处理，不再推导或编造值。Saved Screens 和 Run snapshots 按 `qs.integration.research.demo.v1` 独立持久化；API 记录不会进入该 DEMO 存储。
- 新增 `apps/web/src/workspace/ResearchApiWorkbench.tsx`；API 模式在既有 WorkspaceShell/Research Center 路由内展示证券搜索、稳定 instrument ID 范围、数据版本、PIT、有效日期、价格口径/锚点、服务支持的条件、同步执行、筛选结果、配置创建/修订/恢复、Run 创建/历史详情/重跑。运行状态只标记同步完成快照，不展示虚构的异步进度、取消按钮或日志。
- 修改 `apps/web/src/main.tsx` 将显式 API 模式接入 API Research Workbench；DEMO 模式保留原有原型研究视图和 Adapter，不改变现有页面壳层、图表或金融计算。
- 配置恢复会回填完整定义，包括版本、PIT 对应日期、证券范围和条件；切换到历史配置时清空与旧定义不匹配的筛选结果，避免用户误认为旧结果已按新配置计算。Research Run 详情恢复定义及持久化结果。

### Phase 4 验证证据

- `npm run build --prefix apps/web`：通过，TypeScript 与 Vite build 通过；仍有既存 >500 kB chunk advisory。
- `node apps/web/tests/research_service_contract_test.mjs`：通过；真实 Chrome 内测试 API 请求字段、版本/PIT/adjustment anchor、Cookie/Bearer 认证传递、屏幕配置 revision CAS、401 错误隔离、请求 timeout、DEMO 配置/运行刷新持久化、缺失 DEMO 字段不被推导。响应是确定性 synthetic fixture。
- `node apps/web/tests/research_service_browser_test.mjs`：通过；真实 Chrome/Playwright 交互 API 模式：同步筛选、配置新建与更新、刷新后配置查询/恢复、修改后再保存、Research Run 快照/历史恢复、API 错误与原请求重试、离开后 DEMO 隔离。浏览器 API 响应是明确 synthetic fixture，不是生产后端联调。
- 研究中心实际 HTTP 后端：`node apps/web/tests/research_workbench_http_test.mjs` 通过（需 `PFRT_PYTHON=/opt/homebrew/bin/python3.11` 和本机 Chrome）；该测试启动隔离临时后端和 synthetic 数据，验证真实 HTTP 认证、pool/screen、旧研究页面及新 API Research Workbench 的真实 Service 请求、配置写入、Run 创建，以及配置/快照服务重启持久化。**这是本地合成后端端到端证据，不是生产数据或生产服务联调。**
- `apps/web/tests/import_http_browser_test.mjs`：通过（同 Python/Chrome 环境变量）；修复了测试在 `/bars` 响应触发页面导航后延迟读取响应体的时序，保留数据版本/账本/PIT 等原断言。不是为了迁就失败而弱化断言。
- 证券主数据、行情、Watchlist/Fundamentals、MA/RSI、图表交互、WorkspaceShell、DataStatus、状态矩阵、研究/数据重试、预览 HTTP、页面异常和可视性浏览器测试均通过。
- 生产 API 联调：**Pending**。独立后端/生产授权和数据未提供；现有后端契约仅接受 project-test-only 合成版本，不宣称真实证券/生产业务验收。

### 尚未实现或验证

1. 异步 Research Task、取消、运行日志：后端接口不存在，保持 unavailable。
2. 独立研究池候选 CRUD、Experiment 管理：没有对应已核实契约。
3. API 模式配置错误冲突的实际 SQLite/浏览器 UI 表现：后端和 Service revision contract 有确定性测试，但 UI 对 409 的冲突文案/恢复操作仍可继续专项完善。
4. 真实生产后端、生产数据、许可及数据版本联调：Pending；上述浏览器与 HTTP 验证均使用合成数据。
5. Prototype V1.0 原视觉验收状态仍是 Pending，本阶段未修改或提升其状态。

### Git 检查点

- Phase 4 ResearchService、研究页面及测试交付：`e682227`（`feat(ui): integrate research workbench service`）。
- 本 Backlog 的提交 SHA 记录随紧随其后的文档检查点提交。

## Phase 5 — 策略实验室与日线回测

| 能力 | 实际后端边界 |
|---|---|
| 策略定义、版本、代码管理 | 未实现独立资源。现有回测定义保存受限公式和参数快照，不执行任意代码。 |
| 回测执行 | POST /api/v1/backtest-runs 同步执行并写入 SQLite；GET 列表为摘要，GET /{id} 返回完整定义和结果。POST /{id}/replay 重新计算并保存关联快照。 |
| 模型与数据 | backend/src/pfrt/backtest.py、market/api.py 和 market/configuration.py 实现单标的日线原始价格、固定数量与单次手续费、收盘信号下一交易日开盘成交。版本与 PIT 锁定，检查交易日覆盖和上市范围，拒绝不支持的公司行为。仅 synthetic-m11 / project-test-only 数据。 |
| 结果 | 权益序列、现金、持仓、成交、订单及未知估值状态。没有独立绩效指标、滑点、组合、任务取消或日志接口。 |
| 实验与研究关联 | 回测历史为运行快照。独立 Experiment、Research Run 关联字段和策略版本资源未实现。 |

新增 StrategyService API Adapter 与 StrategyApiWorkbench，复用工作区和策略布局。API 模式显示受限公式、版本、PIT、日期、成本、权益和成交，支持历史恢复及复现。DEMO 模式保留原型策略和明确标记的模拟运行。API 错误不回退 DEMO，超时提示先查询历史，避免重复创建。

验证使用本地隔离合成后端。生产服务及许可数据联调保持 Pending。

## Phase 6 — QC 与数据管理

| 能力 | 后端事实 |
|---|---|
| 版本目录 | GET /api/v1/versions 返回版本、来源、许可、质量状态和 synthetic 标记，最多 100 条。没有独立更新时间或数据集详情接口。 |
| 文件校验 | POST /api/v1/preview 接收选中文件的 JSON 字节及 X-As-Of，返回摘要、可见日线和隔离记录。校验复用后端解析、OHLC 和修订检查。 |
| 导入 | POST /api/v1/imports 同步发布，拒绝隔离记录，返回版本、行数、摘要和幂等重放标记。无异步导入任务或进度接口。 |
| 日历 | GET /api/v1/calendar?on=... 返回活动版本的交易会话及相邻日期，不支持指定历史版本。 |
| QC | 版本质量状态和文件预览证据可读取。独立 QC 规则执行、报告、历史验收及研究/回测证据归档接口未实现。版本元数据不等同正式 QC 验收。 |

DataManagementService 统一版本查询及预览/导入传输。保留文件摘要、隔离状态和回执核对。QCService 读取版本元数据，页面提供文件校验入口。API 错误不回退 DEMO。原型数据和模拟 QC 继续使用明确标记的原型适配器。

验证包括 data_qc_contract_test.mjs、隔离合成后端上的 Chrome 数据版本与 QC 元数据查看、导入 HTTP 回归（含摘要、幂等、重启持久化）。生产数据及生产服务联调 Pending。

StrategyService 的 DEMO 仍由原型适配器执行。原型均线策略和固定收益样例与后端受限公式、原始日线账本语义不同，统一结果模型会改变现有演示行为，保留为独立技术债。

## V1.2 集成复核

八个服务边界、跨域 HTTP 测试、生产环境清单和技术债见 [INTEGRATION_V1_2_REVIEW.md](INTEGRATION_V1_2_REVIEW.md)。修复研究配置及运行恢复时 PIT 丢失，补充同一证券和版本的系统测试。生产联调 Pending，UI 视觉验收单独管理。

## V1.3 Production Integration Readiness

生产联调 Pending。运行目录、Native 凭证和 Web Enrollment 未配置，8785 未监听。现有 API 只接受合成测试许可数据。就绪探针、逐项验收状态及后端缺口见 [V1.3 Review](INTEGRATION_V1_3_REVIEW.md)。隔离合成后端的 HTTP 和 Chrome 回归通过。
