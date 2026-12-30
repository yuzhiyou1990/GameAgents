"""网页与桌面游戏共用的工程、构建、测试和发布工具。入口为 code/game.py。"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
TEMPLATES = HERE / "templates"
VENDOR = HERE / "vendor"
VENDOR_THREE = VENDOR / "three"

JS_ENGINES = ("canvas2d", "phaser", "threejs")
ENGINES = (*JS_ENGINES, "unity", "godot", "unreal")
ENGINE_CHOICES = ("auto", *ENGINES)
SCALES = ("small", "standard", "full")
PLATFORMS = ("both", "desktop", "mobile")
SOURCES = ("idea", "novel")
ORIENTATIONS = ("any", "landscape", "portrait")
# 玩法系统开关(game/systems/architecture.json#systems),与 agents/workflow.yaml 的 system:<名字> 对应
SYSTEMS = ("combat", "skill", "progression", "item", "inventory", "crafting", "economy", "reward", "puzzle", "ai",
           "npc", "voice", "social", "achievement", "tutorial", "procedural")

DEFAULTS = {"engine": "auto", "scale": "small", "platform": "both", "source": "idea", "orientation": "any"}
_CHOICES = {"engine": ENGINE_CHOICES, "scale": SCALES, "platform": PLATFORMS, "source": SOURCES, "orientation": ORIENTATIONS}
SLUG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_\-]*$")


class GameError(RuntimeError):
    """可以直接给用户看的错误。"""


def settings(block, strict: bool = True) -> dict:
    """settings.json#project 的游戏设置;strict 时非法值抛 ValueError,否则回落默认。"""
    block = block if isinstance(block, dict) else {}
    native = block.get("type") == "native-game"
    out = {**DEFAULTS, **({"engine": "godot", "platform": "desktop"} if native else {})}
    choices_by_type = {**_CHOICES, "engine": ("unity", "godot", "unreal") if native else ("auto", *JS_ENGINES, "unity", "godot"),
                       "platform": ("desktop", "mac", "windows", "linux") if native else PLATFORMS}
    for key, choices in choices_by_type.items():
        if block.get(key) in (None, ""):
            continue
        if block[key] in choices:
            out[key] = block[key]
        elif strict:
            raise ValueError(f"{key} must be one of {', '.join(choices)}")
    return out


def data_dir() -> Path:
    return Path(os.environ.get("GAMEAGENTS_DATA_DIR", ROOT / "data")).expanduser().resolve()


def project_dir(slug: str) -> Path:
    if not SLUG_RE.fullmatch(slug or ""):
        raise GameError(f"项目名不合法:{slug!r}")
    p = data_dir() / "projects" / slug
    if not p.is_dir():
        raise GameError(f"项目不存在:{slug}")
    return p


def read_json(path: Path, default=None):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default
    except ValueError as e:
        raise GameError(f"{path.name} 不是有效的 JSON:{e}") from None


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def project_settings(base: Path) -> dict:
    return settings((read_json(base / "settings.json", {}) or {}).get("project"), strict=False)
