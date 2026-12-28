# 本地 UI 测试运行

从仓库根目录执行。业务服务需要 Python 3.11+，Web 需要满足 Vite 7 要求的 Node.js。首次安装：

```bash
python3.11 -m venv .venv
.venv/bin/python -m pip install -e .
npm ci --prefix apps/web
```

## 启动

Web（独立终端）：

```bash
.venv/bin/python scripts/local_ui.py web
```

访问 http://127.0.0.1:5184/ 。默认演示模式可直接打开。

如需体验业务 API，先明确创建一个全新的合成测试目录（仅执行一次；目录已存在时拒绝）：

```bash
.venv/bin/python scripts/local_ui.py init-demo --root .quantstudio-local/ui-demo
.venv/bin/python scripts/local_ui.py api --root .quantstudio-local/ui-demo
```

API 默认监听 http://127.0.0.1:8785 。在 Web 的「运行状态」输入 API 终端显示的一次性配对码，建立会话后选择「API 合成验证」。配对码仅在当前 API 进程使用一次；会话过期或浏览器丢失会话时重启 API 获取新码。凭据在运行时生成，不写入仓库或浏览器本地存储。

两个终端分别按 Ctrl-C 关闭；重新执行对应命令即可重启。API 复用同一目录及已提交版本。端口占用时启动器会报错；检查占用进程后自行选择端口：

```bash
.venv/bin/python scripts/local_ui.py web --port 15184 --api-port 18785
.venv/bin/python scripts/local_ui.py api --root .quantstudio-local/ui-demo --port 18785 --web-port 15184
.venv/bin/python scripts/local_ui.py status --root .quantstudio-local/ui-demo --port 18785 --web-port 15184
```

默认端口的状态检查：

```bash
.venv/bin/python scripts/local_ui.py status --root .quantstudio-local/ui-demo
```

状态命令报告 Web、API、Center、版本、模式和 TDX 目录可用性；`--root` 是操作者提供的目录，不是服务端路径证明。Web 的「运行状态」可重试连接，打开时每 5 秒刷新。目录可读不代表数据授权或字段语义已验证。

## 数据模式与本地连接

- Demo：前端原型数据，不代表真实市场或 API。
- API 合成验证：六个工作区按各自已实现能力调用业务服务；Center 仅接纳 schema v2、synthetic-m11、project-test-only、VALIDATED_SYNTHETIC。启动不会创建或激活版本；仅显式 init-demo 创建新测试库。业务导入等写操作仍需用户主动操作。
- Local TDX：在已有授权的本地 DAY 目录上启用独立只读行情入口。启动时显式传入 `--local-day-source /授权的DAY目录`（请在本机替换路径）；仍需一个上述合成 Center 供业务服务启动。选择「本地 TDX」后使用行情页；其他工作区未接入 Local 模式时明确提示不支持。候选单位、代码身份及 PIT 未经验证，不能作为标准发布或真实交易依据。此参数不授予供应商许可。需要 Raw 管理时另按现有授权配置 `--local-day-root`、`--local-source-authorization`；Worker 默认关闭，本轮不启用。

真实数据接入需用户已授权的 TDX 本机目录和有效读取权限；不复制原始数据。现有 Center 业务接口不支持真实数据版本，不能通过改标签将真实数据接入 API 合成模式。需要完整真实 Center 业务数据时，目前仍受此接口范围限制。可选证据、目录及授权参数见 `python -m pfrt.market.serve --help`（需安装项目）。不要提交凭据、真实数据或私有路径。

## 启动结构

`pfrt-service` 是基础健康服务，不能代替业务 API。启动器复用 `pfrt.market.serve` 和 `create_market_app`。浏览器通过 loopback API、受限 Origin 和 HttpOnly 会话连接；Tauri 使用已有原生会话接口，桌面配置指向 Web 构建产物并限制连接至 8785。本轮只运行 Web，不构建安装包。

## 验证

```bash
npm run test:ui-smoke --prefix apps/web -- --workers=2
npm run test:ui-business --prefix apps/web -- --workers=2
.venv/bin/python scripts/verify_local_ui.py
```

Playwright 可使用 `npx --prefix apps/web playwright install chromium` 安装浏览器，或通过 `CHROMIUM_EXECUTABLE` 指向已安装的 Chrome。两级测试使用确定性浏览器 API fixture；启动验证使用独立临时合成 Center、真实 HTTP，覆盖端口冲突、配对、关闭、断线和同版本恢复。不会调用模型或访问真实行情源。

设置 `CHROMIUM_EXECUTABLE` 时，启动验证还会通过浏览器打开状态面板、建立会话并进入 API 数据中心。

### 本轮验证记录

基线：`b10f7242dc1a24766decd7f58900afb25fc023cc`（含 #119、#125）。关联 REQ/TASK/TC/AC-UI-0245（后台状态）及 UI-0240（不可用提示）；原登记为助手建议待评审，本次用户授权范围仅为本地运行准备，不改变正式验收状态。

在 macOS、Python 3.11、已安装 Chrome 下执行：

| 命令 | 结果 |
|---|---|
| `npm run test:ui-smoke --prefix apps/web -- --workers=2` | 12/12 通过 |
| `npm run test:ui-business --prefix apps/web -- --workers=2` | 9/9 通过 |
| `npm run build --prefix apps/web` | 通过；Vite 提示主包超过 500 kB |
| `.venv/bin/python scripts/verify_local_ui.py`（设置 Chrome 路径） | 通过：真实 HTTP、浏览器配对、端口冲突、启停及恢复 |

真实 TDX 数据、Windows/Linux 启动及 Tauri 原生运行未在本轮验收。未变更金融计算、数据格式或数据库迁移逻辑。
