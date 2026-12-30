"""本机游戏软件:Blender、Unreal Engine、Unity、Godot 的检测、设置与无界面调用。

设置存 <运行目录>/gametools.json:{"<id>": {"enabled": bool, "path": "可执行文件"}}。
没配置路径时自动检测;检测到且没被停用的才可用。调用只走各软件官方的命令行(Unreal 另支持编辑器的
Remote Control HTTP 接口,只连本机)。不安装、不登录、不激活任何软件。CLI 入口 code/gametool.py。
"""
from __future__ import annotations

import glob
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOME = Path.home()
MAC, WIN = sys.platform == "darwin", os.name == "nt"
SCRIPTS = ROOT / "modules" / "game_tool_scripts"
REMOTE_PORT = 30010


class ToolError(RuntimeError):
    """可以直接给用户看的错误。"""


def _pf() -> list[str]:
    return [p for p in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)")) if p]


def _unity_roots() -> list[str]:
    roots = ["/Applications/Unity/Hub/Editor"] if MAC else [f"{p}/Unity/Hub/Editor" for p in _pf()] if WIN else [str(HOME / "Unity/Hub/Editor")]
    cfg = (HOME / "Library/Application Support/UnityHub" if MAC else Path(os.environ.get("APPDATA", "")) / "UnityHub" if WIN
           else HOME / ".config/UnityHub") / "secondaryInstallPath.json"
    try:
        extra = json.loads(cfg.read_text(encoding="utf-8"))
        if isinstance(extra, str) and extra.strip():
            roots.append(extra.strip())
    except (OSError, ValueError):
        pass
    return roots


def _unreal_roots() -> list[str]:
    out = [os.environ["UE_ROOT"]] if os.environ.get("UE_ROOT") else []
    if MAC:
        return out + ["/Users/Shared/Epic Games/UE_*"]
    if WIN:
        dat = Path(os.environ.get("ProgramData", r"C:\ProgramData")) / "Epic/UnrealEngineLauncher/LauncherInstalled.dat"
        try:
            out += [r["InstallLocation"] for r in json.loads(dat.read_text(encoding="utf-8")).get("InstallationList", [])
                    if str(r.get("AppName", "")).startswith("UE_")]
        except (OSError, ValueError, KeyError):
            pass
        return out + [f"{p}/Epic Games/UE_*" for p in _pf()]
    return out + [str(HOME / "UnrealEngine*"), "/opt/UnrealEngine*", "/opt/unreal-engine*"]


def _patterns(tool: str) -> list[str]:
    if tool == "blender":
        if MAC:
            return ["/Applications/Blender*.app/Contents/MacOS/[Bb]lender", str(HOME / "Applications/Blender*.app/Contents/MacOS/[Bb]lender")]
        return [f"{p}/Blender Foundation/Blender */blender.exe" for p in _pf()] if WIN else ["/opt/blender*/blender", "/snap/bin/blender"]
    if tool == "unreal":
        sub = "Mac/UnrealEditor-Cmd" if MAC else "Win64/UnrealEditor-Cmd.exe" if WIN else "Linux/UnrealEditor-Cmd"
        return [f"{r}/Engine/Binaries/{sub}" for r in _unreal_roots()]
    if tool == "unity":
        sub = "Unity.app/Contents/MacOS/Unity" if MAC else "Editor/Unity.exe" if WIN else "Editor/Unity"
        return [f"{r}/*/{sub}" for r in _unity_roots()]
    if MAC:
        return ["/Applications/Godot*.app/Contents/MacOS/Godot", str(HOME / "Applications/Godot*.app/Contents/MacOS/Godot"),
                str(HOME / "Library/Application Support/Steam/steamapps/common/Godot Engine/Godot.app/Contents/MacOS/Godot")]
    if WIN:
        local = os.environ.get("LOCALAPPDATA", "")
        return [f"{p}/Godot*/Godot*.exe" for p in _pf()] + [f"{local}/Programs/Godot*/Godot*.exe", str(HOME / "scoop/apps/godot*/current/godot*.exe"),
                *(f"{p}/Steam/steamapps/common/Godot Engine/godot*.exe" for p in _pf())]
    return ["/opt/godot*/[Gg]odot*", str(HOME / ".local/bin/[Gg]odot*"), str(HOME / ".steam/steam/steamapps/common/Godot Engine/godot*")]


