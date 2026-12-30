"""项目类型:新建项目向导第一步选择,决定项目走哪条流程 DAG。

支持 web-game（网页游戏）与 native-game（原生游戏），共用阶段 DAG 并按引擎映射交付路径。
新增类型时在 TYPES 加一条,并提供对应的工作流文件和建项目设置。
类型存 settings.json#project.type,建项目时写定,之后不可改;缺失时按默认类型处理。
"""
from __future__ import annotations

from pathlib import Path

DEFAULT = "web-game"
# 影视类型的标识。GameAgents 不提供这个类型,只供共用模块判断「这是影视专用逻辑」时比较。
FILM = "film"

TYPES: dict[str, dict] = {
    "native-game": {
        "label": "原生游戏", "icon": "🧊", "workflow": "agents/workflow.yaml", "doc": "docs/native_game.md",
        "gates": "GH0–GH5", "first_node": "p0-init",
    },
    "web-game": {
        "label": "网页游戏", "icon": "🎮", "workflow": "agents/workflow.yaml", "doc": "docs/web_game.md",
        "gates": "GH0–GH5", "first_node": "p0-init",
    },
}

ENGINE_LABELS = {"auto": "由架构师决定", "canvas2d": "Canvas 2D(轻量 2D)", "phaser": "Phaser 3(2D 引擎)", "threejs": "Three.js(3D)", "unity": "Unity 3D (Unity 6)", "godot": "Godot 4", "unreal": "Unreal Engine 5"}
SCALE_LABELS = {"small": "小游戏(一个核心机制,3–5 关或无尽)", "standard": "标准(多系统、任务与分支)", "full": "完整(另加动态难度等)"}
PLATFORM_LABELS = {"both": "桌面和手机", "desktop": "桌面浏览器", "mobile": "手机浏览器", "mac": "macOS", "windows": "Windows", "linux": "Linux"}
ORIENTATION_LABELS = {"any": "横竖屏都支持", "landscape": "横屏", "portrait": "竖屏"}
SOURCE_LABELS = {"idea": "从创意开始", "novel": "由小说 / 世界观改编"}


def normalize(value) -> str:
    v = str(value or "").strip()
    return v if v in TYPES else DEFAULT


def infer(project_dir: Path) -> str:
    return DEFAULT


def settings(block, strict: bool = True) -> dict:
    """建项目时的游戏设置;strict 时非法值抛 ValueError。"""
    from modules import game
    return game.settings(block, strict=strict)


def resolve(saved, project_dir: Path) -> dict:
    """settings.json#project 段规范化:{"type", engine, scale, platform, source, orientation}。"""
    block = saved if isinstance(saved, dict) else {}
    return {"type": normalize(block.get("type")), **settings(block, strict=False)}


def label(type_id: str) -> str:
    return TYPES[normalize(type_id)]["label"]


def describe(block: dict) -> list[tuple[str, str]]:
    b = settings(block, strict=False)
    block = block if isinstance(block, dict) else {}
    return [("引擎", ENGINE_LABELS[b["engine"]]), ("规模", SCALE_LABELS[b["scale"]]), ("平台", "本机桌面" if block.get("type") == "native-game" and b["platform"] == "desktop" else PLATFORM_LABELS[b["platform"]]),
            ("屏幕方向", ORIENTATION_LABELS[b["orientation"]]), ("来源", SOURCE_LABELS[b["source"]])]


def prompt_section(block: dict, proj_rel: str, project: str) -> str:
    """提示词里的项目类型与工具链。"""
    t = TYPES[normalize((block or {}).get("type"))]
    b = settings(block, strict=False)
    lines = [f"\n\n## 项目类型:{t['label']}",
             f"- 流程 DAG `{t['workflow']}`,工具链说明 `{t['doc']}`,本机游戏软件说明 `docs/game_tools.md`"]
    lines += [f"- {k}:{v}(`{key}`)" for (k, v), key in zip(describe(block), (b["engine"], b["scale"], b["platform"], b["orientation"], b["source"]))]
    lines += [
        f"- `runs/dag.json` 由宿主生成:`python3 code/game.py dag init --project {project}`,之后用 `dag apply-systems` 与 `dag expand`,不手写节点",
        f"- 工程位于 `{proj_rel}/game/app/`。交付可玩版本时依次执行 check、build、test。只有 build 写入 game/dist/。",
        "- init 生成空工程。完成核心玩法和测试接入后，开发者将 game/app/game.json 的 scaffold 设为 false，再重新构建测试。骨架不能签字或发布。",
        "- 用 `python3 code/gametool.py status` 核对本机工具。已选引擎或必需模块缺失时说明受影响的步骤，保留用户选型。",
    ]
    native = (block or {}).get("type") == "native-game"
    if native:
        lines += [
            "- 交付真实本机 Player。用 test 验证 ready、start 和 game.json 中的 smoke_checks，用 launch 在独立窗口试玩。",
            "- 原生自测结果由工具写入 game/qa/smoke.json。画面、输入和性能需要在目标环境另行验证。",
        ]
    else:
        lines.append("- 交付浏览器构建。保留 window.__GAME__ 的状态与控制接口，按所选视口运行 Chromium 测试。")
    from modules.game.engines import MAPS
    name = b["engine"]
    if name in MAPS:
        paths = "，".join(f"`{src}/` → `{dst}/`" for src, dst in MAPS[name].items())
        lines.append(f"- {ENGINE_LABELS[name]} 工程路径映射为 {paths}。素材清单填写实际路径。")
        lines.append(f"- 仅空工程运行 `python3 code/game.py init --project {project} --engine {name}`。"
                     f"编译检查用 `python3 code/game.py {name} compile --project {project}`。")
        if name == "unity":
            lines.append("- Unity 使用 C#、场景和 Prefab。通过 Resources.Load<TextAsset> 读取 GameData，保留 .meta，忽略 Library 缓存。详见 docs/unity_game.md。")
            if not native:
                lines.append("- Unity WebGL 需要 WebGL Build Support，保留 C# 和网页之间的状态桥。")
        elif name == "godot":
            lines.append("- Godot 使用 GDScript 和场景，保留 .uid、.import 及 export_presets.cfg。导出模板须与编辑器版本一致。")
            if not native:
                lines.append("- Godot Web 通过 JavaScriptBridge 连接网页与实际游戏状态。")
        elif name == "unreal":
            lines.append("- Unreal 使用 UE5 C++ 和 Content 资产。通过 UBT 编译、编辑器创建关卡、UAT 构建桌面程序。")
    return "\n".join(lines)
