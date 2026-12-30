"""Engine-aware project paths and native editor/build/test adapters."""
from __future__ import annotations

import hashlib
import json
import os
import plistlib
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path

from modules import game_tools
from . import TEMPLATES, GameError, project_settings, read_json, write_json
from . import unity

NATIVE = ("unity", "godot", "unreal")
MAPS = {
    "unity": unity.PATH_MAP,
    "godot": {f"game/app/{a}": f"game/app/godot/{b}" for a,b in (("src","scripts"),("data","data"),("assets","assets"))},
    "unreal": {f"game/app/{a}": f"game/app/unreal/{b}" for a,b in (("src","Source/GameAgents"),("data","Content/GameData"),("assets","Content/GameAssets"))},
}
CACHE = {"godot": {".godot"}, "unreal": {"Binaries","Intermediate","Saved","DerivedDataCache",".vs",".idea"}}
REQUIRED = {
    "godot": ("project.godot","Main.tscn","scripts/main.gd","export_presets.cfg"),
    "unreal": ("GameAgents.uproject","Config/DefaultEngine.ini","Config/DefaultGame.ini","Source/GameAgents.Target.cs",
               "Source/GameAgentsEditor.Target.cs","Source/GameAgents/GameAgents.Build.cs","Source/GameAgents/GAGameMode.cpp",
               "Source/GameAgents/GAGameMode.h","Editor/create_map.py"),
}
HOST = "mac" if sys.platform == "darwin" else "windows" if os.name == "nt" else "linux"
engine = unity.engine


def project_type(base):
    block = (read_json(base / "settings.json", {}) or {}).get("project")
    return "native-game" if isinstance(block, dict) and block.get("type") == "native-game" else "web-game"


def is_native(base):
    return project_type(base) == "native-game"


def target(base):
    value = project_settings(base)["platform"]
    return HOST if value == "desktop" else value


def root(base, name=None):
    return base / "game/app" / (name or engine(base))


def map_path(path, name):
    for src, dst in MAPS.get(name, {}).items():
        if path == src or path.startswith(src + "/"):
            return dst + path[len(src):]
    return path


def unmap_path(path):
    for mapping in MAPS.values():
        for src, dst in mapping.items():
            if path == dst or path.startswith(dst + "/"):
                return src + path[len(dst):]
    return path


def map_scope(paths, name):
    if name == "unity":
        return unity.map_scope(paths)
    out = []
    for path in paths:
        mapped = map_path(path, name)
        out.append(mapped)
        if name == "godot" and mapped != path and "*" not in mapped:
            out += [mapped + ".uid", mapped + ".import"]
    return list(dict.fromkeys(out))


def cache_path(rel):
    if unity.cache_path(rel):
        return True
    parts = Path(rel).parts
    return len(parts) >= 4 and parts[:2] == ("game","app") and (
        parts[3] in CACHE.get(parts[2], set()) or (
            parts[2] == "unreal" and len(parts) == 4 and parts[3].endswith((".sln",".xcworkspace"))))


def source_files(base):
    name = engine(base)
    if name == "unity":
        yield from unity.source_files(base)
        return
    app = base / "game/app"
    if (app / "game.json").is_file():
        yield app / "game.json"
    src = root(base)
    if src.is_symlink():
        yield src
        return
    for directory, dirs, files in os.walk(src, followlinks=False):
        d = Path(directory)
        for n in sorted(dirs[:]):
            p = d / n
            if cache_path(p.relative_to(base).as_posix()) or n.startswith("."):
                dirs.remove(n)
            elif p.is_symlink():
                yield p
                dirs.remove(n)
        for n in sorted(files):
            p = d / n
            if not n.startswith(".") and not cache_path(p.relative_to(base).as_posix()):
                yield p


def source_digest(base):
    if engine(base) == "unity":
        return unity.source_digest(base)
    h = hashlib.sha256()
    for p in sorted(source_files(base)):
        if p.is_symlink() or not p.is_file():
            raise GameError(f"源码包含不安全的路径: {p}")
        h.update(p.relative_to(base).as_posix().encode() + b"\0")
        with p.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024*1024), b""):
                h.update(chunk)
        h.update(b"\0")
    return h.hexdigest()


