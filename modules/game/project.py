"""游戏源码目录的骨架、第三方库、检查、构建与打包。"""
from __future__ import annotations

import hashlib
import html as html_lib
import json
import posixpath
import re
import shutil
import urllib.parse
import zipfile
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path

from . import (ENGINES, SYSTEMS, TEMPLATES, VENDOR, VENDOR_THREE, GameError, project_settings, read_json, write_json)

CODE = {".js", ".mjs"}
TEXT = CODE | {".html", ".css", ".json", ".svg", ".txt", ".glsl", ".vert", ".frag"}
IMAGES = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg", ".avif"}
AUDIO = {".mp3", ".ogg", ".m4a", ".wav", ".aac", ".opus", ".webm"}
RUNTIME = TEXT | IMAGES | AUDIO | {".glb", ".gltf", ".bin", ".ktx2", ".basis", ".hdr", ".wasm", ".woff2", ".woff", ".ttf", ".otf",
                                   ".atlas", ".fnt", ".tmj", ".tsj", ".tmx", ".tsx", ".xml", ".csv", ".data", ".pck", ".ico", ".webmanifest", ".mp4"}
FILE_LIMIT = 25 * 1024 * 1024
TOTAL_WARN = 50 * 1024 * 1024
ASCII_NAME = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9._\-]*$")
EXTERNAL = re.compile(r"""(?:https?:|wss?:)?//[A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)+[^\s"'`)<>]*""")
IMPORT = re.compile(r"""(?:\bfrom\s*|\bimport\s*\(\s*|\bimport\s+)["']([^"']+)["']""")
LITERAL = re.compile(r"""["'`](\.{0,2}/?[A-Za-z0-9_\-./]+\.(?:json|png|jpe?g|webp|gif|svg|mp3|ogg|m4a|wav|glb|gltf|woff2?|ttf|otf|ktx2|hdr|wasm|css))["'`]""")
SECRET = re.compile(r"(?:sk-[A-Za-z0-9_\-]{20,}|AIza[0-9A-Za-z_\-]{30,}|AKIA[0-9A-Z]{16}|gh[pousr]_[A-Za-z0-9]{30,}|-----BEGIN [A-Z ]*PRIVATE KEY-----)")


def app_dir(base: Path) -> Path:
    return base / "game" / "app"


def dist_dir(base: Path) -> Path:
    return base / "game" / "dist"


def has_app(base: Path) -> bool:
    from . import engines
    name = engines.engine(base)
    if name == "unity":
        return (engines.root(base) / "ProjectSettings/ProjectVersion.txt").is_file()
    if name in engines.REQUIRED:
        return (engines.root(base) / engines.REQUIRED[name][0]).is_file()
    return (app_dir(base) / "index.html").is_file()


def source_files(base: Path):
    from . import engines
    if engines.engine(base) in engines.NATIVE:
        yield from engines.source_files(base)
    else:
        yield from (path for path, _, runtime in _web_files(app_dir(base)) if runtime)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def hash_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024*1024), b""):
            h.update(chunk)
    return h.hexdigest()


