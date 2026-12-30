# agents/ — 网页游戏开发团队

103 份专业规范,19 个类别。每个目录下的 `SOUL.md` 定义职责、输入输出、工单格式与质量标准;`agent.json` 定义可写路径。
一个项目由同一个主创会话按 DAG 节点依次加载规范并完成。

- **流程权威**:`WORKFLOW.md`(人读)/ `workflow.yaml`(机器读,由 `code/game.py dag` 实例化)
- **项目数据**:`data/projects/<slug>/`(布局见 WORKFLOW.md §2)

## 目录结构(实际依赖以 DAG 为准)

| 目录 | 类别 | 数量 | 成员 |
|---|---|---|---|
| `00-orchestration/` | 调度层(贯穿全程) | 4 | evaluation, memory-bible, reviser, workflow-orchestrator |
| `01-story/` | 原著剧情解析(小说来源) | 4 | event, novel-parser, story-structure, timeline-story |
| `02-worldbuilding/` | 世界设定(小说来源) | 9 | culture, dictionary, economy, geography, magic-cultivation, political, religion, timeline, world |
| `03-characters/` | 角色设定 | 7 | appearance, character-growth, character-manager, dialogue-style, personality, relationship, voiceprint |
| `04-creatures/` | 生物设定 | 2 | creature, mount |
| `05-scenes/` | 场景设定 | 2 | environment, scene |
| `06-art/` | 画布修图 | 2 | canvas-motion, image-retouch |
| `11-qa/` | 审核与测试 | 8 | character-consistency-qa, content-safety, copyright, game-qa, logic-qa, performance-qa, timeline-qa, world-consistency-qa |
| `20-world-ext/` | 设定转游戏规则 | 4 | item-lore, lore-codex, rule-formalizer, world-map-graph |
| `21-narrative/` | 叙事设计 | 5 | adaptation-strategy, branching-narrative, event-design, narrative-designer, quest-design |
| `22-design/` | 游戏策划 | 5 | core-loop, game-concept, genre-design, opportunity-mining, reference-analysis |
| `23-systems/` | 玩法系统 | 16 | achievement, ai-gameplay, character-progression, combat-system, crafting, economy, gameplay-systems-architect, inventory, item-system, level-system, player-control, puzzle-design, reward-system, skill-system, social-system, tutorial |
| `24-level/` | 关卡设计 | 9 | checkpoint, content-population, difficulty-curve, encounter-design, level-designer, map-layout, navigation, procedural-generation, spawn-system |
| `25-dev/` | 技术与开发 | 2 | game-developer, web-game-architect |
| `26-npc/` | NPC 与敌人 | 4 | ai-director, dynamic-dialogue, enemy-ai, npc-runtime |
| `27-art/` | 美术 | 7 | art-director, character-concept, creature-design, environment-concept, prop-design, ui-visual, visual-style |
| `28-audio/` | 音频 | 6 | adaptive-music, ambience, audio-director, music, sound-effect, voice |
| `29-release/` | 发布 | 1 | web-release |
| `30-balance/` | 数值平衡 | 7 | combat-balance, economy-balance, exploit-detection, game-balance, progression-balance, reward-balance, simulation |

## SOUL.md 统一结构

每份 SOUL.md 按同一骨架撰写,保证 orchestrator 可以机械地定位信息:

1. **我是谁** — 类别、流水线阶段、一句话使命
2. **职责** — 具体做什么
3. **不做什么(边界)** — 防止与相邻 Agent 抢活
4. **输入 / 输出** — 来源、产物路径、格式要点
5. **接受的工作指令** — 工单字段 + 示例
6. **质量标准(DoD)** — 机检项 + 评分 rubric 维度
7. **校验与返工** — 谁验收、不过怎么办
8. **上下游协作** — 上游、下游、需对齐的伙伴

## agent.json、机检登记表与 SOUL 精简版(2026-12-10)

权限、事务、验收、撤销由宿主机制保证,不靠 SOUL 里的禁令(`docs/commit_gate.md`):

- **`<成员目录>/agent.json`** — 该成员的可写路径 `writes`(相对项目目录的 glob:`**` 跨目录,`*` / `?` 不跨),可选 `dispatch: true`(可写 `runs/dag.json`、`runs/gates/**`)、`tools`(本工位的宿主工具,精简版 SOUL 启用时列进运行提示词)。全员另可写 `runs/**`、`code/**`、`qa/defects/**`。由 `python3 scripts/gen_agent_manifests.py --write` 按 SOUL「输出」表与运行历史生成(`--report` 只回测覆盖率);带 `_generated` 键的会被重新生成覆盖,手改后删掉该键。没有 `agent.json` 的成员不判越界。
- **`validators.json`** — 产物路径 → 宿主只读机检。运行结束时提交闸按本次改动命中的条目执行,永远跑仓库自带的脚本。只登记只读、退出码 0 = 通过的机检。
- **`<成员目录>/SOUL.slim.md`**(试点,默认不启用)— 只写三节:目标、工具、数据标准。启用后该成员的身份文本改读它,可写路径与验收机检由宿主按上面两份文件生成附在后面;原 `SOUL.md` 不动,关掉即回到原文。开关:`state.json` 的 `soul_slim_agents`(成员 id 列表,`POST /api/v1/config/agent-advanced`)或环境变量 `GAMEAGENTS_SOUL_SLIM`(逗号分隔的成员 id,`all` = 全部有精简版的成员)。现有试点:`05-scenes/lighting`、`08-video-gen/shot-plates`、`11-qa/timeline-qa`。

## 演进约定

- 新增 Agent:建目录 + SOUL.md + agent.json(可写路径),并在 `workflow.yaml` 挂上任务节点,更新本表。
- 修改职责边界:同时改双方 SOUL.md 的「不做什么」,避免真空或重叠。
- rubric 演进:存放于 `00-orchestration/evaluation/rubrics/`,版本号后缀(`_v2`)。

## 插件扩展

40 及以上的编号留给插件,格式见 WORKFLOW.md §10 与 `plugins/README.md`。