def scaffold(base, name):
    dest = root(base, name)
    shutil.copytree(TEMPLATES / name, dest, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".godot", ".DS_Store"))
    (base / map_path("game/app/assets", name)).mkdir(parents=True, exist_ok=True)
    (base / map_path("game/app/data", name)).mkdir(parents=True, exist_ok=True)
    if name == "unreal":
        info = game_tools.describe("unreal")
        v = re.match(r"\d+\.\d+", info.get("version") or "")
        if v:
            file = dest / "GameAgents.uproject"
            data = read_json(file)
            data["EngineAssociation"] = v[0]
            write_json(file, data)
    return {"project_path": str(dest)}


def check(base):
    from .project import SECRET
    name = engine(base)
    if is_native(base):
        try:
            smoke_checks(base)
        except GameError as exc:
            return {"ok": False, "errors": [str(exc)], "warnings": [], "files": 0, "bytes": 0}
    if name == "unity":
        return unity.check(base)
    errors, warnings, size, count = [], [], 0, 0
    if name == "unreal" and not is_native(base):
        errors.append("Unreal Engine 必须使用 native-game 项目类型")
    try:
        meta = read_json(base / "game/app/game.json", {})
        if not isinstance(meta, dict) or any(not meta.get(k) for k in ("id","title","version","engine")) or meta.get("engine") != name or not re.fullmatch(r"\d+\.\d+\.\d+", str(meta.get("version"))):
            errors.append("game.json 缺少有效的 id/title/version/engine")
    except GameError as e:
        errors.append(str(e))
    for rel in REQUIRED[name]:
        if not (root(base) / rel).is_file():
            errors.append(f"{name} 工程缺少 {rel}")
    for old in ("index.html","src","data","assets","vendor", *[e for e in NATIVE if e != name]):
        if (base / "game/app" / old).exists():
            errors.append(f"{name} 不应混用 game/app/{old}")
    for p in source_files(base):
        if p.is_symlink():
            errors.append(f"不能使用符号链接: {p.relative_to(base)}")
            continue
        count += 1
        size += p.stat().st_size
        if p.suffix.lower() in (".gd",".tscn",".tres",".godot",".cfg",".ini",".json",".cpp",".h",".cs",".py",".uproject"):
            try:
                body = p.read_text(encoding="utf-8")
                if SECRET.search(body):
                    errors.append(f"疑似密钥: {p.relative_to(base)}")
                if p.suffix in (".json",".uproject"):
                    json.loads(body)
            except (ValueError, UnicodeError) as exc:
                errors.append(f"{p.relative_to(base)}: {exc}")
    return {"ok": not errors, "errors": errors, "warnings": warnings, "files": count, "bytes": size}


def checked(call, *args, **kw):
    try:
        res = call(*args, **kw)
    except (game_tools.ToolError, OSError) as e:
        raise GameError(str(e)) from None
    if isinstance(res, dict) and not res.get("ok", True):
        raise GameError(f"引擎操作未通过: {res.get('log','')}\n{res.get('tail','')}")
    return res


def compile_project(base, name):
    if engine(base) != name or not all((root(base,name)/p).is_file() for p in REQUIRED.get(name, ())):
        raise GameError("没有匹配的工程，请先初始化")
    if name == "unity":
        return unity.compile_project(base)
    src, logs = root(base), base / "runs" / name
    if name == "godot":
        result = checked(game_tools.godot_import, src, logs)
        # Import refreshes resources and the class cache, but may skip unreferenced scripts.
        for script in sorted(source_files(base)):
            if script.suffix == ".gd" and not script.is_symlink():
                checked(game_tools.run, "godot", ["--headless", "--path", str(src),
                        "--check-only", "--script", str(script)], logs, cwd=src, timeout=120)
        return result
    exe, _ = checked(game_tools.require, "unreal")
    build_dir = game_tools.unreal_root(exe) / "Engine/Build/BatchFiles"
    script = build_dir / {"mac":"Mac/Build.sh","windows":"Build.bat","linux":"Linux/Build.sh"}[HOST]
    platform = {"mac":"Mac","windows":"Win64","linux":"Linux"}[HOST]
    result = checked(game_tools.run, "unreal", ["GameAgentsEditor", platform, "Development", f"-Project={src/'GameAgents.uproject'}","-WaitMutex"], logs, exe=script, timeout=7200)
    if not (src / "Content/Maps/Main.umap").is_file():
        checked(game_tools.unreal_script, src/"GameAgents.uproject",src/"Editor/create_map.py",logs)
        if not (src / "Content/Maps/Main.umap").is_file():
            raise GameError("Unreal Editor 未生成 Main.umap")
    return result


