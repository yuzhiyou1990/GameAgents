<p align="center">
  <img src="docs/assets/readme/logo.png" alt="GameAgents" width="96" />
</p>

<h1 align="center">GameAgents</h1>

<p align="center">
  <strong>The open-source AI game studio.</strong>
</p>

<p align="center">
  Start with an idea or a novel. One creative agent follows the workflow and builds a web or desktop game. You playtest, review and sign off at the points that matter.
</p>

<p align="center">
  <a href="#quickstart"><strong>Quickstart</strong></a> &middot;
  <a href="#works-with"><strong>Works with</strong></a> &middot;
  <a href="https://gameagents.cc"><strong>Website</strong></a> &middot;
  <a href="README.zh-CN.md"><strong>中文</strong></a>
</p>

<p align="center">
  <a href="docs/assets/readme/console.jpg"><img src="docs/assets/readme/console.jpg" alt="The console: production stages on the left, the conversation with the creator in the middle, parallel tasks on the right" width="1000" /></a>
</p>

<p align="center"><sub>Screenshots show a demo project.</sub></p>

## From idea to playable game

|        | Step | What happens |
| ------ | ---- | ------------ |
| **01** | Create a project | Choose Web game or Native game, describe your idea or story, then select an engine, scope and platform. |
| **02** | Play the prototype first | Design → gameplay systems → levels → a playable greybox made of simple shapes. Find out whether it is fun before paying for art. |
| **03** | Finish and package | Art and audio → development → balancing → testing → a web or desktop ZIP. |

The workflow has up to six sign-off points: world and characters, concept and core loop, design freeze, playable greybox, art direction, release build. Greybox and release builds must pass tests for their target platform before sign-off.

## Features

- **Play page.** Launch desktop builds in a separate window. For web games, play inside the app, switch between desktop and phone sizes, watch frame rate and errors, rebuild and retest with one click.
- **Game engines.** Web projects support Canvas 2D, Phaser 3, Three.js, Unity WebGL and Godot Web. [Desktop projects](docs/native_game.md) support Unity 6, Godot 4 and Unreal Engine 5.
- **Real browser tests.** Each web test opens the build in Chromium, starts a game, plays, pauses, restarts and saves screenshots.
- **Design documents and levels.** Systems, levels, story and balance live as files in the project, and you can comment on each one.
- **Art and audio.** Choose a provider separately for images, 3D models, music, sound effects and speech. Every asset is registered with its source and licence.
- **Local game software.** Uses Blender, Unreal Engine, Unity and Godot when they are installed. You can make a complete web game without any of them.
- **Novel adaptation.** Turns the text into events, world and characters first, then into items, rules and levels.
- **Everything is a file.** Settings, prompts, code and test results stay on your computer. Open them, edit them, roll them back.

One creator runs the whole project and reads the matching guide (`SOUL.md`) and your enabled skills for each task. Independent jobs such as image or audio generation run in parallel. See [single-creator execution](docs/single_creator.md) (Chinese).

<a id="works-with"></a>

## Works with

You choose the coding engine and the generation providers. Each type is configured separately.

|                     | Supported |
| ------------------- | --------- |
| 🤖 **Engines**      | GameAgents (built in; uses a GameAgents account or a local OpenAI-compatible model) · Claude Code · Codex CLI · Kimi Code · Pi · OpenCode · Grok Build · Antigravity CLI |
| 🖼 **Images**       | GameAgents · OpenRouter · Volcengine · BytePlus · Fal · RunningHub · ComfyUI |
| 🎬 **Video**        | GameAgents · OpenRouter · Volcengine · BytePlus · Fal · RunningHub · ComfyUI |
| 🎙 **Speech**       | GameAgents · OpenRouter · Volcengine · ElevenLabs · MiniMax · ComfyUI |
| 🎵 **Music**        | Code-composed · GameAgents · OpenRouter · ElevenLabs · MiniMax · ComfyUI |
| 🔊 **Sound effects** | Code-generated · Openverse · ElevenLabs · Fal |
| 🌍 **World models** | World Labs Marble · HunyuanWorld (on your own GPU); command line only for now |
| 🛠 **Local software** | Blender · Unreal Engine · Unity · Godot |
| 📱 **Messaging**    | WeChat · Feishu · WhatsApp |

<sub>The console is available in 12 languages. <a href="docs/game_tools.md">docs/game_tools.md</a>.</sub>

## Screens