# ---------------------------------------------------------------- scaffold
def init(slug: str, base: Path, engine: str | None = None, title: str | None = None, lang: str | None = None, unity_version: str | None = None) -> dict:
    cfg = project_settings(base)
    if engine is None:
        contract = read_json(base / "game/tech/data_contract.json", {}) or {}
        engine = cfg["engine"] if cfg["engine"] != "auto" else contract.get("engine") or cfg["engine"]
    from . import engines
    if cfg["engine"] != "auto" and engine != cfg["engine"]:
        raise GameError("指定引擎与项目设置不一致，请先在项目设置中更改引擎")
    if engines.is_native(base) and engine not in engines.NATIVE:
        raise GameError("原生游戏需要 Unity / Godot / Unreal")
    if not engines.is_native(base) and engine == "unreal":
        raise GameError("Unreal Engine 只支持原生游戏，请新建原生游戏项目")
    if engine not in ENGINES:
        raise GameError(f"请用 --engine 指定渲染引擎:{' / '.join(ENGINES)}")
    app = app_dir(base)
    if app.is_dir() and any(app.iterdir()):
        raise GameError("game/app 已有内容,不覆盖")
    if lang is None:
        out = (read_json(base / "settings.json", {}) or {}).get("output") or {}
        lang = str(out.get("language") or "zh")
    text = "zh" if lang.lower().startswith(("zh", "中")) else "en"
    title = (title or slug).strip()
    meta = {"id": slug, "title": title, "version": "0.1.0", "engine": engine, "scaffold": True,
            "orientation": cfg["orientation"], "platform": cfg["platform"], "seed": 1}
    if engine in engines.NATIVE:
        from . import unity
        if unity_version and engine != "unity":
            raise GameError("--unity-version 只能用于 unity")
        result = unity.scaffold(base, unity_version) if engine == "unity" else engines.scaffold(base, engine)
        write_json(app / "game.json", meta)
        return {"engine": engine, "app": str(app), "vendor": [], **result}
    if unity_version:
        raise GameError("--unity-version 只能用于 unity")
    shutil.copytree(TEMPLATES / "common", app, dirs_exist_ok=True)
    shutil.copytree(TEMPLATES / engine, app, dirs_exist_ok=True)
    for directory in ("data", "assets"):
        (app / directory).mkdir(exist_ok=True)
    shutil.copy2(TEMPLATES / "text" / f"{text}.json", app / "data" / "text.json")
    maps = {"phaser": {"phaser": "./vendor/phaser/phaser.esm.min.js"},
            "threejs": {"three": "./vendor/three/three.module.js", "three/addons/": "./vendor/three/addons/"}}
    head = f'<script type="importmap">{json.dumps({"imports": maps[engine]})}</script>' if engine in maps else ""
    page = (app / "index.html").read_text(encoding="utf-8")
    page = page.replace("{{TITLE}}", html_lib.escape(title)).replace("{{LANG}}", "zh-CN" if text == "zh" else "en").replace("{{HEAD}}", head)
    (app / "index.html").write_text(page, encoding="utf-8")
    write_json(app / "game.json", meta)
    vendored = vendor(base)
    return {"engine": engine, "app": str(app), "vendor": vendored}


def vendor(base: Path) -> list[str]:
    """按 game.json 的引擎补齐第三方库;three/addons 只复制源码实际引用到的文件及其依赖。"""
    app = app_dir(base)
    engine = (read_json(app / "game.json", {}) or {}).get("engine")
    out: list[str] = []

    def put(src: Path, rel: str):
        dst = app / "vendor" / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        if not dst.is_file() or dst.read_bytes() != src.read_bytes():
            shutil.copy2(src, dst)
        out.append("vendor/" + rel)

    if engine == "phaser":
        for n in ("phaser.esm.min.js", "LICENSE.md", "VERSION.json"):
            put(VENDOR / "phaser" / n, "phaser/" + n)
    elif engine == "threejs":
        put(VENDOR_THREE / "three.module.js", "three/three.module.js")
        put(VENDOR_THREE / "LICENSE", "three/LICENSE.txt")
        jsm, todo = VENDOR_THREE / "jsm", []
        for f in sorted((app / "src").rglob("*")):
            if f.suffix in CODE:
                todo += [m[len("three/addons/"):] for m in IMPORT.findall(f.read_text(encoding="utf-8")) if m.startswith("three/addons/")]
        seen: set[str] = set()
        while todo:
            rel = posixpath.normpath(todo.pop())
            if rel in seen:
                continue
            seen.add(rel)
            src = jsm / rel
            if rel.startswith("..") or not src.is_file():
                raise GameError(f"three/addons/{rel} 不在随程序附带的版本里")
            put(src, "three/addons/" + rel)
            todo += [posixpath.join(posixpath.dirname(rel), m) for m in IMPORT.findall(src.read_text(encoding="utf-8")) if m.startswith(".")]
    return out


# ---------------------------------------------------------------- check
class _Refs(HTMLParser):
    def __init__(self):
        super().__init__()
        self.refs: list[tuple[str, str]] = []
        self.importmap = ""
        self._in_map = False
        self.inline: list[str] = []
        self._in_script = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        for k in ("src", "href", "poster", "data"):
            if a.get(k) and not (tag == "a" and k == "href"):
                self.refs.append((tag, a[k]))
        self._in_map = tag == "script" and a.get("type") == "importmap"
        self._in_script = tag == "script" and not a.get("src") and not self._in_map

    def handle_endtag(self, tag):
        if tag == "script":
            self._in_map = self._in_script = False

    def handle_data(self, data):
        if self._in_map:
            self.importmap += data
        elif self._in_script:
            self.inline.append(data)


