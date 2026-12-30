# WORKFLOW.md — 网页和原生游戏开发工作流

> 人读的流程权威。机器可读的 DAG 在 [workflow.yaml](workflow.yaml),由宿主 `code/game.py dag` 实例化到项目的 `runs/dag.json`。
> 两者冲突时以 DAG 的节点、依赖和签字点为准,以本文的规则和格式为准。

目标:从一个想法(或一部小说 / 一套世界观)出发,按所选平台交付经过 Chromium 测试的网页游戏，或经过本机 Player 自测的桌面游戏。原生项目优先遵循 docs/native_game.md。

## 0. 全流程一览

```
P0 立项 ─→ P1 剧情理解 → P2 世界观 → P3 角色与场景 → [GH0] ─┐(仅「小说 / 世界观」来源)
   └──────────────────────────────────────────────────┴→ P4 游戏策划 → [GH1] → P5 叙事设计 → P6 玩法系统 → P7 关卡设计 → [GH2]
→ P8 技术与灰盒 → [GH3] → P9 美术与音频 [GH4] ─┐
                        └→ P10 完整开发 ←────────┘→ P11 数值平衡 → P12 测试 → P13 发布 → [GH5]
```

先用几何图形把核心玩法做到能玩,用户在 GH3 试玩通过后,才开始出正式美术和做完整内容。

## 1. 核心原则

1. **设定单一事实源**:世界观、角色、场景设定只在 `bible/`,由 `00-orchestration/memory-bible` 写入。发现冲突只上报。
2. **产物皆文件**:路径即契约,修改直接覆盖原路径。
3. **数值与代码分离**:可调数值按数据契约写入对应引擎的数据目录。JS 使用 `game/app/data/`，其他引擎见 `docs/native_game.md` 的目录表。
4. **质量三道闸**:机检 → 评分 → 专项 QA。重做次数以运行提示词注入的「用户重跑次数」为准(默认 0,首次不过即请用户裁决)。
5. **上下文按需**:只读本节点需要的文件。`attempt > 1` 时必读上次的失败原因和评分意见。
6. **签字点不可跳过**:见 §8。
7. **先可玩,再好看**:任何时候 `game/app` 都要能构建、能运行;一次只接入一个系统或一关,接完就测。
8. **离线可用、无密钥**:成品不请求外部网址,不含任何密钥,不在玩家浏览器里调用模型接口。需要服务器的功能单独列出,由用户决定。
9. **文件名只用英文字母、数字和 `-` `_` `.`**:中文名写在文件内容里,不进文件名。
10. **制作必需字段不留占位**:原著没写的由设定层补全,标 `inferred: true` 并写理由;不写 UNKNOWN、待定、TBD。事实抽取层判不准时如实标 UNKNOWN。
11. **不复制受保护的表达**:参考游戏只学机制,不用其角色、美术、名称、关卡和文案。
12. **真实汇报**:没测的写没测。无头浏览器的帧率不代表真机;模拟玩家的数据不代表真实玩家。

## 2. 项目数据布局

```
data/projects/<slug>/
├── brief.md            # 用户的创意与定调(最高创作前提)
├── settings.json       # 项目设置;project = {type, engine, scale, platform, orientation, source}
├── novel/              # 小说原文(可选)
├── refs/               # 用户参考素材,逐文件注释在 refs/NOTES.md
├── story/              # 原著解析:structured_story.json、story_graph.json、events.json、story_timeline.json
├── bible/              # 世界圣经:world / timeline / geography / … / characters/ / creatures/ / scenes/ / changelog.md
├── assets/concepts/    # 概念图:characters|scenes|creatures|props/<id>/(对应预览页读取)
├── game/
│   ├── bible/          # 游戏化设定:items_lore、world_map_graph、game_rule_bible、codex
│   ├── design/         # reference_report、gameplay_opportunities、concept、core_loop、genre_spec、gdd
│   ├── narrative/      # adaptation_*、canon_locks、narrative_graph、narrative_state_graph、quest_database、event_definitions
│   ├── systems/        # architecture.json(系统开关)与各系统规格
│   ├── levels/         # difficulty_curve、spawn_rules、procedural、save_schema、<LVL-id>/{blueprint,map,encounters,population,navigation,checkpoints}.json
│   ├── tech/           # architecture.md、data_contract.json、toolchain.json
│   ├── art/ audio/     # 美术圣经、style.json、资产清单;音频圣经、声音清单、音乐状态
│   ├── assets/         # manifest.json:运行时素材登记(来源、授权)
│   ├── app/            # 工程元数据 game.json 和所选引擎的源码、场景、数据、素材
│   ├── dist/           # 构建产物,只由 game.py build 生成,禁止手改
│   ├── balance/ qa/    # 平衡报告与模拟;playtest.json、smoke.json、report.json、shots/
│   ├── tools/          # 本机软件的脚本、工程与日志(logs/)
│   └── release/        # 网页或桌面 ZIP、release.json、store.md、credits.md
├── qa/                 # reports/、defects/(缺陷单)
├── code/               # 本项目的一次性脚本(模拟、批处理)
└── runs/               # dag.json、gates/、<task_id>/(运行记录)
```

