"""First-class Unity 6 project support. Unity's Editor, not Python, compiles players."""
from __future__ import annotations

import hashlib
import re
import shutil
import subprocess
from pathlib import Path

from . import TEMPLATES, GameError, project_settings, read_json, write_json
from modules import game_tools

DEFAULT_VERSION = "6000.3.28f1"
ROOT_REL = "game/app/unity"
PATH_MAP = {
    "game/app/src": ROOT_REL + "/Assets/Scripts",
    "game/app/data": ROOT_REL + "/Assets/Resources/GameData",
    "game/app/assets": ROOT_REL + "/Assets/GameAssets",
}
CACHE_DIRS = {"Library", "Temp", "Logs", "Obj", "obj", "UserSettings", ".vs", ".idea", ".utmp"}
DESKTOP_TARGETS = {"mac": ("StandaloneOSX", "Game.app"), "windows": ("Win64", "Game.exe"), "linux": ("Linux64", "Game.x86_64")}
_VERSION = re.compile(r"6000\.\d+\.\d+[abfp]\d+")
SOURCE_DIRS = ("Assets", "Packages", "ProjectSettings")


def engine(base: Path) -> str:
    """Scaffold metadata wins after creation; selection is authoritative before it."""
    try:
        meta = read_json(base / "game/app/game.json", {}) or {}
    except GameError:
        meta = {}
    return (meta.get("engine") if isinstance(meta, dict) else None) or project_settings(base)["engine"]


def is_unity(base: Path) -> bool:
    return engine(base) == "unity"


def root(base: Path) -> Path:
    return base / ROOT_REL


def map_path(path: str) -> str:
    for source, dest in PATH_MAP.items():
        if path == source or path.startswith(source + "/"):
            return dest + path[len(source):]
    return path


def unmap_path(path: str) -> str:
    for source, dest in PATH_MAP.items():
        if path == dest or path.startswith(dest + "/"):
            return source + path[len(dest):]
    return path


def map_scope(paths: list[str]) -> list[str]:
    """Preserve role permissions while including Unity-owned sibling .meta files."""
    out = []
    for path in paths:
        mapped = map_path(path)
        out.append(mapped)
        if mapped != path:
            stem = mapped.removesuffix("/**")
            if "*" not in stem:
                out.append(stem + ".meta")
    return list(dict.fromkeys(out))


def cache_path(rel: str) -> bool:
    parts = Path(rel).parts
    return (len(parts) >= 4 and parts[:3] == ("game", "app", "unity")
            and (parts[3] in CACHE_DIRS or parts[3].endswith((".csproj", ".sln", ".slnx", ".user"))))


def source_files(base: Path):
    """Only authoritative Unity source/metadata; never enumerate Unity's import cache."""
    app, unity = base / "game/app", root(base)
    if (app / "game.json").is_file():
        yield app / "game.json"
    for name in SOURCE_DIRS:
        section = unity / name
        if section.is_symlink():
            yield section
        elif section.is_dir():
            yield from sorted(p for p in section.rglob("*") if p.is_file() or p.is_symlink())


def source_digest(base: Path) -> str:
    digest = hashlib.sha256()
    for p in source_files(base):
        if p.is_symlink() or not p.is_file():
            raise GameError(f"Unity 源码树包含不安全的路径: {p}")
        digest.update(p.relative_to(base).as_posix().encode("utf-8") + b"\0")
        with p.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        digest.update(b"\0")
    return digest.hexdigest()


def version(base: Path) -> str:
    p = root(base) / "ProjectSettings/ProjectVersion.txt"
    if not p.is_file():
        return ""
    match = re.search(r"^m_EditorVersion:\s*(\S+)", p.read_text(encoding="utf-8"), re.M)
    return match[1] if match else ""


def select_version(requested: str | None) -> str:
    if requested is None:
        info = game_tools.describe("unity")
        requested = info["version"] if info["usable"] and _VERSION.fullmatch(info["version"]) else DEFAULT_VERSION
    if not _VERSION.fullmatch(requested):
        raise GameError("Unity 原生引擎要求 Unity 6 版本(如 6000.3.28f1)")
    return requested


def scaffold(base: Path, requested: str | None) -> dict:
    ver = select_version(requested)
    unity = root(base)
    shutil.copytree(TEMPLATES / "unity", unity, dirs_exist_ok=True)
    (unity / "ProjectSettings/ProjectVersion.txt").write_text(f"m_EditorVersion: {ver}\n", encoding="utf-8")
    (unity / "Assets/GameAssets").mkdir(exist_ok=True)
    (unity / "Assets/Resources/GameData").mkdir(parents=True, exist_ok=True)
    return {"unity_project": str(unity), "unity_version": ver}