TOOLS = {
    "blender": {"label": "Blender", "names": ("blender",), "url": "https://www.blender.org/download/",
                "uses": "建模、减面、烘焙、渲染精灵图、导出 GLB"},
    "unreal": {"label": "Unreal Engine", "names": (), "url": "https://www.unrealengine.com/download",
               "uses": "场景与素材处理、编辑器 Python、渲染、打包桌面版本(不能导出网页)"},
    "unity": {"label": "Unity", "names": (), "url": "https://unity.com/download", "uses": "编辑器脚本、素材处理、WebGL 构建"},
    "godot": {"label": "Godot", "names": ("godot", "godot4", "godot-mono"), "url": "https://godotengine.org/download",
              "uses": "GDScript 脚本、素材导入、网页与桌面导出"},
}


# ---------------------------------------------------------------- settings
def config_path() -> Path:
    data = Path(os.environ.get("GAMEAGENTS_DATA_DIR", ROOT / "data")).expanduser()
    return Path(os.environ.get("GAMEAGENTS_RUNTIME_DIR", data / ".gameagents")).expanduser() / "gametools.json"


def load_config() -> dict:
    try:
        raw = json.loads(config_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raw = {}
    raw = raw if isinstance(raw, dict) else {}
    out = {}
    for t in TOOLS:
        row = raw.get(t) if isinstance(raw.get(t), dict) else {}
        out[t] = {"enabled": row.get("enabled") is not False, "path": str(row.get("path") or "")}
    return out


def save_config(tool: str, enabled: bool | None = None, path: str | None = None) -> dict:
    if tool not in TOOLS:
        raise ToolError(f"不支持的软件:{tool}")
    cfg = load_config()
    if enabled is not None:
        if not isinstance(enabled, bool):
            raise ToolError("enabled 须为 true / false")
        cfg[tool]["enabled"] = enabled
    if path is not None:
        path = str(path).strip()
        cfg[tool]["path"] = str(_executable(tool, path)) if path else ""
    p = config_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, p)
    _VERSIONS.clear()
    return describe(tool, cfg[tool])


def _executable(tool: str, raw: str) -> Path:
    """用户填的路径:可以是可执行文件、macOS 的 .app,或 Unreal 的引擎目录。文件名必须像这个软件。"""
    p = Path(raw).expanduser()
    if not p.is_absolute():
        raise ToolError("请填写完整路径")
    if p.is_dir():
        inner = {"blender": ["Contents/MacOS/Blender", "Contents/MacOS/blender"], "godot": ["Contents/MacOS/Godot"],
                 "unity": ["Contents/MacOS/Unity", "Unity.app/Contents/MacOS/Unity", "Editor/Unity.exe", "Editor/Unity"],
                 "unreal": ["Engine/Binaries/Mac/UnrealEditor-Cmd", "Engine/Binaries/Win64/UnrealEditor-Cmd.exe",
                            "Engine/Binaries/Linux/UnrealEditor-Cmd"]}[tool]
        p = next((p / i for i in inner if (p / i).is_file()), p)
    if not p.is_file() or not os.access(p, os.X_OK):
        raise ToolError(f"这个路径不是可执行文件:{raw}")
    key = {"unreal": "unrealeditor"}.get(tool, tool)
    if not p.name.lower().startswith(key):
        raise ToolError(f"这个文件看起来不是所选的软件:{p.name}")
    if tool == "unreal" and "-cmd" not in p.name.lower():      # 编辑器界面程序 → 同目录的命令行版本
        cmd = p.with_name("UnrealEditor-Cmd" + p.suffix)
        p = cmd if cmd.is_file() else p
    return p


