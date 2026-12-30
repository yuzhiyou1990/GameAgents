# 网页游戏:工具链说明

Canvas 2D、Phaser、Three.js 项目的源码是原生 ES 模块,不需要打包器,也不需要安装 Node.js。Unity 3D 项目使用原生 C# 与 Unity Editor，详见 [Unity 原生开发](unity_game.md)。所有命令都从 `code/game.py` 进入,项目名用 `--project <slug>` 传入,也可以用环境变量 `GAMEAGENTS_PROJECT`。

退出码:`0` 通过,`1` 不通过,`2` 用法错误。

## 网页引擎

| 引擎 | 适合 | 运行库 |
|---|---|---|
| `canvas2d` | 规则简单、体积要小的 2D 游戏 | 无 |
| `phaser` | 需要物理、瓦片地图、动画和粒子的 2D 游戏 | Phaser 3,随程序附带 |
| `threejs` | 3D 游戏 | Three.js r170,随程序附带 |
| `unity` | 原生 3D 场景、物理、动画、WebGL | 本机 Unity 6 Editor + WebGL Build Support |
| `godot` | GDScript、2D 和 3D 场景 | Godot 4 和同版本 Web 导出模板 |

建项目时选「由架构师决定」的,由 `25-dev/web-game-architect` 在技术架构阶段选定,写进 `game/tech/architecture.md`。骨架建好后不能在设置里换引擎。

## JS 项目目录

Unity 和 Godot 的源码分别位于 `game/app/unity` 和 `game/app/godot`，详见[引擎目录和工具要求](native_game.md)。

```
game/
├── app/            源码,只有这里手写
│   ├── index.html
│   ├── game.json   id、title、version、engine
│   ├── src/        代码
│   ├── data/       数值和关卡数据
│   ├── assets/     图片、模型、音频、字体
│   └── vendor/     第三方库,由 game.py 放入
├── dist/           build 的结果,不手改
├── qa/             playtest.json、smoke.json、report.json、shots/
└── release/        package 的结果
```

## 常用流程

```bash
python3 code/game.py doctor  --project demo
python3 code/game.py init    --project demo --engine canvas2d --title "小狐狸送信"
python3 code/game.py check   --project demo
python3 code/game.py build   --project demo
python3 code/game.py test    --project demo
# 实现玩法并将 game/app/game.json 的 scaffold 设为 false 后，重新构建并测试，再发布
python3 code/game.py package --project demo
```

- `doctor` 检查测试浏览器和本机游戏软件,写 `game/tech/toolchain.json`。
- `init` 生成空工程。Canvas、Phaser 与 Three.js 共享资源加载、原始输入、生命周期和测试接口。按 GDD 在 `src/main.js` 接入具体玩法。`game/app` 已有内容时拒绝执行,不会覆盖。
- `vendor` 按源码的引用补齐第三方库。新引用了 `three/addons/…` 之后运行一次。
- `check` 做静态检查,`build` 之前会自动再查一次。
- `build` 对 JS 引擎复制运行时文件,对 Unity 和 Godot 分别调用编辑器导出 WebGL 和 Web,统一生成 `game/dist/build.json`。版本号绑定构建文件、平台和验收配置(如 `0.1.0+3fa9c1d27b40`)；Unity 生成物不保证逐字节可复现。
- `test` 用真实的 Chromium 打开构建产物,结果写 `game/qa/smoke.json`,截图放 `game/qa/shots/`。
- `package` 只打包「当前构建、且测试通过」的那一份,生成 zip 和 `release.json`。构建后手改过 `dist` 会被拒绝。

首次使用需要安装测试浏览器:

```bash
python3 -m playwright install chromium
```

