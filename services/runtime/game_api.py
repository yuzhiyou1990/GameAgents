"""网页与原生游戏项目的接口:游戏策划 / 试玩 / 美术与音频三个预览页的数据、构建与测试任务、签字前检查,
以及「设置 → 游戏开发工具」(Blender / Unreal / Unity / Godot)。"""
from __future__ import annotations

import asyncio
import subprocess
import sys
import threading
import time
from pathlib import Path

from modules import game_tools
from modules.game import GameError, read_json
from modules.game import project as wg, engines

ROOT = Path(__file__).resolve().parents[2]

# 游戏策划页的分区:目录 → 标题;文件按 FIRST 的顺序排在前面
DESIGN_SECTIONS = (("design", "策划"), ("bible", "世界规则"), ("narrative", "叙事"), ("systems", "玩法系统"), ("levels", "关卡"),
                   ("tech", "技术"), ("balance", "数值平衡"))
FIRST = ("gdd.md", "concept.md", "core_loop.md", "architecture.json", "architecture.md", "difficulty_curve.json")
# 各预览页负责展示的签字点
PAGE_GATES = {"design": ("GH1", "GH2"), "play": ("GH3", "GH5"), "assets": ("GH4",)}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg"}
AUDIO_EXT = {".mp3", ".ogg", ".wav", ".m4a", ".aac", ".flac"}
MODEL_EXT = {".glb", ".gltf", ".fbx", ".obj", ".blend"}
_JOBS: dict[str, dict] = {}
_LOCK = threading.Lock()


def _core():
    from services.runtime import core
    return core


def _base(project: str) -> Path:
    return _core()._proj_base(_core().require_project_slug(project))


def _url(project: str, rel: str, base: Path | None = None) -> str:
    from urllib.parse import quote
    v = ""
    if base:
        try:
            v = f"?v={int((base / rel).stat().st_mtime)}"
        except OSError:
            pass
    return f"/projects/{project}/{quote(rel)}{v}"


def _json(path: Path, default=None):
    try:
        return read_json(path, default)
    except (GameError, OSError):
        return default


def _gates(project: str, page: str) -> list[dict]:
    """这个页面对应的待签字单。"""
    core = _core()
    out = []
    for c in core.CONFIRMS.values():
        if c.get("kind") != "sign" or c.get("answer") is not None or core._approval_project(c) != project:
            continue
        code = core._gate_code({"id": c.get("gate_id") or "", "checkpoint": c.get("checkpoint")})
        if code in PAGE_GATES[page]:
            out.append({"id": c["id"], "code": code, "question": c["question"],
                        "title": core._gate_display_by_id(project, c.get("gate_id")) or c.get("checkpoint") or code})
    return out


# ---------------------------------------------------------------- 游戏策划
def _design(project: str) -> dict:
    base = _base(project)
    sections = []
    for sub, title in DESIGN_SECTIONS:
        root = base / "game" / sub
        files = []
        for f in root.rglob("*") if root.is_dir() else ():
            if f.is_file() and f.suffix.lower() in (".md", ".json") and not f.name.startswith("."):
                rel = f.relative_to(base).as_posix()
                st = f.stat()
                files.append({"path": rel, "name": f.relative_to(root).as_posix(), "kind": f.suffix[1:].lower(),
                              "bytes": st.st_size, "updated": st.st_mtime, "url": _url(project, rel, base)})
        files.sort(key=lambda r: (FIRST.index(r["name"]) if r["name"] in FIRST else len(FIRST), r["name"].count("/"), r["name"]))
        if files:
            sections.append({"key": sub, "title": title, "files": files})
    return {"project": project, "sections": sections, "gates": _gates(project, "design"),
            "settings": _core().load_project_settings(project)["project"]}


# ---------------------------------------------------------------- 试玩
def _build_state(base: Path) -> dict:
    info = _json(base / "game/dist/build.json")
    smoke = _json(base / "game/qa/smoke.json")
    build = info.get("build") if isinstance(info, dict) else None
    tested = wg.smoke_matches(info, smoke)
    if engines.is_native(base):
        tested = tested and smoke.get("mode") == "native" and isinstance(info, dict) and info.get("target") == engines.target(base)
    return {"info": info, "smoke": smoke, "build": build, "tested": bool(build and tested), "passed": bool(build and tested and smoke.get("ok") is True)}


# The preview polls frequently. Cache only successful checks, never for signing or packaging.
_PREVIEW_SOURCE = {}


def _source_stale(base: Path, info: dict) -> bool:
    try:
        if not (base / "game/app").is_dir():
            return True
        from modules.game import project_settings
        stamps = []
        for path in wg.source_files(base):
            if path.is_symlink():
                return True
            stat = path.stat()
            stamps.append((path, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns, stat.st_ino))
        key = (info, project_settings(base), engines.is_native(base), sorted(stamps))
        if _PREVIEW_SOURCE.get(base) != key:
            wg.ensure_current_source(base, info)
            if len(_PREVIEW_SOURCE) >= 16:
                _PREVIEW_SOURCE.clear()
            _PREVIEW_SOURCE[base] = key
        return False
    except (GameError, OSError, KeyError, TypeError):
        return True