def _natural(s: str):
    return [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", s)]


def detect(tool: str) -> list[Path]:
    """已安装的可执行文件,新版本在前。"""
    found: list[Path] = []
    for pat in _patterns(tool):
        found += [Path(p) for p in sorted(glob.glob(pat), key=_natural, reverse=True) if os.path.isfile(p) and os.access(p, os.X_OK)]
    for n in TOOLS[tool]["names"]:
        w = shutil.which(n)
        if w:
            found.append(Path(w))
    out, seen = [], set()
    for p in found:
        real = os.path.realpath(p).lower() if MAC or WIN else os.path.realpath(p)
        if real not in seen:
            seen.add(real)
            out.append(p)
    return out


_VERSIONS: dict[tuple, str] = {}


def unreal_root(exe: Path) -> Path:
    return next((p.parent for p in exe.resolve().parents if p.name == "Engine"), exe.parent)


def version(tool: str, exe: Path) -> str:
    key = (str(exe), exe.stat().st_mtime)
    if key in _VERSIONS:
        return _VERSIONS[key]
    v = ""
    try:
        if tool == "unreal":
            d = json.loads((unreal_root(exe) / "Engine/Build/Build.version").read_text(encoding="utf-8"))
            v = f"{d['MajorVersion']}.{d['MinorVersion']}.{d['PatchVersion']}"
        elif tool == "unity":
            v = next((p.name for p in exe.parents if re.match(r"^\d+\.\d+\.\d+", p.name)), "")
        else:
            r = subprocess.run([str(exe), "--version"], capture_output=True, text=True, timeout=20, stdin=subprocess.DEVNULL)
            m = re.search(r"\d+\.\d+[\w.\-]*(?: LTS)?", r.stdout or r.stderr)
            v = m[0] if m else ""
    except (OSError, ValueError, KeyError, subprocess.SubprocessError):
        v = ""
    _VERSIONS[key] = v
    return v


def _missing_reason(tool: str) -> str:
    if tool == "unity" and (Path("/Applications/Unity Hub.app").exists() or any(Path(p, "Unity Hub").exists() for p in _pf())):
        return "只装了 Unity Hub,还没有安装编辑器"
    return "没有检测到"


def godot_templates(ver: str, target: str = "web") -> bool:
    base = (HOME / "Library/Application Support/Godot" if MAC else Path(os.environ.get("APPDATA", "")) / "Godot" if WIN
            else Path(os.environ.get("XDG_DATA_HOME") or HOME / ".local/share") / "godot") / "export_templates"
    m = re.match(r"(\d+(?:\.\d+)+)\.(stable|rc\d*|beta\d*|dev\d*)(\.mono)?", ver)
    if not m:
        return False
    folder = base / f"{m[1]}.{m[2]}{m[3] or ''}"
    patterns = {"web": "web*release*.zip", "mac": "macos.zip",
                "windows": "windows_release_x86_64.exe", "linux": "linux_release.x86_64"}
    return target in patterns and any(p.is_file() and p.stat().st_size for p in folder.glob(patterns[target]))


def describe(tool: str, row: dict | None = None) -> dict:
    row = row or load_config()[tool]
    t = TOOLS[tool]
    found = detect(tool)
    exe, reason = None, ""
    if row["path"]:
        try:
            exe = _executable(tool, row["path"])
        except ToolError as e:
            reason = str(e)
    elif found:
        exe = found[0]
    else:
        reason = _missing_reason(tool)
    ver = version(tool, exe) if exe else ""
    if exe and not row["enabled"]:
        reason = "已停用"
    out = {"id": tool, "label": t["label"], "uses": t["uses"], "url": t["url"], "enabled": row["enabled"], "custom_path": row["path"],
           "path": str(exe or ""), "version": ver, "usable": bool(exe and row["enabled"]), "reason": reason,
           "candidates": [str(p) for p in found], "notes": []}
    if tool == "godot" and exe and ver and not godot_templates(ver):
        out["notes"].append("还没有网页导出模板。在 Godot 的 编辑器 → 管理导出模板 里安装后才能导出网页")
    if tool == "unity" and exe:
        support = exe.parents[3] / "PlaybackEngines/WebGLSupport" if MAC else exe.parent / "Data/PlaybackEngines/WebGLSupport"
        if not support.is_dir():
            out["notes"].append("没有安装 WebGL Build Support 模块,在 Unity Hub 里添加后才能构建网页")
    return out


def status() -> list[dict]:
    cfg = load_config()
    return [describe(t, cfg[t]) for t in TOOLS]


def require(tool: str) -> tuple[Path, dict]:
    if tool not in TOOLS:
        raise ToolError(f"不支持的软件:{tool}")
    d = describe(tool)
    if not d["usable"]:
        raise ToolError(f"这个软件不可用,可在「设置 → 游戏开发工具」里指定路径或启用:{d['label']}({d['reason'] or '未知原因'})")
    return Path(d["path"]), d


# ---------------------------------------------------------------- run
def _kill(p: subprocess.Popen) -> None:
    if WIN:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True, check=False)
        return
    try:
        os.killpg(p.pid, signal.SIGTERM)
        p.wait(8)
    except subprocess.TimeoutExpired:
        os.killpg(p.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass


# 这些软件在脚本出错时常常仍以 0 退出,所以还要看日志
_FAIL = {"blender": re.compile(r"^(?:Traceback \(most recent call last\)|Error: (?!.*not saved))", re.M),
         "unreal": re.compile(r"^(?:\[.*?\])*LogPython: Error:", re.M),
         "unity": re.compile(r"(?:error CS\d+:|^Aborting batchmode|executeMethod .* threw exception)", re.M),
         "godot": re.compile(r"^\s*(?:SCRIPT ERROR|ERROR: (?:Cannot|Can't|Failed|Project export)|Parse Error)", re.M)}


def run(tool: str, args: list[str], log_dir: Path, *, cwd: Path | None = None, timeout: float = 1800, exe: Path | None = None) -> dict:
    """前台运行并写日志;超时会结束整个进程组。返回 {ok, code, log, seconds, tail}。"""
    if exe is None:
        exe, _ = require(tool)
    log_dir.mkdir(parents=True, exist_ok=True)
    log = log_dir / f"{datetime.now():%Y%m%d-%H%M%S-%f}-{tool}.log"
    t0 = time.monotonic()
    kw = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if WIN else {"start_new_session": True}
    timed_out = False
    with log.open("w", encoding="utf-8", errors="replace") as f:
        f.write("$ " + " ".join([str(exe), *args]) + "\n")
        f.flush()
        p = subprocess.Popen([str(exe), *args], stdout=f, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, cwd=cwd, **kw)
        try:
            p.wait(timeout)
        except subprocess.TimeoutExpired:
            timed_out = True
            _kill(p)
        except BaseException:
            _kill(p)
            raise
    text = log.read_text(encoding="utf-8", errors="replace")
    ok = not timed_out and p.returncode == 0 and not _FAIL[tool].search(text)
    return {"ok": ok, "code": p.returncode, "timed_out": timed_out, "log": str(log), "seconds": round(time.monotonic() - t0, 1),
            "tail": "\n".join(text.splitlines()[-25:])}


def test(tool: str, log_dir: Path) -> dict:
    """真实启动一次最小脚本,确认能无界面运行。Unreal 与 Unity 需要工程才能启动,只核对安装。"""
    exe, d = require(tool)
    if tool == "blender":
        r = run(tool, ["-b", "--factory-startup", "--python-exit-code", "1", "--python-expr", "import bpy; print('GAMEAGENTS_OK', bpy.app.version_string)"],
                log_dir, timeout=90)
        ok = r["ok"] and "GAMEAGENTS_OK" in Path(r["log"]).read_text(encoding="utf-8", errors="replace")
        return {"ok": ok, "message": f"可以无界面运行:Blender {d['version']}" if ok else r["tail"], "log": r["log"]}
    if tool == "godot":
        r = run(tool, ["--headless", "--script", str(SCRIPTS / "godot_ping.gd")], log_dir, cwd=SCRIPTS, timeout=60)
        ok = r["ok"] and "GAMEAGENTS_OK" in Path(r["log"]).read_text(encoding="utf-8", errors="replace")
        return {"ok": ok, "message": f"可以无界面运行:Godot {d['version']}" if ok else r["tail"], "log": r["log"]}
    if tool == "unreal":
        uat = _uat(exe)
        ok = bool(d["version"]) and uat.is_file()
        return {"ok": ok, "message": f"已找到引擎和打包工具,首次用工程启动会编译着色器,耗时较长:Unreal Engine {d['version']}" if ok else f"没有找到打包工具:{uat}"}
    return {"ok": bool(d["version"]), "message": f"已找到编辑器,运行时需要你在 Unity Hub 里已激活许可证:Unity {d['version']}"}


# ---------------------------------------------------------------- per tool
def _file(p, suffixes: tuple[str, ...], what: str) -> Path:
    p = Path(p).expanduser().resolve()
    if not p.is_file() or p.suffix.lower() not in suffixes:
        raise ToolError(f"{what}不存在或类型不对:{p}")
    return p


def blender_script(script, log_dir: Path, blend=None, args=(), timeout=1800) -> dict:
    a = ["-b"] + ([str(_file(blend, (".blend",), "Blender 文件"))] if blend else ["--factory-startup"])
    return run("blender", a + ["--python-exit-code", "1", "--python", str(_file(script, (".py",), "脚本")), "--", *args], log_dir, timeout=timeout)


def blender_convert(src, dst, log_dir: Path, ratio: float = 1.0, timeout=900) -> dict:
    src = _file(src, (".blend", ".fbx", ".obj", ".glb", ".gltf", ".stl", ".ply", ".usd", ".usdz", ".usdc"), "模型")
    dst = Path(dst).expanduser().resolve()
    if dst.suffix.lower() != ".glb":
        raise ToolError("输出必须是 .glb")
    if not 0 < ratio <= 1:
        raise ToolError("--ratio 须在 0–1 之间")
    dst.parent.mkdir(parents=True, exist_ok=True)
    r = blender_script(SCRIPTS / "blender_to_glb.py", log_dir, args=[str(src), str(dst), str(ratio)], timeout=timeout)
    r["ok"] = r["ok"] and dst.is_file()
    r["output"] = str(dst)
    return r


def _uat(exe: Path) -> Path:
    return unreal_root(exe) / "Engine/Build/BatchFiles" / ("RunUAT.bat" if WIN else "RunUAT.sh")


def unreal_script(uproject, script, log_dir: Path, args=(), timeout=3600) -> dict:
    up, sc = _file(uproject, (".uproject",), "Unreal 工程"), _file(script, (".py",), "脚本")
    cmd = " ".join([f'"{sc}"' if " " in str(sc) else str(sc), *args])
    return run("unreal", [str(up), "-run=pythonscript", f"-script={cmd}", "-unattended", "-nopause", "-nosplash", "-nullrhi", "-stdout", "-FullStdOutLogOutput"],
               log_dir, timeout=timeout)


def unreal_package(uproject, out, log_dir: Path, platform: str = "", timeout=14400, configuration: str = "Shipping") -> dict:
    up = _file(uproject, (".uproject",), "Unreal 工程")
    exe, _ = require("unreal")
    platform = platform or ("Mac" if MAC else "Win64" if WIN else "Linux")
    out = Path(out).expanduser().resolve()
    out.mkdir(parents=True, exist_ok=True)
    return run("unreal", ["BuildCookRun", f"-project={up}", "-noP4", f"-platform={platform}", f"-clientconfig={configuration}", "-build", "-cook", "-stage", "-pak",
                          "-archive", f"-archivedirectory={out}", "-unattended", "-utf8output"], log_dir, timeout=timeout, exe=_uat(exe))


def unreal_remote(path: str = "", body: dict | None = None, timeout=30) -> dict:
    """编辑器里开着的 Remote Control API(插件由用户启用),只连本机。path 空 = 查询接口信息。"""
    if path and not re.fullmatch(r"/?remote/[A-Za-z0-9_\-/]+", path):
        raise ToolError("接口路径必须以 /remote/ 开头")
    require("unreal")
    url = f"http://127.0.0.1:{REMOTE_PORT}/{(path or 'remote/info').lstrip('/')}"
    req = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None, method="PUT" if body is not None else "GET",
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=timeout) as r:
            raw = r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        raise ToolError(f"Unreal 返回 {e.code}:{e.read().decode('utf-8', 'replace')[:500]}") from None
    except OSError:
        raise ToolError("连不上 Unreal 编辑器。请在编辑器里启用 Remote Control API 插件并打开工程") from None
    try:
        return {"ok": True, "result": json.loads(raw) if raw.strip() else None}
    except ValueError:
        return {"ok": True, "result": raw}