空工程的 `test` 检查就绪、开始、暂停、恢复和带种子重置，允许纯色画面。实现玩法并关闭骨架标记后，测试恢复画面检查和操作验证。详见[骨架交付流程](ARCHITECTURE.md#工程模板与可玩版本)。

## JS 项目的静态检查

- 引用的脚本、图片、音频和数据文件都存在,大小写一致。
- 不请求外部网址,不含密钥,不使用符号链接。
- 文件名只用英文字母、数字和 `-` `_` `.`。
- `game.json` 字段齐全,版本号是 `主.次.修订`。
- 源码里有 `window.__GAME__` 契约。
- 单个文件超过 25 MB 时不通过,总体积超过 50 MB 时提示。

另外三个检查各管一块:

| 命令 | 查什么 |
|---|---|
| `data` | `game/` 下的策划 JSON:能解析、ID 不重复、地图尺寸对得上、解锁条件引用的关卡存在 |
| `systems` | `game/systems/architecture.json` 里启用了哪些系统;小游戏启用太多时提示 |
| `assets` | `game/assets/manifest.json` 与 `game/app/assets` 互相对得上,每条都有来源和授权,图片不超过 4096 像素 |

## `window.__GAME__` 契约

「试玩」页和浏览器测试都通过它读取状态和控制游戏。JS 骨架里的 `src/core/contract.js` 、Unity 的 WebGL 模板和 Godot 的 JavaScriptBridge 分别实现契约,改代码时不要删字段。

| 成员 | 含义 |
|---|---|
| `version` | 版本号 |
| `ready` | 素材载入完、可以开始时变成 `true`;JS 引擎 30 秒、Unity 和 Godot 120 秒内没有变就算测试失败 |
| `scene` | 当前场景名,如 `menu`、`play`、`over` |
| `paused` | 是否暂停 |
| `state()` | 返回普通 JSON 对象,供测试断言,如分数、生命、位置 |
| `start()` | 从菜单开始一局 |
| `reset(seed)` | 用给定随机种子重新开始 |
| `pause()` / `resume()` | 暂停和继续;在菜单里暂停不起作用 |

JS 随机数统一走 `src/core/rng.js`,Unity 使用 C# 可设种子的随机数,同一个种子要得到同一局,否则测试和数值模拟无法重现。

## 试玩脚本

不带 `--script` 时跑默认步骤:开始、左右移动、点一下、暂停、继续、重来。要测具体玩法,写 `game/qa/playtest.json`:

```json
{
  "steps": [
    {"call": "start"},
    {"press": "ArrowRight", "hold": 800},
    {"press": "Space"},
    {"expect": ["score", ">=", 1], "within": 3000},
    {"shot": "first-letter"},
    {"call": "reset", "args": [7]}
  ]
}
```

| 步骤 | 作用 |
|---|---|
| `{"wait": 毫秒}` | 等待 |
| `{"press": 键名, "hold": 毫秒}` | 按键 |
| `{"tap": [x, y], "hold": 毫秒}` | 点屏幕,坐标是 0–1 的比例 |
| `{"click": CSS 选择器}` | 点界面元素 |
| `{"call": "start\|reset\|pause\|resume", "args": []}` | 调用契约 |
| `{"expect": [字段, 比较符, 值], "within": 毫秒}` | 断言;字段可以写成 `player.hp` |
| `{"shot": 名称}` | 截图 |

以下任一情况算不通过:控制台报错、脚本异常、请求失败、可玩版本画面是纯色、页面超出视口、断言不成立。

`--view desktop|mobile` 只测一种尺寸，不写时覆盖项目选定的平台。新构建在签字和发布时需要同一份报告覆盖所有选定视口。双端项目单独调试后，应再运行一次不带 `--view` 的测试。`--perf` 另外记录三秒的帧时间。无头浏览器用软件渲染,**帧时间不代表真机表现**,只用来发现明显变慢。

## 工作流任务

`runs/dag.json` 由工具生成,不手写节点:

```bash
python3 code/game.py dag init          --project demo
python3 code/game.py dag apply-systems --project demo
python3 code/game.py dag expand        --project demo --dimension level
python3 code/game.py dag show          --project demo
```

- `init` 按项目的规模和来源取舍任务。不需要的任务标成 `skipped`,依赖视为已满足。
- `apply-systems` 在玩法系统架构定稿后运行,按启用的系统再取舍一次。
- `expand` 把「每关一份」的任务展开成具体的关卡。

## 试玩服务

控制台启动时会同时启动一个只读服务(默认端口 8662),与控制台不同源,所以游戏代码读不到控制台的数据。游戏页面不能访问外部网络。端口用 `GAMEAGENTS_PLAY_PORT` 修改,设为 `0` 时不启动。

## 签字前的检查

GH3(可玩灰盒)和 GH5(发布版)签字前,宿主会核对当前构建有没有通过浏览器测试,`dist` 有没有被改过。GH5 还要求发布包就是这一份构建。不满足时签不了字,全自动模式也一样。