def check(base: Path) -> dict:
    from .project import ASCII_NAME, EXTERNAL, SECRET, FILE_LIMIT, TOTAL_WARN, strip_comments
    unity = root(base)
    errors, warnings, size, files = [], [], 0, 0
    try:
        meta = read_json(base / "game/app/game.json", {})
        if not isinstance(meta, dict) or any(not meta.get(k) for k in ("id", "title", "version", "engine")):
            errors.append("game.json 缺少 id/title/version/engine")
        elif meta["engine"] != "unity" or not re.fullmatch(r"\d+\.\d+\.\d+", str(meta["version"])):
            errors.append("game.json engine/version 不正确")
    except GameError as e:
        errors.append(str(e))
    required = ("ProjectSettings/ProjectVersion.txt", "ProjectSettings/EditorBuildSettings.asset",
                "Packages/manifest.json", "Assets/Scenes/Main.unity", "Assets/Scenes/Main.unity.meta",
                "Assets/Scripts/GameAgentsGame.cs", "Assets/Scripts/GameAgentsGame.cs.meta",
                "Assets/Editor/GameAgentsBuild.cs", "Assets/Plugins/WebGL/GameAgentsBridge.jslib",
                "Assets/WebGLTemplates/GameAgents/index.html")
    for name in required:
        if not (unity / name).is_file():
            errors.append(f"Unity 工程缺少 {name}")
    if not _VERSION.fullmatch(version(base)):
        errors.append("ProjectVersion.txt 缺少支持的 Unity 6 版本")
    if unity.is_symlink():
        errors.append("Unity 工程不能是符号链接")
    for legacy in ("index.html", "src", "data", "assets", "vendor"):
        path = base / "game/app" / legacy
        if path.exists():
            errors.append(f"Unity 项目不能混入 JS 骨架路径 game/app/{legacy}")
    guids = {}
    for p in source_files(base):
        rel = p.relative_to(base / "game/app").as_posix()
        if p.is_symlink():
            errors.append(f"{rel}:不能使用符号链接")
            continue
        if not p.is_file():
            continue
        files += 1
        n = p.stat().st_size
        size += n
        # Unity itself creates filenames with spaces in ProjectSettings; check authored Assets only.
        if rel.startswith("unity/Assets/") and not all(ASCII_NAME.fullmatch(s) for s in Path(rel).parts):
            errors.append(f"{rel}:文件名只能用英文字母、数字和 - _ .")
        if n > FILE_LIMIT:
            errors.append(f"{rel}:单一源码资产超过 25 MB")
        if p.suffix.lower() not in {".cs", ".jslib", ".js", ".json", ".html", ".shader", ".meta", ".txt", ".asmdef", ".asmref", ".uxml", ".uss", ".unity", ".prefab", ".asset", ".mat"}:
            continue
        try:
            text = p.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            # Unity permits binary serialized assets; C# and text-only formats do not.
            if p.suffix in {".cs", ".json", ".html", ".jslib", ".meta", ".asmdef", ".asmref"}:
                errors.append(f"{rel}:不是 UTF-8 文本")
            continue
        if SECRET.search(text):
            errors.append(f"{rel}:疑似包含密钥")
        if p.suffix in {".cs", ".jslib", ".js", ".html"} and "Assets/Editor/" not in rel:
            for address in EXTERNAL.findall(strip_comments(text)):
                errors.append(f"{rel}:运行时引用外部地址 {address[:80]}")
        if p.suffix in {".json", ".asmdef", ".asmref"}:
            try:
                read_json(p)
            except GameError as e:
                errors.append(f"{rel}:{e}")
        if p.suffix == ".meta":
            m = re.search(r"^guid: ([0-9a-f]{32})$", text, re.M)
            if not m:
                errors.append(f"{rel}:缺少有效 GUID")
            elif m[1] in guids:
                errors.append(f"{rel}:重复 GUID ({guids[m[1]]})")
            else:
                guids[m[1]] = rel
    page = unity / "Assets/WebGLTemplates/GameAgents/index.html"
    if page.is_file() and "__GAME__" not in page.read_text(encoding="utf-8"):
        errors.append("Unity WebGL 模板缺少 window.__GAME__ 契约")
    if size > TOTAL_WARN:
        warnings.append(f"Unity 源码资产 {size / 1048576:.1f} MB,注意 WebGL 首包体积")
    return {"ok": not errors, "errors": errors, "warnings": warnings, "files": files, "bytes": size}


