# 原生游戏（Unity / Godot / Unreal Engine）

新建项目选择「原生游戏」并选引擎。默认 Godot、本机桌面，也可明确选择 macOS、Windows、Linux。网页游戏保留 Canvas、Phaser、Three.js、Unity WebGL、Godot Web。Unreal 不提供浏览器构建。三种原生引擎沿用 GH0–GH5 策划、灰盒、资产、开发、QA、发布的审批节点，但以原生工程与真实 Player 为准。无需浏览器契约、浏览器 QA 或 WebGL。原生移动端和 Unreal 云串流未接入。

| 引擎 | 工程目录 | 脚本、数据、素材 |
|---|---|---|
| Unity 6 | game/app/unity | Assets/Scripts、Assets/Resources/GameData、Assets/GameAssets |
| Godot 4 | game/app/godot | scripts、data、assets；保留 .uid/.import 元数据，忽略 .godot |
| Unreal 5 | game/app/unreal | Source/GameAgents、Content/GameData、Content/GameAssets；忽略 Binaries、Intermediate、Saved、DerivedDataCache |

## 实际命令

```sh
python3 code/gametool.py status
python3 code/game.py init --project Demo --engine godot
python3 code/game.py godot compile --project Demo
python3 code/game.py godot open --project Demo
python3 code/game.py build --project Demo
python3 code/game.py test --project Demo
python3 code/game.py launch --project Demo
# 仅已完成玩法并通过测试的版本可打包
python3 code/game.py package --project Demo
```

Unity 和 Unreal 的命令将 godot 换成 unity/unreal。项目必须先在向导中创建，且已选引擎和项目类型必须匹配。构建输出 game/dist，测试 game/qa/smoke.json，发布 game/release；发布签字会校验 ZIP 是否存在且 SHA-256 与发布记录一致。原生打包保留可执行权限。编辑器被其他进程占用、缺少许可证、SDK、导出模板或编译失败时明确报错，不生成假的发布包。操作可在「试玩」页触发，原生 Player 在独立桌面窗口运行。

- Godot：4.x（模板兼容性渲染器），需与编辑器版本匹配的官方导出模板。Web 版使用 Web 导出预设及 JavaScriptBridge；原生预设 macOS、Windows、Linux。无模板时可用编辑器调试，但不能把 PCK 当成独立 Player。
- Unreal：UE5 C++ 工程；首次编译调用 UnrealBuildTool 生成 Editor 模块，首次真实 Editor Python 调用创建 Main.umap；随后 UAT BuildCookRun 生产 Development Player 以支持自测。须配置本机编译工具链（macOS Xcode 等）。未安装时只能生成/静态检查模板。跨平台构建依赖对应 SDK，原生自动测试只在目标操作系统运行。
- Unity：Unity Hub 安装相应桌面 Build Support；独立原生模式不需要 WebGL 支持。

`doctor` 按当前目标检查 Godot 默认目录下的发布模板。使用自定义模板时可按实际导出结果判断。新构建的编号同时绑定源码、目标和自测配置，修改 `smoke_checks` 后即使二进制相同也要重测。

## 原生 QA 契约

自动测试启动目标平台的实际 Player，并从临时目录读取 JSON 回执。Godot 使用 `-- --ga-smoke <report>`，Unity 使用 `--ga-smoke <report>`，Unreal 使用 `-GameAgentsReport=<report>`。

初始化后场景为空。工程自测只验证 `ready`、`start`、`pause`、`resume`、`reset`，不能用于灰盒签字或发布。实现玩法时同步扩展 Player 自测，把玩法检查名写入 `game/app/game.json` 的 `smoke_checks`，然后将 `scaffold` 设为 `false` 并重新构建测试。例如纸牌项目可以声明 `["draw_card","end_turn"]`，并在实际执行抽牌、结束回合后核对手牌与回合状态。

交付测试要求 `ready`、`start` 和项目声明的玩法检查全部通过。回执必须包含布尔值 `ok` 和逐项结果 `checks`，任何失败、缺项或异常退出都阻止发布。仅对未设置这两个字段的旧工程保留原有采集样例的检查要求。

画面、性能与设备输入另行验证。原生项目不使用浏览器参数 `--script`、`--perf`、`--view`。