def strip_comments(src: str) -> str:
    """去掉 JS / CSS 注释,保留字符串与换行(行号不变)。"""
    pat = re.compile(r"""("(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|`(?:\\.|[^`\\])*`)|(/\*.*?\*/)|((?<![:\\])//[^\n]*)""", re.S)
    return pat.sub(lambda m: m.group(1) if m.group(1) is not None else "\n" * m.group(0).count("\n"), src)


def _exact(root: Path, rel: str) -> bool:
    """大小写也要一致:macOS / Windows 上能打开的错误大小写,部署到 Linux 会 404。"""
    cur = root
    for part in rel.split("/"):
        if not cur.is_dir() or part not in {p.name for p in cur.iterdir()}:
            return False
        cur = cur / part
    return cur.is_file()


def _is_local(ref: str) -> bool:
    return not re.match(r"^(?:[a-z][a-z0-9+.\-]*:|//|#)", ref, re.I)


def check(base: Path) -> dict:
    """静态检查 game/app。errors 非空 = 不通过;warnings 只提示。"""
    app = app_dir(base)
    from . import engines
    name = engines.engine(base)
    configured = project_settings(base)["engine"]
    try:
        meta = read_json(app / "game.json", {})
        if not isinstance(meta, dict) or not isinstance(meta.get("scaffold", False), bool):
            raise GameError("game.json 必须是对象，scaffold 必须是布尔值 true 或 false")
        if "engine" in meta and meta["engine"] not in ENGINES:
            raise GameError("game.json 中的引擎无效")
    except GameError as exc:
        return {"ok": False, "errors": [str(exc)], "warnings": [], "files": 0, "bytes": 0}
    if configured != "auto" and name != configured:
        return {"ok": False, "errors": ["工程引擎与项目设置不匹配"], "warnings": [], "files": 0, "bytes": 0}
    if name in engines.NATIVE:
        return engines.check(base)
    errors: list[str] = []
    warnings: list[str] = []
    if not (app / "index.html").is_file():
        return {"ok": False, "errors": ["缺少 game/app/index.html(先运行 game.py init)"], "warnings": [], "files": 0, "bytes": 0}
    files = sorted(p for p in app.rglob("*") if p.is_file() and not any(q.startswith(".") for q in p.relative_to(app).parts))
    total = 0
    for f in app.rglob("*"):
        if f.is_symlink():
            errors.append(f"{f.relative_to(app).as_posix()}:不能使用符号链接")
    try:
        meta = read_json(app / "game.json")
        for k in ("id", "title", "version", "engine"):
            if not (isinstance(meta, dict) and str(meta.get(k) or "").strip()):
                errors.append(f"game.json:缺少 {k}")
        if isinstance(meta, dict) and meta.get("version") and not re.fullmatch(r"\d+\.\d+\.\d+", str(meta["version"])):
            errors.append("game.json:version 须为 主.次.修订 格式")
    except GameError as e:
        errors.append(str(e))
    page = _Refs()
    page.feed((app / "index.html").read_text(encoding="utf-8"))
    imports: dict[str, str] = {}
    if page.importmap.strip():
        try:
            imports = json.loads(page.importmap).get("imports") or {}
        except ValueError as e:
            errors.append(f"index.html:importmap 不是有效的 JSON:{e}")

    def need(where: str, ref: str, rel_dir: str = ""):
        path = urllib.parse.unquote(ref.split("?")[0].split("#")[0])
        if not path:
            return
        if path.startswith("/"):
            errors.append(f"{where}:{ref} 用了以 / 开头的绝对路径,放到子目录就会失效,改成 ./ 相对路径")
            return
        rel = posixpath.normpath(posixpath.join(rel_dir, path))
        if rel.startswith(".."):
            errors.append(f"{where}:{ref} 超出 game/app")
        elif not _exact(app, rel):
            errors.append(f"{where}:引用的文件不存在(或大小写不一致):{ref}")

    for tag, ref in page.refs:
        if _is_local(ref):
            need("index.html", ref)
        elif not ref.startswith(("data:", "blob:", "#")):
            errors.append(f"index.html:<{tag}> 引用外部地址 {ref}")
    contract = False
    for f in files:
        rel = f.relative_to(app).as_posix()
        size = f.stat().st_size
        total += size
        in_vendor = rel.startswith("vendor/")
        if not in_vendor and not all(ASCII_NAME.fullmatch(p) for p in rel.split("/")):
            errors.append(f"{rel}:文件名只能用英文字母、数字和 - _ .")
        if size > FILE_LIMIT:
            errors.append(f"{rel}:单文件 {size / 1048576:.1f} MB,上限 25 MB")
        if f.suffix.lower() not in TEXT:
            continue
        try:
            text = f.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            errors.append(f"{rel}:不是 UTF-8 编码")
            continue
        if f.suffix == ".json":
            try:
                json.loads(text)
            except ValueError as e:
                errors.append(f"{rel}:不是有效的 JSON:{e}")
        if in_vendor:
            continue
        if SECRET.search(text):
            errors.append(f"{rel}:疑似包含密钥。网页里的内容任何玩家都能看到,必须移除")
        if f.suffix in CODE | {".css", ".html"}:
            body = strip_comments(text) if f.suffix != ".html" else re.sub(r"<!--.*?-->", "", text, flags=re.S)
            for url in EXTERNAL.findall(body):
                if "www.w3.org/" not in url:
                    errors.append(f"{rel}:引用外部地址 {url[:80]}(游戏必须离线可用,资源放进 game/app)")
            if f.suffix == ".css":
                for ref in re.findall(r"url\(\s*['\"]?([^'\")]+)", body):
                    if _is_local(ref):
                        need(rel, ref, posixpath.dirname(rel))
        if f.suffix in CODE:
            contract = contract or "__GAME__" in text
            for ref in IMPORT.findall(body):
                if ref.startswith("."):
                    need(rel, ref, posixpath.dirname(rel))
                elif _is_local(ref) or ":" not in ref:
                    hit = next((k for k in imports if ref == k or (k.endswith("/") and ref.startswith(k))), None)
                    if hit is None:
                        errors.append(f"{rel}:import '{ref}' 没有在 index.html 的 importmap 里登记")
                    else:
                        need(rel, imports[hit] + ref[len(hit):])
            for ref in LITERAL.findall(body):
                # 运行时按页面地址解析;也接受以模块为基准的写法(new URL(ref, import.meta.url))
                bases = ("", posixpath.dirname(rel))
                if ref.startswith("/"):
                    need(rel, ref)
                elif "/" in ref and not any(_exact(app, posixpath.normpath(posixpath.join(b, ref))) for b in bases):
                    errors.append(f"{rel}:引用的文件不存在(或大小写不一致):{ref}")
    if not contract:
        errors.append("源码里没有 window.__GAME__ 契约(见 docs/web_game.md),试玩页和自动测试都要用它")
    if total > TOTAL_WARN:
        warnings.append(f"总体积 {total / 1048576:.1f} MB,首次加载会很慢")
    return {"ok": not errors, "errors": errors, "warnings": warnings, "files": len(files), "bytes": total}