def unity_editor_for(project: Path) -> Path:
    """工程写明了编辑器版本:有同版本就用同版本,没有就停下,不拿别的版本打开(会升级工程文件)。"""
    exe, d = require("unity")
    m = re.search(r"m_EditorVersion:\s*(\S+)", (project / "ProjectSettings/ProjectVersion.txt").read_text(encoding="utf-8"))
    if not m or m[1] == d["version"]:
        return exe
    hit = next((p for p in detect("unity") if version("unity", p) == m[1]), None)
    if hit is None:
        raise ToolError(f"工程需要 Unity {m[1]},本机没有这个版本(当前 {d['version'] or '未知'})")
    return hit


def unity_method(project, method: str, log_dir: Path, args=(), timeout=7200) -> dict:
    p = Path(project).expanduser().resolve()
    if not (p / "ProjectSettings/ProjectVersion.txt").is_file():
        raise ToolError(f"不是 Unity 工程:{p}")
    if not re.fullmatch(r"[A-Za-z_][\w.]*\.[A-Za-z_]\w*", method):
        raise ToolError("--method 须为 类名.静态方法名")
    return run("unity", ["-batchmode", "-nographics", "-quit", "-projectPath", str(p), "-executeMethod", method, "-logFile", "-", *args],
               log_dir, timeout=timeout, exe=unity_editor_for(p))