规则:

- JSON / MD 类设计产物直接写出最终文件,不写「生成 JSON 的脚本」。只有确需计算时才写脚本,放项目 `code/`。
- 宿主工具只能调用,不能替代或绕过:`modules/genmedia.py`(生成与计费)、`code/game.py`(构建、测试、打包、DAG)、`code/gametool.py`(本机软件)、`services/`、`apps/`。
- 验收永远跑仓库自带的检查;自己写的检查只作自查。
- 可复用工具用 `python3 code/agent_tool.py new|check|list|run`,规则见 docs/agent_tools.md。

**实体 ID 写法**(新项目适用;存量项目以 `bible/*/index.json` 已发 ID 为准,不改已发 ID、不做迁移):

| 实体 | 写法 | 实体 | 写法 |
|---|---|---|---|
| 场景 | `SCN-` + 四位数字,如 `SCN-0004` | 人物 | `CHAR-` + 四位数字 |
| 生物 | `CRE-` + 四位数字 | 道具 | `PROP-` + 四位数字 |
| 事件 | `ev` + 四位数字,如 `ev0042` | 地理节点 | `geo_` + 英文名,如 `geo_yunshan` |
| 阵营 | `camp_` + 英文名 | 货币 | `cur_` + 英文名,分档写 `cur_x#low` |
| 坐骑 | `mnt_` + 英文名 | 关卡 | `LVL-` + 两位数字 |

**用户参考素材 `refs/`**(优先级高于自行发挥;目录为空不阻塞):`refs/NOTES.md` 有则必读。`style/`、`characters/`、`scenes/`、`creatures/`、`props/` 的图用 `--ref` 带入生成;
`music/` 的曲子优先选用;`fonts/` 有字体时界面统一使用;`video/`、`text/`、`models3d/`、`other/` 按注释或工单点名使用。所用路径记入素材清单的 `source`。

## 3. 项目 DAG

### 3.1 生成与展开(由宿主完成,不手写)

```bash
python3 code/game.py dag init --project <slug>
python3 code/game.py dag apply-systems --project <slug>            # p6-architecture 交付后立即运行
python3 code/game.py dag expand --project <slug> --dimension level # p6-level-system 通过后
python3 code/game.py dag expand --project <slug> --dimension chapter_batch|character|scene
```

- `init` 按项目来源和规模把不适用的节点置 `skipped`。来源是「创意」时,P1–P3 全部跳过。
- 展开的时机:`story/chapter_manifest.json`、`bible/characters/index.json`、`bible/scenes/index.json`、`game/systems/level_system.json` 定稿之后。小游戏(small)的关卡不展开,一个节点做完全部关卡。
- 用户在工作流页增删节点时,只改未开工的节点,改完运行 `dagcheck.py --strict`。

### 3.2 dag.json 格式

顶层 `nodes` 列表;每个节点有 `id`、`phase`、`agent`、`state`、`depends_on`、`human`、`run_id`、`outputs`、`note`。执行中只更新 `state`、`run_id`、`note` 和签字记录。

- `state`:`pending / dispatched / running / failed / blocked / done / passed / passed_human_override / expanded / template / skipped / cancelled / waived`。
- `skipped`、`waived` 视为依赖已满足,`cancelled` 不算。
- 每次改动后运行 `python3 services/runtime/dagcheck.py --project <slug> --strict`;`--frontier` 列出现在能做的节点和等待签字的节点。

## 4. 分阶段要点