def check_data(base: Path) -> dict:
    """策划数据:能解析、ID 唯一、地图尺寸自洽。只查已经存在的文件。"""
    errors, seen = [], 0
    from . import engines
    runtime_data = engines.map_path("game/app/data", engines.engine(base)).removeprefix("game/")
    for sub in ("systems", "levels", "narrative", "bible", "design", "tech", "balance", "audio", "art", runtime_data):
        for f in sorted((base / "game" / sub).rglob("*.json")):
            seen += 1
            rel = f.relative_to(base).as_posix()
            try:
                doc = read_json(f)
            except GameError as e:
                errors.append(f"{rel}:{e}")
                continue
            for key, rows in (doc.items() if isinstance(doc, dict) else [("", doc)]):
                if isinstance(rows, list):
                    ids = [r["id"] for r in rows if isinstance(r, dict) and isinstance(r.get("id"), str)]
                    dup = sorted({i for i in ids if ids.count(i) > 1})
                    if dup:
                        errors.append(f"{rel}:{key} 里 id 重复:{', '.join(dup[:5])}")
            if f.name == "map.json" and isinstance(doc, dict):
                size = doc.get("size") or []
                for layer in doc.get("layers") or []:
                    cells = layer.get("data") if isinstance(layer, dict) else None
                    if cells and len(size) == 2 and not isinstance(cells[0], list) and len(cells) != size[0] * size[1]:
                        errors.append(f"{rel}:图层 {layer.get('id')} 有 {len(cells)} 格,应为 {size[0]}×{size[1]}")
    levels = read_json(base / "game/systems/level_system.json") if not errors else None
    if isinstance(levels, dict):
        ids = {r.get("id") for r in levels.get("levels") or [] if isinstance(r, dict)}
        for r in levels.get("levels") or []:
            for u in [r.get("unlock")] if isinstance(r.get("unlock"), str) else r.get("unlock") or []:
                if re.fullmatch(r"LVL-[\w\-]+", str(u)) and u not in ids:
                    errors.append(f"level_system.json:{r.get('id')} 的解锁条件引用了不存在的关卡 {u}")
        for d in sorted((base / "game/levels").glob("LVL-*")):
            if d.is_dir() and d.name not in ids:
                errors.append(f"game/levels/{d.name} 不在 level_system.json 里")
    return {"ok": not errors, "errors": errors, "warnings": [] if seen else ["game/ 下还没有策划数据"], "files": seen}