def _godot_project(project) -> Path:
    p = Path(project).expanduser().resolve()
    p = p.parent if p.name == "project.godot" else p
    if not (p / "project.godot").is_file():
        raise ToolError(f"不是 Godot 工程(缺少 project.godot):{p}")
    return p


def godot_script(project, script, log_dir: Path, args=(), timeout=1800) -> dict:
    p, sc = _godot_project(project), _file(script, (".gd",), "脚本")
    return run("godot", ["--headless", "--path", str(p), "--script", str(sc), "--", *args], log_dir, cwd=p, timeout=timeout)


def godot_import(project, log_dir: Path, timeout=1800) -> dict:
    p = _godot_project(project)
    return run("godot", ["--headless", "--path", str(p), "--import"], log_dir, cwd=p, timeout=timeout)


def godot_export(project, preset: str, out, log_dir: Path, debug: bool = False, timeout=3600) -> dict:
    p = _godot_project(project)
    presets = p / "export_presets.cfg"
    names = re.findall(r'^name="(.+?)"', presets.read_text(encoding="utf-8"), re.M) if presets.is_file() else []
    if preset not in names:
        raise ToolError(f"导出预设 {preset!r} 不存在。已有:{', '.join(names) or '无'}。先写 export_presets.cfg 或在编辑器里添加")
    out = Path(out).expanduser().resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    r = run("godot", ["--headless", "--path", str(p), "--export-debug" if debug else "--export-release", preset, str(out)], log_dir, cwd=p, timeout=timeout)
    r["ok"] = r["ok"] and out.is_file()
    r["output"] = str(out)
    return r


def prompt_summary() -> str:
    """注入运行提示词的一段:哪些软件可用、入口命令是什么。"""
    lines = []
    for row in status():
        if row["usable"]:
            lines.append(f"- {row['label']} {row['version']}:可用。入口 `python3 code/gametool.py {row['id']} --help`" + "".join(f";{n}" for n in row["notes"]))
        else:
            lines.append(f"- {row['label']}:不可用({row['reason']})")
    return "\n".join(lines)