def _play(project: str) -> dict:
    base = _base(project)
    st = _build_state(base)
    info, smoke = st["info"] or {}, st["smoke"] or {}
    newer = bool(st["build"] and _source_stale(base, info))
    views = [{**{k: v.get(k) for k in ("view", "problems", "steps", "load_ms", "frame_ms")},
              "shots": [{"path": s, "url": _url(project, s, base)} for s in v.get("shots") or [] if (base / s).is_file()]}
             for v in smoke.get("views") or []]
    rel = _json(base / "game/release/release.json")
    if isinstance(rel, dict):
        rel = {**{k: rel.get(k) for k in ("file", "bytes", "build", "packaged_at", "sha256")},
               "url": _url(project, f"game/release/{rel.get('file')}", base), "current": bool(st["build"] and not newer and rel.get("build") == st["build"])}
    return {"project": project, "scaffold": bool(info.get("scaffold")), "has_app": wg.has_app(base), "build": st["build"], "title": info.get("title"),
            "engine": info.get("engine") or engines.engine(base), "native": engines.is_native(base), "target": info.get("target"), "bytes": info.get("bytes"), "built_at": info.get("built_at"), "stale": newer,
            "tested": st["tested"] and not newer, "passed": st["passed"] and not newer, "tested_at": smoke.get("tested_at"), "tested_build": smoke.get("build"),
            "views": views, "release": rel, "report": (base / "game/qa/report.json").is_file(), "gates": _gates(project, "play"),
            "job": _JOBS.get(project), "settings": _core().load_project_settings(project)["project"]}


def _run_job(project: str, action: str, job: dict) -> None:
    steps = {
        **{f"{e}-{a}": [["init", "--engine", e]] if a == "init" else [[e, a]] for e in engines.NATIVE for a in ("init", "open", "compile")},
        "launch": [["launch"]], "package": [["package"]],
        "test": [["build"], ["test"]], "build": [["build"]]
    }[action]
    out = []
    try:
        for args in steps:
            job["step"] = args[0]
            timeout = 15000 if action.endswith(("-compile", "-open")) or (args[0] == "build" and engines.engine(_base(project)) in engines.NATIVE) else 600
            r = subprocess.run([sys.executable, str(ROOT / "code/game.py"), *args, "--project", project], cwd=ROOT, capture_output=True,
                               text=True, encoding="utf-8", errors="replace", timeout=timeout, stdin=subprocess.DEVNULL)
            out.append(((r.stdout or "") + (r.stderr or "")).strip())
            if r.returncode:
                job.update(state="error", output="\n".join(out)[-6000:])
                return
        job.update(state="done", output="\n".join(out)[-6000:])
    except (OSError, subprocess.SubprocessError) as e:
        job.update(state="error", output="\n".join([*out, str(e)])[-6000:])
    finally:
        job["ended"] = time.time()


async def job(project: str, action: str) -> dict:
    core = _core()
    engine_actions = {f"{e}-{a}" for e in engines.NATIVE for a in ("init","open","compile")}
    if action not in {"build","test","launch","package"} | engine_actions:
        raise core.ServiceError(400, "未知游戏操作")
    base = _base(project)
    if action in engine_actions and action.split("-")[0] != engines.engine(base):
        raise core.ServiceError(409, "本项目没有选择该引擎")
    if action == "launch" and not engines.is_native(base):
        raise core.ServiceError(409, "网页游戏使用浏览器试玩")
    if action.endswith("-init"):
        if wg.has_app(base) or (wg.app_dir(base).is_dir() and any(wg.app_dir(base).iterdir())):
            raise core.ServiceError(409, "游戏工程已存在,不会覆盖")
    elif not wg.has_app(base):
        raise core.ServiceError(409, "还没有游戏代码")
    with _LOCK:
        cur = _JOBS.get(project)
        if cur and cur["state"] == "running":
            raise core.ServiceError(409, "正在构建或测试,请稍候")
        _JOBS[project] = row = {"action": action, "state": "running", "step": "build", "started": time.time()}
    threading.Thread(target=_run_job, args=(project, action, row), daemon=True).start()
    return row