def check_systems(base: Path) -> dict:
    from .dag import read_systems
    try:
        s = read_systems(base)
    except GameError as e:
        return {"ok": False, "errors": [str(e)], "warnings": []}
    if s is None:
        return {"ok": False, "errors": ["缺少 game/systems/architecture.json"], "warnings": []}
    warnings = []
    optional = [k for k in SYSTEMS if s[k] and k not in ("tutorial", "reward")]
    if project_settings(base)["scale"] == "small" and len(optional) > 4:
        warnings.append(f"小游戏启用了 {len(optional)} 个可选系统:{', '.join(optional)}")
    return {"ok": True, "errors": [], "warnings": warnings, "enabled": [k for k in SYSTEMS if s[k]]}


def check_assets(base: Path) -> dict:
    """素材清单 game/assets/manifest.json 与 game/app/assets 互相对得上,来源与授权不为空。"""
    app = app_dir(base)
    doc = read_json(base / "game/assets/manifest.json", {"assets": []})
    rows = doc.get("assets") if isinstance(doc, dict) else doc
    errors, warnings, listed = [], [], set()
    for i, r in enumerate(rows or []):
        if not isinstance(r, dict) or not r.get("id") or not r.get("path"):
            errors.append(f"manifest 第 {i + 1} 条缺少 id 或 path")
            continue
        rel = str(r["path"]).removeprefix("game/app/").removeprefix("./")
        listed.add(rel)
        if ".." in Path(rel).parts or not _exact(app, rel):
            errors.append(f"文件不存在:{r['id']} {r['path']}")
        for k in ("source", "license"):
            if not str(r.get(k) or "").strip():
                errors.append(f"{r['id']}:缺少 {k}")
    from . import engines
    assets_root = base / engines.map_path("game/app/assets", engines.engine(base))
    for f in sorted(assets_root.rglob("*")):
        rel = f.relative_to(app).as_posix()
        if not f.is_file() or f.name.startswith("."):
            continue
        if f.suffix.lower() in IMAGES | AUDIO | {".glb", ".gltf", ".fbx", ".obj", ".blend", ".woff2", ".ttf", ".otf"} and rel not in listed:
            errors.append(f"{rel}:没有在 game/assets/manifest.json 登记")
        if f.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}:
            from PIL import Image
            try:
                with Image.open(f) as im:
                    if max(im.size) > 4096:
                        errors.append(f"{rel}:{im.size[0]}×{im.size[1]},超过多数手机支持的 4096")
                    elif max(im.size) > 2048:
                        warnings.append(f"{rel}:{im.size[0]}×{im.size[1]},手机上建议不超过 2048")
            except Exception:  # noqa: BLE001
                errors.append(f"{rel}:图片打不开")
    return {"ok": not errors, "errors": errors, "warnings": warnings, "assets": len(listed)}


# ---------------------------------------------------------------- build / package
def build(base: Path) -> dict:
    from modules import file_lock
    with file_lock.locked(base / "runs/.unity-build.lock"):
        return _build(base)


def _web_files(app: Path):
    for path in sorted(app.rglob("*")):
        rel = path.relative_to(app)
        if any(part.startswith(".") for part in rel.parts):
            continue
        if path.is_symlink():
            raise GameError(f"源码包含符号链接: {rel}")
        if path.is_file():
            runtime = path.suffix.lower() in RUNTIME or rel.parts[0] == "vendor"
            yield path, rel.as_posix(), runtime