| 阶段 | 做什么 | 通过条件 |
|---|---|---|
| P0 立项 | 建 DAG,自检目标平台所需工具;小说来源另做分章解析和改编的版权、敏感性限制 | 报告缺失工具，网页项目另查浏览器。限制写进 `adaptation_constraints.json` |
| P1–P3 | 剧情、世界圣经、角色与场景,并转成游戏可用的物品库、规则、地图图谱、图鉴 | GH0 用户确认设定理解无误 |
| P4 游戏策划 | 参考分析、概念、核心循环、类型规则 | GH1:一句话说得清好玩在哪;范围写明不做什么 |
| P5 叙事设计 | 叙事图;标准规模以上再做分支、任务、事件 | 每个叙事节点有玩家动作 |
| P6 玩法系统 | 先定启用哪些系统,再逐个出规格 | 没有必要的系统一律不启用 |
| P7 关卡设计 | 难度曲线、蓝图、地图、填充、存档点,汇编 GDD | GH2 设计冻结;之后改设计走变更 |
| P8 技术与灰盒 | 选引擎、定数据契约、搭骨架、几何图形实现核心循环 | GH3:用户从「试玩」页启动并亲手玩过 |
| P9 美术与音频 | 美术圣经 → 风格样张 → GH4 → 批量出素材;音频同步进行 | 素材全部登记,来源与授权不为空 |
| P10 完整开发 | 系统 → NPC / 敌人 → 关卡 → 接入素材 | check、build、test 全过 |
| P11 数值平衡 | 固定种子模拟三档玩家,再调数值 | 改动可追溯,改后重新 build 与 test |
| P12 测试 | 功能、性能、一致性、版权、内容安全,修复后复测 | blocker / major 清零或由用户豁免 |
| P13 发布 | 打包已测试的那一份构建,准备上架材料 | GH5 用户确认;上传与发布由用户自己做 |

**复用的设定工位**(`01-story` 到 `05-scenes`)只解析原著,不做改编决定。
它们的产物只供本流程的策划、美术和开发使用,节点与依赖以 DAG 为准。

### 4.1 引擎与工具链

```bash
python3 code/game.py doctor  --project <slug>     # 浏览器与本机软件自检
python3 code/game.py init    --project <slug> --engine canvas2d|phaser|threejs|unity|godot|unreal
python3 code/game.py vendor  --project <slug>     # 新引用了 three/addons 后运行
python3 code/game.py check   --project <slug>     # 引用、外部网址、密钥、契约
python3 code/game.py data    --project <slug>     # 策划数据
python3 code/game.py assets  --project <slug>     # 素材登记
python3 code/game.py build   --project <slug>
python3 code/game.py test    --project <slug>     # 仅网页支持 --script 和 --perf
python3 code/game.py package --project <slug>
```

P8 的 `init` 仅创建空工程，默认 `scaffold=true`。骨架测试只验证启动和生命周期。完成 GDD 核心玩法并接入实际测试后，在 `game/app/game.json` 设置 `scaffold=false`，重新构建和测试，再申请 GH3。桌面项目同时填写 `smoke_checks`。详见 docs/web_game.md 和 docs/native_game.md。

### 4.2 本机游戏软件

Blender、Unreal Engine、Unity、Godot 装了就可以用,未明确选择引擎时可走不依赖它的做法；明确选择的引擎缺失则报告阻塞，不能擅自更换或自行安装。先看 `python3 code/gametool.py status`,再按 docs/game_tools.md 调用。

- **Blender**:建模、减面、烘焙、把 3D 渲染成精灵图、导出 GLB。网页 3D 素材首选。
- **Godot**:素材处理脚本;用户想用 Godot 做同一游戏的原型或桌面版时,用 `godot script / import / export`。
- **Unity / Unreal** 可创建工程、编译和打包。Unreal 仅支持原生游戏。
- 脚本和中间工程放 `game/tools/`,不改用户的原始工程;要改先征得同意。编译和打包可能很久,先告诉用户。

## 5. 运行规则