# ---------------------------------------------------------------- 美术与音频
def _assets(project: str) -> dict:
    base = _base(project)
    doc = _json(base / "game/assets/manifest.json", {"assets": []})
    rows = doc.get("assets") if isinstance(doc, dict) else doc
    items = []
    for r in rows or []:
        if not isinstance(r, dict) or not isinstance(r.get("path"), str):
            continue
        rel = "game/app/" + r["path"].removeprefix("game/app/").removeprefix("./")
        f = base / rel
        if ".." in Path(rel).parts:
            continue
        ext = f.suffix.lower()
        kind = "image" if ext in IMAGE_EXT else "audio" if ext in AUDIO_EXT else "model" if ext in MODEL_EXT else "other"
        asset_root = base / engines.map_path("game/app/assets", engines.engine(base))
        parts = f.relative_to(asset_root).parts if asset_root in f.parents else ()
        items.append({"id": str(r.get("id") or ""), "name": str(r.get("name") or r.get("id") or f.name), "path": rel, "kind": kind,
                      "group": parts[0] if len(parts) > 1 else "",
                      "source": r.get("source"), "license": r.get("license"), "model": r.get("model"), "prompt": r.get("prompt"),
                      "exists": f.is_file(), "bytes": f.stat().st_size if f.is_file() else 0, "url": _url(project, rel, base)})
    boards = [{"path": p.relative_to(base).as_posix(), "name": p.relative_to(base / "game/art/style_boards").as_posix(),
               "url": _url(project, p.relative_to(base).as_posix(), base)}
              for p in sorted((base / "game/art/style_boards").rglob("*")) if p.is_file() and p.suffix.lower() in IMAGE_EXT]
    docs = [{"path": f"game/{rel}", "name": Path(rel).name, "kind": Path(rel).suffix[1:], "url": _url(project, f"game/{rel}", base)}
            for rel in ("art/art_bible.md", "art/style.json", "art/asset_list.json", "art/ui_style.json", "audio/audio_bible.md",
                        "audio/sound_list.json", "audio/music_states.json", "audio/casting.json") if (base / "game" / rel).is_file()]
    check = {"errors": [], "warnings": []}
    if (base / "game/app").is_dir():
        try:
            check = wg.check_assets(base)
        except (GameError, OSError) as e:
            check = {"errors": [str(e)], "warnings": []}
    return {"project": project, "items": items, "boards": boards, "docs": docs, "errors": check["errors"][:50],
            "warnings": check["warnings"][:50], "gates": _gates(project, "assets")}


async def preview_design(project: str) -> dict:
    return await asyncio.to_thread(_design, project)


async def preview_play(project: str) -> dict:
    return await asyncio.to_thread(_play, project)


async def preview_assets(project: str) -> dict:
    return await asyncio.to_thread(_assets, project)


# ---------------------------------------------------------------- 签字前检查
def sign_guard(project: str, code: str) -> str:
    """灰盒与发布签字前必须有「当前构建通过对应平台测试」的记录;返回拒签原因,空串 = 可以签。"""
    base = _base(project)
    if code not in ("GH3", "GH5"):
        return ""
    st = _build_state(base)
    if not st["build"]:
        return "还没有可以试玩的构建,先完成一次构建"
    try:
        info = wg.verify_dist(base)
        wg.ensure_current_source(base, info)
    except GameError as e:
        return str(e)
    if info.get("scaffold"):
        return "当前构建是空工程骨架，须完成核心玩法并重新构建测试后才能签字"
    if not st["tested"]:
        return f"当前构建还没有测试记录覆盖全部目标平台，请运行完整测试:{st['build']}"
    if not st["passed"]:
        return f"当前构建的游戏测试没有通过:{st['build']}"
    if code == "GH5":
        rel = _json(base / "game/release/release.json")
        if not isinstance(rel, dict) or rel.get("build") != st["build"]:
            return f"发布包和当前构建不一致,先重新打包:{st['build']}"
        name = rel.get("file")
        if not isinstance(name, str) or Path(name).name != name or not name.endswith(".zip"):
            return "发布包文件名无效，请重新打包"
        archive = base / "game/release" / name
        try:
            if archive.is_symlink() or not archive.is_file() or wg.hash_file(archive) != rel.get("sha256"):
                return "发布包缺失或内容已变化，请重新打包"
        except OSError:
            return "发布包无法读取，请重新打包"
    return ""


# ---------------------------------------------------------------- 本机游戏软件
async def tools_get() -> dict:
    return {"tools": await asyncio.to_thread(game_tools.status)}


async def tools_set(body: dict) -> dict:
    core = _core()
    try:
        await asyncio.to_thread(game_tools.save_config, str(body.get("id") or ""), body.get("enabled"), body.get("path"))
    except (game_tools.ToolError, ValueError) as e:
        raise core.ServiceError(400, str(e)) from None
    return await tools_get()


async def tools_test(body: dict) -> dict:
    core = _core()
    log = core.RUNTIME_DIR / "gametools-logs"
    try:
        res = await asyncio.to_thread(game_tools.test, str(body.get("id") or ""), log)
    except game_tools.ToolError as e:
        return {"ok": False, "message": str(e)}
    return res if isinstance(res, dict) else {"ok": True, "message": str(res)}
