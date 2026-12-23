# API Integration V1.1 Backlog — 证券主数据与日线行情垂直接入

状态基线：2026-12-24；UI 分支 `feature/ui-workstation-redesign`；当前阶段包括证券主数据与日线历史行情 Adapter。Prototype V1.0 视觉验收仍为 **Pending**，本阶段不据此宣称原型 Accepted。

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