def open_project(base, name):
    if engine(base) != name:
        raise GameError("本项目未选择该引擎")
    if name == "unity":
        return unity.open_project(base)
    src = root(base)
    if not (src / REQUIRED[name][0]).is_file():
        raise GameError("请先初始化工程")
    exe, _ = checked(game_tools.require, name)
    if name == "unreal":
        compile_project(base, name)
        args = [str(src / "GameAgents.uproject")]
    else:
        args = ["--editor","--path",str(src)]
    return launch_process(exe, args, src)


def launch_process(exe, args, cwd):
    try:
        p = subprocess.Popen([str(exe), *args], cwd=cwd, stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError as e:
        raise GameError(f"启动失败: {e}") from None
    return {"pid": p.pid, "entry": str(exe)}


def godot_web(base, out):
    compile_project(base, "godot")
    checked(game_tools.godot_export, root(base), "Web", out/"index.html", base/"runs/godot")
    if not all(any(p.stat().st_size for p in out.glob(pattern) if p.is_file()) for pattern in ("*.js","*.wasm","*.pck","index.html")):
        raise GameError("Godot 未生成完整 Web Player")


def _extract(zip_path, out):
    with zipfile.ZipFile(zip_path) as z:
        for item in z.infolist():
            p = out / item.filename
            mode = item.external_attr >> 16
            if not p.resolve().is_relative_to(out.resolve()) or stat.S_ISLNK(mode):
                raise GameError("导出包包含不安全的路径")
            z.extract(item, out)
            if mode and p.is_file():
                p.chmod(mode & 0o777)
    zip_path.unlink()


def _entry(out, name, dest):
    if dest == "mac":
        apps = [p for p in out.rglob("*.app") if not any(parent.suffix == ".app" for parent in p.parents)]
        if len(apps) == 1:
            try:
                with (apps[0]/"Contents/Info.plist").open("rb") as f:
                    executable = plistlib.load(f)["CFBundleExecutable"]
                p = apps[0]/"Contents/MacOS"/executable
                if p.is_file() and os.access(p, os.X_OK):
                    return p.relative_to(out).as_posix()
            except (OSError, ValueError, KeyError):
                pass
    else:
        names = {"unity": {"windows":"Game.exe","linux":"Game.x86_64"}, "godot":{"windows":"Game.exe","linux":"Game.x86_64"},
                 "unreal":{"windows":"GameAgents.exe","linux":"GameAgents.sh"}}
        candidates = sorted(out.rglob(names[name][dest]), key=lambda p: len(p.parts))
        if candidates and candidates[0].is_file() and candidates[0].stat().st_size and (dest == "windows" or os.access(candidates[0],os.X_OK)):
            return candidates[0].relative_to(out).as_posix()
    raise GameError(f"没有生成可启动的 {dest} 游戏程序")


def native_build(base, out):
    name, dest = engine(base), target(base)
    if dest not in ("mac","windows","linux"):
        raise GameError("原生游戏目前支持 macOS / Windows / Linux")
    if name == "unity":
        unity.editor(base)
        build_target, filename = unity.DESKTOP_TARGETS[dest]
        unity._method(base,"GameAgentsBuild.BuildDesktop",("-buildTarget",build_target,"-gaBuildPath",str((out/filename).resolve())))
    elif name == "godot":
        compile_project(base, name)
        preset, filename = {"mac":("macOS","Game.zip"),"windows":("Windows","Game.exe"),"linux":("Linux","Game.x86_64")}[dest]
        checked(game_tools.godot_export,root(base),preset,out/filename,base/"runs/godot")
        if dest == "mac": _extract(out/filename,out)
    elif name == "unreal":
        compile_project(base, name)
        checked(game_tools.unreal_package,root(base)/"GameAgents.uproject",out,base/"runs/unreal",
                platform={"mac":"Mac","windows":"Win64","linux":"Linux"}[dest],configuration="Development")
    else:
        raise GameError("原生项目需要 Unity / Godot / Unreal")
    if any(p.is_symlink() for p in out.rglob("*")):
        raise GameError("构建含符号链接，不能发布")
    return {"mode":"native","target":dest,"entry":_entry(out,name,dest)}


def _verified_entry(base):
    from .project import verify_dist, ensure_current_source
    info = verify_dist(base)
    ensure_current_source(base, info)
    if not is_native(base) or info.get("mode") != "native" or info.get("target") != HOST:
        raise GameError("只能在对应操作系统启动原生构建，请先构建本机目标")
    dist = base / "game/dist"
    entry = _entry(dist, info["engine"], HOST)
    if entry != info.get("entry"):
        raise GameError("原生游戏启动入口已变化，请重新构建")
    p = (dist / entry).resolve()
    if not p.is_relative_to(dist.resolve()) or not p.is_file():
        raise GameError("原生游戏入口无效")
    return info,p


def launch(base):
    _, exe = _verified_entry(base)
    return launch_process(exe, [], exe.parent)


def smoke_checks(base):
    meta = read_json(base / "game/app/game.json", {})
    if not isinstance(meta, dict):
        raise GameError("game.json 必须是对象")
    if meta.get("scaffold"):
        return ["ready", "start", "pause", "resume", "reset"]
    # Older projects had no scaffold field and provided their own checks in the receipt.
    if "scaffold" not in meta and "smoke_checks" not in meta:
        return ["ready", "start", "move", "pause", "resume", "collect", "reset"]
    names = meta.get("smoke_checks")
    if not isinstance(names, list) or not all(isinstance(n, str) and n.strip() for n in names) or not any(n not in ("ready", "start", "pause", "resume", "reset") for n in names):
        raise GameError("game.json 的 smoke_checks 需要至少一项玩法检查")
    return list(dict.fromkeys(["ready", "start", *names]))


def test(base):
    info, exe = _verified_entry(base)
    name = info["engine"]
    qa = base / "game/qa"
    qa.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=qa) as temp:
        receipt = Path(temp)/"receipt.json"
        args = {"godot":["--headless","--","--ga-smoke",str(receipt)],
                "unity":["-batchmode","-nographics","-logFile","-","--ga-smoke",str(receipt)],
                "unreal":["-nullrhi","-unattended",f"-GameAgentsReport={receipt}"]}[name]
        problems = []
        try:
            result = game_tools.run(name,args,base/"runs"/name,exe=exe,cwd=exe.parent,timeout=120)
            if not result["ok"]: problems.append("原生 Player 退出失败: "+result["log"])
            data = read_json(receipt,{})
        except (OSError, game_tools.ToolError, GameError) as e:
            problems.append(str(e))
            data = {}
        checks = data.get("checks",{}) if isinstance(data,dict) else {}
        required = smoke_checks(base)
        if not isinstance(data,dict) or not isinstance(checks,dict) or data.get("ok") is not True or any(checks.get(k) is not True for k in required) or any(value is not True for value in checks.values()):
            problems.append("原生 Player 自测未通过或没有返回真实结果")
        out = {"build":info["build"],"tested_at":datetime.now().astimezone().isoformat(timespec="seconds"),
               "scaffold": bool(info.get("scaffold")), "environment":f"{HOST} native Player", "mode":"native", "ok":not problems,
               "views":[{"view":"native","steps":sum(checks.get(k) is True for k in required) if isinstance(checks,dict) else 0,
                         "problems":problems,"shots":[],"checks":checks}]}
        write_json(qa/"smoke.json",out)
        return out
