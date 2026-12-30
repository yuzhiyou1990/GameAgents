# GameAgents 产品架构

面向单个用户、多个客户端:同一套 Python 服务可以同时被浏览器、桌面客户端和其他 API 客户端访问,没有租户和权限模型,所以不能直接暴露到公网。

```mermaid
flowchart LR
    B["浏览器"] -->|"同源 URL"| W["apps/web 网关 :8660"]
    E["Electron 外壳"] -->|"启动并访问"| W
    W --> U["apps/web/static 界面"]
    W -->|"/api/v1 与 SSE"| P["services/api FastAPI :8670"]
    P --> R["services/runtime 主创、任务队列、项目业务"]
    R --> A["agents / modules / code"]
    R --> D["data/projects 项目文件"]
    P --> S["SQLite 运行状态"]
    B -->|"iframe,不同源"| G["试玩服务 :8662"]
    G --> D
    R -->|"game.py"| C["Chromium 或桌面 Player 测试"]
    R -->|"gametool.py"| T["Blender / UE / Unity / Godot"]
```

## 目录职责

```text
apps/web/          界面静态文件(static/)、静态服务与 /api/v1 反向代理(server.py)
apps/desktop/      Electron 生命周期、原生能力、更新和安装包
services/api/      FastAPI 接口、Schema、SQLite 状态
services/runtime/  主创调度、项目业务、预览、生成渠道
agents/            专业规范 SOUL.md、可写路径 agent.json、工作流文档和 DAG
modules/           领域模块:game(网页与桌面游戏工具链)、game_tools(本机软件)、genmedia(媒体生成)等
code/              主创调用的命令行工具
data/projects/     游戏项目
data/.gameagents/  配置、密钥和运行状态
```

`apps/desktop` 不复制页面、服务或业务状态,只启动同一个 Web 网关并打开它的地址。

## 网页与原生游戏

- **类型注册**:`services/runtime/project_types.py` 列出项目类型、向导选项和模板。支持 `web-game` 与 `native-game`。
- **工作流**:`agents/workflow.yaml` 是任务定义。`game.py dag init` 按项目的规模和来源生成 `runs/dag.json`,之后进度以它为准。
- **源码与构建**:`game/app` → `build` → `game/dist` → 目标平台测试 → `package` → `game/release`。版本号由内容算出,测试结果和发布包都绑定到具体的一份构建。
- **签字检查**:`services/runtime/game_api.py` 的 `sign_guard` 在 GH3、GH5 签字前核对测试结果和文件。
- **试玩服务**:`modules/game/serve.py`,只读,与控制台不同源,并用 CSP 禁止访问外部网络。

## 工程模板与可玩版本

`modules/game/templates/` 存放六种引擎的空工程，`modules/game/vendor/` 存放随包分发的 JS 库。新命令统一使用 `python3 code/game.py`。旧工单仍可调用 `code/webgame.py`，Python 调用方请改用 `modules.game` 和 `GameError`。已有项目保留原始源码，初始化不会覆盖。

1. P8 脚手架阶段执行 `init`。生成的 `game/app/game.json` 含 `"scaffold": true`。可执行构建与生命周期自测，空场景属于预期结果。
2. P8 灰盒阶段按 GDD 实现玩法和输入，将实际状态接入测试接口。桌面项目还要实现玩法检查并在 `smoke_checks` 列出检查名。
3. 完成核心循环后将 `scaffold` 设为 `false`，重新执行 `check`、`build`、`test`。骨架构建不能通过 GH3、GH5 或 `package`。旧工程没有此字段时沿用原有验收流程。

详见[网页工具链](web_game.md)、[原生工具链](native_game.md)和[本机软件](game_tools.md)。

## 接口与状态

- 唯一公开前缀 `/api/v1`;OpenAPI 在 `/api/v1/openapi.json`,交互文档在 `/api/v1/docs`。
- 读取用 GET,状态变更用 POST。实时事件用 SSE,网关必须用非缓冲方式转发。
- 运行、确认和事件记录存 SQLite。游戏项目始终是普通文件,不进数据库。
- 调度在 FastAPI 进程内运行。需要多机或 GPU 调度时,可以把执行桥接层换成独立 Worker,接口不变。

## 账号

使用 GameAgents 账号时,登录只在 `https://gameagents.cc/account/` 完成,客户端通过浏览器授权取得令牌。账号和余额与 VideoAgents 共用,后端只记录用户来自哪个产品。

## 构建与发布

- **Web**:没有编译步骤。`python apps/web/check.py` 校验静态资源和 API 路径。
- **Desktop**:`npm run build:desktop` 编译主进程,`electron-builder` 打包。安装包不含 Python,首次启动时下载独立的 Python 运行环境并校验大小、SHA-256 和平台。
- **发布**:`v*` tag 触发 `.github/workflows/desktop.yaml`,构建两个平台的客户端和 Python 环境。说明取自 `CHANGELOG.md` 对应版本。签名密钥可选,面向普通用户发布时应配置。
- **插件**:声明式插件,通过 `/api/v1/plugins` 安装、启停和删除。上传的插件存在数据目录,不改安装包。