def _build_id(info: dict) -> str:
    # Identical binaries may have different acceptance criteria or platform targets.
    keys = ("id", "version", "engine", "mode", "target", "entry", "scaffold",
            "source_sha256", "platform", "orientation", "files")
    payload = json.dumps({key: info.get(key) for key in keys}, sort_keys=True, separators=(",", ":"))
    return f"{info['version']}+{sha256(payload.encode())[:12]}"


def _build(base: Path) -> dict:
    from . import unity, engines
    res = check(base)
    if not res["ok"]:
        raise GameError("检查未通过,没有构建:\n- " + "\n- ".join(res["errors"][:20]))
    app, dist = app_dir(base), dist_dir(base)
    tmp = dist.with_name(".dist-tmp")
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    rows, skipped = [], []
    extra = {}
    try:
        if engines.is_native(base):
            extra = engines.native_build(base, tmp)
        elif engines.engine(base) == "godot":
            engines.godot_web(base, tmp)
        elif unity.is_unity(base):
            unity.web_build(base, tmp)
        else:
            for f, rel, runtime in _web_files(app):
                if not runtime:
                    skipped.append(rel)
                    continue
                dst = tmp / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(f, dst)
        for dst in sorted(tmp.rglob("*")):
            if dst.is_symlink():
                raise GameError("构建包含符号链接，不能发布")
            if not dst.is_file():
                continue
            rows.append({"path": dst.relative_to(tmp).as_posix(), "bytes": dst.stat().st_size, "sha256": hash_file(dst)})
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    meta = read_json(app / "game.json")
    cfg = project_settings(base)
    info = {"id": meta["id"], "title": meta["title"], "version": meta["version"], "engine": meta["engine"],
            "manifest_version": 2, "platform": cfg["platform"], "orientation": cfg["orientation"],
            "built_at": datetime.now().astimezone().isoformat(timespec="seconds"), "bytes": sum(r["bytes"] for r in rows), "files": rows}
    info.update(extra)
    info["scaffold"] = bool(meta.get("scaffold", False))
    if meta["engine"] in engines.NATIVE:
        info["source_sha256"] = engines.source_digest(base)
    if meta["engine"] == "unity":
        info["unity_version"] = unity.version(base)
    info["build"] = _build_id(info)
    write_json(tmp / "build.json", info)
    old = dist.with_name(".dist-old")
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
    return {"build": info["build"], "files": len(rows), "bytes": info["bytes"], "skipped": skipped, "warnings": res["warnings"]}


def verify_dist(base: Path) -> dict:
    dist = dist_dir(base)
    info = read_json(dist / "build.json")
    if not isinstance(info, dict):
        raise GameError("还没有构建产物,先运行 game.py build")
    if dist.is_symlink() or any(p.is_symlink() for p in dist.rglob("*")):
        raise GameError("game/dist 包含符号链接，请重新构建")
    rows = info.get("files")
    if not isinstance(rows, list) or not rows or not all(
        isinstance(r, dict) and isinstance(r.get("path"), str) and isinstance(r.get("sha256"), str) for r in rows
    ):
        raise GameError("构建文件清单无效，请重新构建")
    want = {r["path"]: r["sha256"] for r in rows}
    if len(want) != len(rows) or not info.get("build"):
        raise GameError("构建清单重复或缺少版本，请重新构建")
    if info.get("manifest_version") == 2:
        expected = _build_id(info) if info.get("version") else None
    elif "manifest_version" not in info:
        # Original web builds used only the ordered file hashes.
        digest = sha256("\n".join(f"{r['path']} {r['sha256']}" for r in rows).encode())[:12]
        expected = f"{info.get('version')}+{digest}"
    else:
        raise GameError("构建清单版本不支持，请重新构建")
    if info["build"] != expected:
        raise GameError("构建清单与版本号不一致，请重新构建")
    have = {p.relative_to(dist).as_posix() for p in dist.rglob("*") if p.is_file()} - {"build.json"}
    bad = sorted(set(want) ^ have) + [p for p in sorted(set(want) & have) if hash_file(dist / p) != want[p]]
    if bad:
        raise GameError("game/dist 在构建后被改过,请重新 build:" + ", ".join(bad[:5]))
    return info


