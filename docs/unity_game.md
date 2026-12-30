# Unity 3D 原生引擎

Unity 6 使用 C#、Scene 和 Prefab。新建项目时选择网页游戏可导出 WebGL，选择[原生游戏](native_game.md)可构建桌面 Player。两种类型共用策划、开发和签字流程。

## 1. 使用

1. 在「设置 → 游戏开发工具」确认本机 Unity 6 可用、版本已安装并已激活许可证。WebGL 测试及发布需要在 Unity Hub 为该版本添加 **WebGL Build Support**。
2. 在「新建项目」选择「网页游戏」或「原生游戏」，填写创意，然后选择 Unity 3D 和目标平台。
3. 技术/灰盒阶段由主创调用 `init` 创建工程。也可以在项目「试玩」页选择「初始化工程 · Unity」提前建空工程（不自动跳过或签署策划关卡）。已有工程拒绝覆盖。
4. 「打开编辑器 · Unity」启动该版本的真实 Editor；双击 Project 中的 `Assets/Scenes/Main.unity`，点 Play 启动空场景。模板只提供相机、资源读取和生命周期接口。按策划实现玩法后，遵循[骨架交付流程](ARCHITECTURE.md#工程模板与可玩版本)。
5. 保存并关闭同一个工程的 Editor，再点「编译检查」或「重新构建并测试」；批处理不能同时打开已被 Editor 锁定的同一工程。第一次导入和 IL2CPP WebGL 构建可能较慢。对应平台测试未通过，不算灰盒或发布验收通过。

模板使用 Unity 6，本机检测到受支持版本就固定在 `ProjectVersion.txt`；未检测到时仅生成离线骨架并固定 6000.3.28f1。可在 CLI 初始化时显式 `--unity-version 6000.x.yfN`。工具不会自动安装、升级或激活 Editor。实际项目需要对应版本及对应平台 Build Support。

## 2. 命令

```bash
python3 code/game.py doctor --project MyGame
python3 code/game.py init --project MyGame --engine unity
python3 code/game.py unity open --project MyGame
python3 code/game.py unity compile --project MyGame
python3 code/game.py check --project MyGame
python3 code/game.py build --project MyGame
python3 code/game.py test --project MyGame
# 仅已完成玩法并通过测试的版本可打包
python3 code/game.py package --project MyGame
# 独立桌面构建，不是浏览器验收或发布包
python3 code/game.py unity desktop --project MyGame --target mac
# 其他目标: windows / linux，需在本机安装支持模块
```

`compile` 实际运行 Unity Editor 导入/编译并调用 `GameAgentsBuild.Verify`；`build` 调用 `BuildPipeline.BuildPlayer`，原生项目按目标平台构建，网页项目使用 WebGL、关闭压缩及线程、使用自定义 WebGL 模板，从真实生成物取得哈希清单并原子发布到 `game/dist/`。Player 不完整或 Editor 非零退出，不发布临时产物、不覆盖上一份构建。发布/签字时同时校验 Unity 源码指纹，防止旧测试结果通过新源码。日志在 `runs/unity/`。不可运行时报告错误，不用 JS 假冒 Unity 构建。

仅额外的 `unity desktop` 命令将桌面产物写入 `game/native/{mac,windows,linux}/`，与网页构建和测试状态分离。该额外命令只验证构建产物存在，未自动启动/测试原生 Player。Android/iOS 原生打包不在本版范围内；手机浏览器尺寸测试只是 Chromium 模拟，不能承诺所有手机支持 Unity WebGL。

## 3. 工程与分工

```
game/
  app/
    game.json
    unity/
      Assets/
        Scripts/                  C# 游戏逻辑（原 src/）
        Scenes/                   Unity 场景
        GameAssets/               美术、音频、模型（原 assets/）
        Resources/GameData/        运行时 JSON 数值（原 data/）
        Editor/GameAgentsBuild.cs 真实 Editor 编译、构建入口
        Plugins/WebGL/            原生 WebGL 状态桥
        WebGLTemplates/GameAgents/独立的 Unity loader 页面
      Packages/
      ProjectSettings/
      Library/                    Editor 导入缓存，不进源码检查/提交闸
  dist/                          网页或桌面 Player，仅由 build 生成
  native/                        可选桌面原生 Player
  qa/                            目标平台测试报告
  release/                       通过测试的网页或桌面 ZIP
```

DAG 实例化、主创及专业 Agent 提示词、提交闸路径映射都会使用 Unity 目录。美术资产按真实路径登记至 `game/assets/manifest.json`；数据放 `Resources/GameData`，用 `Resources.Load<TextAsset>("GameData/control")` 等加载。脚本和场景的 `.meta` 必须一起移动、不要重建 GUID。模型优先 FBX、OBJ 等 Unity 原生支持格式；GLB 需要明确导入器，不是默认支持。

## 4. 游戏状态桥和 QA

模板运行时在 GameObject `GameAgents` 上保留 `GameAgentsGame` 组件。WebGL HTML 的 `window.__GAME__` 通过 `SendMessage` 调用 C# 的 StartGame/ResetGame/PauseGame/ResumeGame；C# 使用 `GA_Publish` 向 JS 发真实 JSON 游戏状态。实现项目玩法时保留桥接方法及契约（ready、scene、paused、state、start、reset、pause、resume），确保实际状态与 UI 一致。

`ready` 只有 Unity 加载且 C# 发来真实首帧状态才为 true。测试等待 Unity 就绪最多 120 秒，沿用 Playwright 输入、暂停、重来、截图及报告，网页项目的 GH3/GH5 要求当前 WebGL 构建测试通过，桌面项目使用原生自测与人工试玩。Unity 源工程不通过 `/@dev` 静态试玩路径公开。

构建未通过请先检查正确的 Editor 版本、许可证、平台模块、工程是否已打开及 Unity 日志。Unity Package Manager 依赖本机 IPC，限制 socket 的沙箱不能完成真实 Editor 构建；需要在正常的 GameAgents 宿主运行。