<table>
<tr>
<td align="center" width="50%"><a href="docs/assets/readme/play.jpg"><img src="docs/assets/readme/play.jpg" alt="Play page" /></a><br/><sub><strong>Play</strong>: run the current version and see its test results</sub></td>
<td align="center" width="50%"><a href="docs/assets/readme/workflow.jpg"><img src="docs/assets/readme/workflow.jpg" alt="Workflow" /></a><br/><sub><strong>Workflow</strong>: task status, dependencies and sign-offs</sub></td>
</tr>
<tr>
<td align="center"><a href="docs/assets/readme/design.jpg"><img src="docs/assets/readme/design.jpg" alt="Game design" /></a><br/><sub><strong>Game design</strong>: systems, levels, story and balance</sub></td>
<td align="center"><a href="docs/assets/readme/assets.jpg"><img src="docs/assets/readme/assets.jpg" alt="Art and audio" /></a><br/><sub><strong>Art and audio</strong>: style samples and the asset list</sub></td>
</tr>
</table>

<a id="quickstart"></a>

## Quickstart

You need Python 3.10 or later, FFmpeg and at least one engine. Node.js 22.12 or later is only needed to develop or package the desktop app.

```bash
git clone https://github.com/AgenticsWorld/GameAgents.git
cd GameAgents
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
python -m playwright install chromium
python apps/web/server.py
```

Open <http://127.0.0.1:8660>, then:

1. **Choose an engine.** If it is not installed or signed in, a guide opens.
2. **Set up generation providers** in ⚙️ Settings → Generation models. You can skip this while you only build a prototype.
3. **Create a project,** describe your idea, and reply to start once the creator has presented its plan.

Desktop builds will be listed on the [website](https://gameagents.cc) and the Releases page when they are published. GameAgents accounts always sign in at <https://gameagents.cc/account/>.

For unattended runs use `make run-auto`. Agents can then run any command, so only do this on a machine you trust.

## Repository layout

```text
agents/           Guides, task skills, workflow document and DAG
code/             Command-line tools: game.py (build and test), gametool.py (local software) and others
modules/          Web and desktop game toolchain, media and audio adapters
services/api/     Python API service
services/runtime/ Creator sessions, task queue, project services and providers
apps/web/         Console pages, static server and same-origin API proxy
apps/desktop/     Electron app
tests/            Regression tests
data/projects/    Game projects, not committed to Git
```

More: [web game toolchain](docs/web_game.md) · [local game software](docs/game_tools.md) · [workflow](agents/WORKFLOW.md) · [architecture](docs/ARCHITECTURE.md) (in Chinese) · [development guide](docs/DEVELOPMENT.md)

## Configuration and security

Settings and runtime state live in `data/.gameagents/`, projects in `data/projects/`. They can contain API keys, logs and your assets, and are never committed. By default the server only listens on `127.0.0.1` and agents run in `acceptEdits` mode. The play server has a different origin from the console: game code cannot read console data and cannot reach external sites.

Read [`SECURITY.md`](SECURITY.md) before you change the defaults, and never expose the console to the internet.

## Development

```bash
python -m pip install -e ".[dev]"
pytest
npm ci && npm test --workspace @gameagents/desktop
```

Tests that need FFmpeg or Chromium are skipped when those are missing. See [`CONTRIBUTING.md`](CONTRIBUTING.md).

## License

Copyright 2026 AgenticsWorld.

Licensed under the [GNU General Public License v3](LICENSE) (`GPL-3.0-only`). If you distribute this project or a modified version, you must release it under the same license with its source code, keep the copyright notices (including [`NOTICE`](NOTICE)) and mark your changes. There is no warranty. The games you make are yours; third-party libraries shipped with a game, such as Phaser and Three.js, keep their own licenses.

GameAgents grew out of the [VideoAgents](https://github.com/AgenticsWorld/VideoAgents) code base. Third-party components are listed in [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md); citation details are in [`CITATION.cff`](CITATION.cff). Third-party product names only describe available integrations and belong to their owners.

### Empty project templates

`python3 code/game.py init` creates an empty engine project. See the [scaffold handoff](docs/ARCHITECTURE.md#工程模板与可玩版本) for the transition from lifecycle checks to playable builds.

### Native game workflows

Choose **Native game** or **Web game** at project creation. Native Unity 6, Godot 4 and Unreal Engine 5 projects support scaffolding, editor/compile commands, target builds, native player smoke checks and packaging. Godot also supports Web export. Engine installations and matching export templates/SDKs are required. See [native workflow](docs/native_game.md).