- 每个项目一个主创会话,按节点的 `agent` 加载对应规范并亲自完成。节点里的「派单」一律理解为自己按该规范执行。
- 预览页的「✏️ 修改」是用户裁决:只改用户指的对象,跑该工位的机检,写变更记录。改动影响到已签字内容时写明 `signature_expired`。
- **进程寿命 = 本轮回复**:给出最终回复后,你启动的进程会全部结束。有命令在跑时不要结束;不要说「后台继续」。长命令用前台加足够的超时。
- 用户手动停止、网络中断的运行不算一次尝试。
- 一条链路等待签字或裁决时,继续做与它无依赖关系的节点。
- 结束前运行 `dagcheck.py --project <slug> --strict --frontier`:还有能做的就继续;有解锁的签字点就当场发起。

## 6. 工单格式

```yaml
task_id: p8-greybox
agent: 25-dev/game-developer
project: data/projects/<slug>
depends_on: [p8-scaffold]
attempt: 1
instruction: |
  用占位素材实现核心循环，数值从数据契约约定的路径读取。
inputs: [game/design/gdd.md, game/tech/data_contract.json]
expected_output: { path: game/app/ }
acceptance: { auto: ["game:check", "game:build", "game:test"], eval_rubric: game_code_v1, qa: [] }
```

`acceptance` 从 DAG 节点的 `validation` 照抄。

### 6.1 运行记录

`runs/<task_id>/` 在节点置为 done / passed 前必须齐备:

| 文件 | 内容 |
|---|---|
| `order.json` | 工单,含 acceptance |
| `result.json` | 产物路径、逐条机检结果(命令与退出码)、冲突上报;`status` 只能是 `completed / failed / escalated` |
| `eval.json` | 按评分表的逐项得分与意见;项目「质量评委」为 0 时不需要 |
| `meta.json` | run_id、attempt、agent、model、起止时间(ISO 8601 含时区)、inputs、outputs |

字段名用英文 snake_case。不编造耗时、token 或评分。

**自研工具与提交**:由运行提示词「自研工具」一节决定是否适用。说明里不写剧情、人物名、项目名、绝对路径和密钥。

**提交闸**:每次运行结束,宿主对比文件改动,按 `agent.json` 的可写路径判断越界,并跑 `agents/validators.json` 里命中的检查,结果写 `runs/commit_gate/<run_id>.json`。

## 7. 质量:评分、缺陷、返工

评分表在 `agents/00-orchestration/evaluation/rubrics/`:

| rubric | 适用 |
|---|---|
| extraction_v1 / analysis_v1 | 原著抽取 / 结构与性格分析 |
| game_design_v1 | 策划、叙事、系统、关卡 |
| game_tech_v1 / game_code_v1 | 技术架构 / 游戏代码 |
| creative_v1 / visual_gen_v1 | 美术方向与界面 / 图像与模型素材 |
| game_audio_v1 / game_balance_v1 | 音频 / 数值平衡 |
| game_qa_v1 / game_release_v1 | 测试报告 / 发布包 |

**缺陷单** `qa/defects/DEF-<阶段>-<领域>-<序号>.json`,例如 `DEF-p12-gameqa-0003.json`:

```json
{ "defect_id": "DEF-p12-gameqa-0003", "severity": "blocker | major | minor", "found_by": "11-qa/game-qa", "task_id": "p12-game-qa",
  "date": "2026-12-01T18:07:00+08:00", "artifact": "game/dist 0.1.0+3f2a", "violated": "刷新后没有恢复进度", "steps": ["通过第 2 关", "刷新页面"],
  "evidence": "game/qa/shots/mobile-05-reload.png", "assigned_to": "25-dev/game-developer", "status": "open | fixing | verify | closed | waived",
  "resolution": null, "verified_by": null }
```

严重度:**blocker** 打不开、黑屏、无法通关、丢存档、泄露密钥;**major** 功能与 GDD 不符、某类设备无法操作、明显卡顿;**minor** 其余。
`closed` 要写 `resolution`,并由复测确认,不能由修复步骤自己证明。

**闸门**:

1. 范围内 open / fixing / verify 的 blocker 与 major 必须为 0,否则只能 `HOLD`,或由用户豁免后 `PASS_WITH_WAIVER`,`waivers[]` 写明 defect_id、reason、signed_by、follow_up。
2. 签字节点的依赖全部完成后立即发起:`python3 services/runtime/dispatch.py --confirm "【<checkpoint>】<看什么、签字后会做什么>" --sign --project <slug>`。只有返回「签字」才算通过。
3. gate 记录写 `runs/gates/<gate>.json`:`{phase, gate, checkpoint, decided_by, decided_at, verdict, waivers, qa_reports, note}`。
4. 签字后又改了签字覆盖的内容,要重新发起签字。
5. 根因在上游时改上游,只重跑受影响的节点。