def ensure_current_source(base: Path, info: dict) -> None:
    """Require the selected engine, target and sources to match the tested player."""
    from . import engines
    if info.get("engine") and info["engine"] != engines.engine(base):
        raise GameError("项目引擎已变化，请重新构建并测试")
    if (info.get("mode") == "native") != engines.is_native(base):
        raise GameError("项目类型与构建不匹配，请重新构建并测试")
    cfg = project_settings(base)
    if cfg["engine"] != "auto" and cfg["engine"] != info.get("engine"):
        raise GameError("工程引擎与项目设置不匹配，请检查设置并重新构建")
    if info.get("manifest_version") == 2 and any(info.get(k) != cfg[k] for k in ("platform", "orientation")):
        raise GameError("目标平台或屏幕方向已变化，请重新构建并测试")
    if info.get("engine") in engines.NATIVE:
        if info.get("source_sha256") != engines.source_digest(base):
            raise GameError("引擎源码与当前构建不一致,请重新构建并测试")
    elif info.get("engine") in ENGINES:
        expected = {row["path"]: row["sha256"] for row in info["files"]}
        actual = {rel: hash_file(path) for path, rel, runtime in _web_files(app_dir(base)) if runtime}
        if actual != expected:
            raise GameError("网页源码与当前构建不一致，请重新构建并测试")
    if engines.is_native(base) and (info.get("mode") != "native" or info.get("target") != engines.target(base)):
        raise GameError("原生构建目标已变化,请重新构建并测试")


def smoke_matches(info, smoke) -> bool:
    if not isinstance(info, dict) or not isinstance(smoke, dict) or not info.get("build"):
        return False
    if smoke.get("build") != info["build"] or smoke.get("scaffold", False) is not info.get("scaffold", False):
        return False
    if (info.get("mode") == "native") != (smoke.get("mode") == "native"):
        return False
    if info.get("manifest_version") != 2:
        return "manifest_version" not in info
    views = smoke.get("views")
    if not isinstance(views, list) or not views or not all(isinstance(v, dict) for v in views):
        return False
    if info.get("mode") == "native":
        required = {"native"}
    else:
        platform = info.get("platform")
        if platform not in ("desktop", "mobile", "both"):
            return False
        required = {"desktop", "mobile"} if platform == "both" else {platform}
    return required.issubset({v.get("view") for v in views if isinstance(v.get("view"), str)})


def package(base: Path) -> dict:
    """打包通过测试的那一份构建;测试记录的 build 与 dist 不一致就拒绝。"""
    info = verify_dist(base)
    ensure_current_source(base, info)
    if info.get("scaffold"):
        raise GameError("当前构建是空工程骨架，完成玩法后将 game.json 的 scaffold 设为 false，重新构建并测试")
    smoke = read_json(base / "game/qa/smoke.json")
    if not smoke_matches(info, smoke):
        raise GameError(f"构建 {info['build']} 还没有测试记录覆盖全部目标平台，先运行 game.py test")
    if smoke.get("ok") is not True:
        raise GameError(f"构建 {info['build']} 的测试没有通过,不能打包")
    out = base / "game" / "release"
    out.mkdir(parents=True, exist_ok=True)
    suffix = info.get("target") if info.get("mode") == "native" else "web"
    from . import SLUG_RE
    if not SLUG_RE.fullmatch(str(info.get("id") or "")) or not re.fullmatch(r"\d+\.\d+\.\d+", str(info.get("version") or "")):
        raise GameError("发布包项目名或版本号不合法")
    name = f"{info['id']}-{info['version']}-{suffix}.zip"
    tmp = out / f".{name}.tmp"
    dist = dist_dir(base)
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for rel in sorted([r["path"] for r in info["files"]] + ["build.json"]):
            zi = zipfile.ZipInfo(rel, (2020, 1, 1, 0, 0, 0))
            zi.compress_type, zi.external_attr = zipfile.ZIP_DEFLATED, ((dist / rel).stat().st_mode if suffix != "web" else 0o644) << 16
            with z.open(zi, "w", force_zip64=True) as target, (dist / rel).open("rb") as source:
                shutil.copyfileobj(source, target)
    size, digest = tmp.stat().st_size, hash_file(tmp)
    tmp.replace(out / name)
    rel = {"file": name, "bytes": size, "sha256": digest, "build": info["build"], "title": info["title"], "version": info["version"],
           "packaged_at": datetime.now().astimezone().isoformat(timespec="seconds"), "entry": info.get("entry", "index.html"), "files": len(info["files"]) + 1}
    write_json(out / "release.json", rel)
    return rel