def editor(base: Path) -> Path:
    if not is_unity(base) or not version(base):
        raise GameError("还没有 Unity 工程,先运行 game.py init --engine unity")
    try:
        return game_tools.unity_editor_for(root(base))
    except (game_tools.ToolError, OSError) as exc:
        raise GameError(str(exc)) from None


def webgl_support(exe: Path) -> bool:
    # macOS Hub installs PlaybackEngines alongside Unity.app; other layouts
    # keep it under Editor/Data (or macOS Contents).
    paths = [exe.parent / "Data/PlaybackEngines/WebGLSupport"]
    paths += [p / "PlaybackEngines/WebGLSupport" for p in exe.parents[:4]]
    return any(p.is_dir() for p in paths)


def _method(base: Path, method: str, args=(), marker: str = "GAMEAGENTS_BUILD_OK") -> dict:
    try:
        result = game_tools.unity_method(root(base), method, base / "runs/unity", args=args)
    except (game_tools.ToolError, OSError) as e:
        raise GameError(f"Unity 启动失败: {e}") from None
    log = Path(result["log"])
    content = log.read_text(encoding="utf-8", errors="replace") if log.is_file() else ""
    if not result["ok"] or marker not in content:
        reason = "确认同一工程未被编辑器占用且许可证有效"
        if "listen EPERM" in content or "Failed to start the Unity Package Manager local server process" in content:
            reason = "Unity Package Manager 无法启动本地 IPC，请在允许本地进程通信的正常宿主环境运行"
        raise GameError(f"Unity {method} 失败({reason})。日志: {log}\n{result.get('tail','')}")
    return {"log": str(log), "seconds": result.get("seconds")}


def compile_project(base: Path) -> dict:
    editor(base)
    return _method(base, "GameAgentsBuild.Verify", marker="GAMEAGENTS_COMPILE_OK")


def open_project(base: Path) -> dict:
    exe = editor(base)
    try:
        p = subprocess.Popen([str(exe), "-projectPath", str(root(base).resolve())],
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             start_new_session=True)
    except OSError as e:
        raise GameError(f"Unity Editor 打开失败: {e}") from None
    return {"pid": p.pid, "unity_project": str(root(base)), "unity_version": version(base)}


def web_build(base: Path, output: Path) -> dict:
    exe = editor(base)
    if not webgl_support(exe):
        raise GameError("这个 Unity 版本没有 WebGL Build Support,请在 Unity Hub 为该版本添加模块")
    result = _method(base, "GameAgentsBuild.BuildWebGL", ("-buildTarget", "WebGL", "-gaBuildPath", str(output.resolve())))
    # Do not publish an editor-only scene, partial output, or copied source.
    required = ("*.loader.js", "*.framework.js", "*.data", "*.wasm")
    index = output / "index.html"
    if not index.is_file() or "__GAME__" not in index.read_text(encoding="utf-8") or any(
        not any(p.is_file() and p.stat().st_size for p in (output / "Build").glob(pattern)) for pattern in required
    ):
        raise GameError(f"Unity 没有生成完整的 WebGL Player,日志: {result['log']}")
    if any(p.is_symlink() for p in output.rglob("*")):
        raise GameError("Unity 构建包含符号链接,不能发布")
    return result


def desktop_build(base: Path, target: str) -> dict:
    from .project import check as check_project
    from modules import file_lock
    editor(base)
    report = check_project(base)
    if not report["ok"]:
        raise GameError("检查未通过: " + "; ".join(report["errors"][:10]))
    build_target, name = DESKTOP_TARGETS[target]
    dist = base / "game/native" / target
    tmp, old = dist.with_name("." + target + "-tmp"), dist.with_name("." + target + "-old")
    with file_lock.locked(base / "runs/.unity-build.lock"):
        shutil.rmtree(tmp, ignore_errors=True)
        tmp.mkdir(parents=True)
        try:
            result = _method(base, "GameAgentsBuild.BuildDesktop", ("-buildTarget", build_target, "-gaBuildPath", str((tmp / name).resolve())))
            if not (tmp / name).exists():
                raise GameError(f"Unity 未生成 {name}")
            write_json(tmp / "native-build.json", {"target": target, "entry": name, "unity_version": version(base), **result})
            shutil.rmtree(old, ignore_errors=True)
            if dist.exists():
                dist.rename(old)
            try:
                tmp.rename(dist)
            except OSError:
                if old.exists() and not dist.exists():
                    old.rename(dist)
                raise
            shutil.rmtree(old, ignore_errors=True)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    return {"entry": str(dist / name), "target": target, **result}