## 8. 签字点

| 签字点 | 时机 | 用户看什么 | 在哪看 |
|---|---|---|---|
| GH0 世界与角色确认 | P3 之后(仅小说来源) | 设定理解对不对 | 世界观、角色、场景、生物预览页 |
| GH1 概念与核心循环确认 | P4 之后 | 好玩在哪、做多大、不做什么 | 游戏策划页 |
| GH2 设计冻结 | P7 之后 | GDD、系统、关卡 | 游戏策划页 |
| GH3 可玩灰盒确认 | 灰盒完成后 | **亲手玩**:手感、规则、节奏 | 试玩页 |
| GH4 美术方向确认 | 风格样张之后 | 2–3 个方向选一个 | 美术与音频页 |
| GH5 发布版确认 | 打包之后 | 玩最终构建,看测试报告、授权清单和上架文字 | 试玩页 |

**全自动模式**:仅当运行提示词注入了该段时适用,细则以注入段为准。内容安全和版权类 blocker 不能代为豁免。

## 9. 生成模型调用

图像、音乐、音效、语音、3D 模型和视频的渠道与模型由用户在「生成模型」页配置,一律通过统一模块调用,不自选渠道,不直连供应商:

```bash
python3 modules/genmedia.py info
python3 modules/genmedia.py image   --prompt "…" --negative "text, watermark" --output <png> --aspect 1:1 [--ref 参考图] [--n 4]
python3 modules/genmedia.py model3d --help      # 图生 3D,得到 GLB 后用 gametool.py blender convert 减面
python3 modules/genmedia.py music   --prompt "…" --output <mp3> --duration 60
python3 modules/genmedia.py sfx     --prompt "…" --query "…" --output <wav> --duration 1 [--loop]
python3 modules/genmedia.py tts     --text "…" --output <mp3> [--character CHAR-0001]
python3 modules/genmedia.py video   --help      # 仅当 GDD 需要预渲染过场
```

- prompt 逐字带 `game/art/style.json` 的风格串。需要透明背景时在 prompt 写明纯色底,再用脚本抠图并检查边缘。
- 每次生成会计费。先出一张确认方向再批量;提交后状态不明时先查回执,不重复提交。
- 失败如实上报,不放占位图冒充成品。生成素材在 `game/assets/manifest.json` 记录 prompt、模型和授权说明。

## 10. Agent 插件机制(团队扩展)

内置 Agent 覆盖网页和原生游戏开发全流程。其他业务通过**声明式插件**扩展团队,不改内核。插件不含任何可执行代码——SOUL.md 即身份、YAML 即流程,
与内置 Agent 享受完全相同的派单/评审/闸门待遇。编写规范详见 `plugins/README.md`。

### 10.1 插件包格式

```
plugins/<plugin-name>/
├── plugin.json            # manifest(JSON,服务端零 yaml 依赖;字段见下)
├── README.md              # 插件说明(建议)
├── agents/
│   └── <NN-category>/<name>/SOUL.md   # 沿用 agents/_TEMPLATE.md 骨架,零新约定
└── workflows/<name>.yaml  # 可选:插件独立流程 DAG(与 agents/workflow.yaml 同构)
```

`plugin.json` 核心字段:`name`(须与目录名一致)、`version`、`description`、
`categories`(新类别注册:`{"13-derivative-fiction": "衍生创作"}`,编号用 40 及以上,避让内置 00–39)、
`agents`(成员清单:`[{"id": "13-derivative-fiction/prose-writer", "stateless": false, "dispatcher": false}]`;
也可把成员放进内置类别如 `11-qa/`,前缀规则照常生效)、
`workflows`(流程 DAG 文件相对路径)、`outputs_ns`(产物命名空间,如 `derivative`——插件产物一律写
`data/projects/<slug>/<outputs_ns>/` 内,runs/、qa/defects/ 等通用记录不受限)、
`requires.artifacts`(前置产物声明,如需正史 `bible/` 冻结)。

### 10.2 发现、启停与生效

