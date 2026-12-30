# 本机游戏软件:Blender、Unreal Engine、Unity、Godot

主创可以用命令行调用你电脑上已经装好的游戏开发软件。JS 网页项目无需安装这些软件。明确选择 Unity、Godot 或 Unreal 时，编译和导出需要对应编辑器与目标模块。GameAgents 不会替你安装、登录或激活任何软件。

在「设置 → 游戏开发工具」里可以看到检测结果、填写路径、停用某个软件,或者测试它能不能启动。同样的信息也可以用命令查看:

```bash
python3 code/gametool.py status
```

所有命令都把日志写到 `data/projects/<项目>/game/tools/logs/`。退出码:`0` 成功,`1` 失败。这些软件的脚本出错时常常仍以 0 退出,所以工具还会检查日志里的报错。

相对路径按运行命令时所在的目录解析。`--` 后面的参数原样传给脚本。`--timeout <秒>` 可以改超时;超时后会结束整个进程组。

## Blender

用来建模、减面、烘焙、把 3D 渲染成精灵图、导出 GLB。

```bash
python3 code/gametool.py blender convert --project demo --in crate.fbx --out data/projects/demo/game/app/assets/models/crate.glb --ratio 0.4
python3 code/gametool.py blender script  --project demo --file data/projects/demo/game/tools/make_lantern.py -- --seed 7
```

- `convert` 支持 blend、fbx、obj、glb、gltf、stl、ply、usd,输出固定为 GLB。`--ratio` 是减面后保留的比例。
- `script` 不带 `--blend` 时从空场景开始,不读你的启动文件和插件。

## Godot

用来处理素材、跑 GDScript,或者把用户的 Godot 工程导出成网页版和桌面版。需要 Godot 4。

```bash
python3 code/gametool.py godot import --project demo --godot-project path/to/project
python3 code/gametool.py godot script --project demo --godot-project path/to/project --file data/projects/demo/game/tools/bake.gd
python3 code/gametool.py godot export --project demo --godot-project path/to/project --preset Web --out out/web/index.html
```

- 脚本要继承 `SceneTree` 或 `MainLoop`,结束时调用 `quit()`,否则会一直等到超时。
- 第一次使用工程前先 `import`,否则素材还没有导入。
- 导出前要在 Godot 里装好同版本的导出模板(编辑器 → 管理导出模板),并在工程里建好导出预设。
- Godot 导出的网页版若启用了多线程,需要网站返回跨源隔离的响应头。

## Unity

用来跑编辑器脚本、处理素材和做 WebGL 构建。

```bash
python3 code/gametool.py unity method --project demo --unity-project path/to/project --method BuildTools.WebGL
```

- 只装 Unity Hub 不够,还要在 Hub 里安装编辑器并激活许可证。
- 工程写明了编辑器版本,只会用同一个版本打开。找不到就停下,不会升级你的工程。
- WebGL 构建需要在 Hub 里给编辑器添加 WebGL Build Support 模块。
- `--method` 是工程里 `Editor` 目录下的静态方法。

## Unreal Engine

用来处理场景和素材,或者打包桌面版。**Unreal Engine 5 不能导出网页版。**

```bash
python3 code/gametool.py unreal script  --project demo --uproject path/Game.uproject --file data/projects/demo/game/tools/export.py
python3 code/gametool.py unreal package --project demo --uproject path/Game.uproject --out out/desktop --platform Mac
python3 code/gametool.py unreal remote  --project demo --path /remote/object/call --body '{"objectPath": "…"}'
```

- `script` 需要工程启用 Python Editor Script Plugin。第一次打开工程会编译着色器,可能要很久。
- `remote` 连接已经打开的编辑器,需要启用 Remote Control API 插件。只连本机 `127.0.0.1`。

## 使用规则

- 先看 `status`,可用才用。没装或被停用时换不依赖它的做法,不要求用户必须安装。
- 脚本和中间工程放 `game/tools/`。不改用户的原始工程,要改先征得同意。
- 编译和打包可能很久,先告诉用户再开始。
- 网页游戏用到的成品放进 `game/app/assets/`,并在 `game/assets/manifest.json` 登记来源。

## 已验证到什么程度

| 软件 | 状态 |
|---|---|
| Blender | 已在 macOS 上用 5.2 真实运行:启动、转换、减面 |
| Unreal Engine | 已覆盖工程生成与缺少工具时的报错。UE5 编译和打包仍需实测 |
| Unity | 已验证编辑器导入，完整 Player 构建与运行仍需实测 |
| Godot | 已用 4.7.2 验证导入、场景、PCK 自测及 macOS 应用导出和 Player 自测。Web 和其他桌面平台仍需匹配的模板并单独验证 |