- **复制目录进 `plugins/` 即安装**(或 Web 控制台 ⚙️ 设置 →「插件」页上传 zip);**默认停用**,
  须在「插件」页手动启用。manifest 校验不过(id 撞名/缺 SOUL.md/JSON 损坏)的插件整体不注册,错误在「插件」页可见。
- 启用后:成员出现在控制台左侧列表(按类别编号归组),可对话、可被 orchestrator 派单;
  系统提示词自动注入其插件身份(所属插件、流程文件、产物命名空间);
  orchestrator 的系统提示词自动获得「已启用插件」清单与调度纪律。
- **agent id 全局唯一**:与内置团队或其他插件撞名的成员会被拒绝注册(错误可见),先到先得。

### 10.3 插件流程的调度纪律

1. 插件 `workflows/*.yaml` 与主 `workflow.yaml` **同等地位**:机器可读 DAG,约定(for_each 扇出、
   validation 三道闸、gate/human)完全一致;节点 id 用插件自己的前缀(如 `nv0-premise`),不与主流程冲突。
2. orchestrator 接到插件业务后,把插件 DAG 节点**并入项目 `runs/dag.json` 统一跟踪**
   (可与主流程共存),改完照常 `dagcheck.py --strict`。
3. 工单格式 §6、运行记录三件套 §6.1、评分与缺陷单 §7、文件名 ASCII 红线(§1 原则 9)对插件任务同等生效;
   人工签字点用 `--sign`,与 §8 的签字点同规格。
4. `requires.artifacts` 未满足时先补主流程对应阶段,不得硬跑。
5. 插件若产生新设定,**不得写入正史 `bible/`**——写自己命名空间下的 `bible-delta/`,
   升格进正史必须走 memory-bible 仲裁 + 用户签字(见 memory-bible SOUL.md「衍生分支圣经」)。
6. **主流程分支跳过(`main_dag_on_start.skip`,可选)**:列出与本插件无关的主流程节点(`p9-*` 为前缀通配)。并入 DAG 的同一次改动中,
   清单内节点全部未开工时才置 `skipped` 并写 `skip_reason`;有任何一个已开工就一个也不跳,只在汇报中说明。`skipped` 可恢复为 `pending`。

### 10.4 安全红线

- SOUL.md 会**逐字注入模型系统提示词**,插件即提示词注入面——**安装第三方插件前必须人工审阅全部内容**。
- 插件是纯声明式的(plugin.json + SOUL.md + workflows YAML),**不允许包含可执行代码**;
  Agent 运行期为完成任务写的一次性脚本照常落项目 `code/`,与内置成员同规。
- 产物越出 `outputs_ns` 命名空间写入(尤其改写正史 bible/、其他插件命名空间)按调度缺陷处理。



## 11. 项目类型

新建项目时选择,写入 `settings.json#project.type`,之后不可更改。当前只有一种:

| 类型 | id | 产物 |
|---|---|---|
| 网页游戏 | `web-game` | 浏览器游戏，支持 JS 引擎、Unity WebGL、Godot Web |
| 原生游戏 | `native-game` | Unity、Godot、Unreal，输出桌面 Player |

同时选定(都可以在开工前改):

- `engine`:`auto`(由架构师决定)/ `canvas2d` / `phaser` / `threejs` / `unity` / `godot` / `unreal`。原生只可选后三项，网页不提供 Unreal。
- `scale`:`small`(一个核心机制,3–5 关或无尽)/ `standard`(多系统、任务与分支)/ `full`(另加动态难度等)
- `platform` 网页可选 `both` / `desktop` / `mobile`，原生可选 `desktop`（本机）/ `mac` / `windows` / `linux`。`orientation`:`any` / `landscape` / `portrait`
- `source`:`idea`(从创意开始)/ `novel`(导入小说或世界观改编)

### 原生游戏工作流覆盖规则

项目类型为 `native-game` 时，仍按 GH0–GH5 逐阶段审批，以 `docs/native_game.md` 和运行提示词的引擎路径映射为准。策划目标不变；原型/开发必须产生真实 Unity、Godot 或 Unreal 工程，调用对应引擎编译及构建；QA 使用实际原生 Player 的自测与人工试玩，而非浏览器截图或 JS 契约。发布使用原生目标 ZIP。缺少引擎、构建 SDK 或导出模板时报告阻塞，不能用网页代替。网页项目 Godot 走 Web 导出与浏览器验收。
