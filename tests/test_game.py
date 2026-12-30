"""网页游戏工具链:骨架、检查、构建、打包、流程图和试玩服务。真实浏览器测试在缺 Chromium 时跳过。"""
import json
import urllib.error
import urllib.request
import zipfile

import pytest

from modules import game
from modules.game import GameError, dag, project, serve


@pytest.fixture
def base(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMEAGENTS_DATA_DIR", str(tmp_path))
    b = tmp_path / "projects/hop"
    b.mkdir(parents=True)
    (b / "settings.json").write_text(json.dumps({"project": {"type": "web-game", "engine": "canvas2d", "scale": "small"}}))
    return b


@pytest.fixture
def built(base):
    project.init("hop", base)
    project.build(base)
    return base


@pytest.mark.parametrize("engine", game.JS_ENGINES)
def test_every_template_checks_and_builds(base, engine):
    game.write_json(base / "settings.json", {"project": {"type": "web-game", "engine": engine}})
    project.init("hop", base, engine)
    res = project.check(base)
    assert res["ok"], res
    project.build(base)
    info = json.loads((base / "game/dist/build.json").read_text())
    assert info["engine"] == engine and info["build"].startswith("0.1.0+")
    assert project.verify_dist(base)
    if engine == "canvas2d":
        assert not (base / "game/dist/vendor").exists()


def test_init_never_overwrites_a_game(built):
    main = built / "game/app/src/main.js"
    main.write_text(main.read_text() + "\n// mine\n")
    with pytest.raises(GameError):
        project.init("hop", built)
    assert "// mine" in main.read_text()


@pytest.mark.parametrize("code,word", [
    ("fetch('https://example.com/a.json');", "example.com"), ("import './missing.js';", "missing.js"), ("const k='AKIAABCDEFGHIJKLMNOP';", "main.js")])
def test_check_rejects_unsafe_or_broken_source(built, code, word):
    f = built / "game/app/src/main.js"
    f.write_text(code + "\n" + f.read_text())
    res = project.check(built)
    assert not res["ok"] and word in " ".join(res["errors"])
    with pytest.raises(GameError):
        project.build(built)


def test_same_source_gives_same_build_and_edits_change_it(built):
    first = json.loads((built / "game/dist/build.json").read_text())["build"]
    project.build(built)
    assert json.loads((built / "game/dist/build.json").read_text())["build"] == first
    f = built / "game/app/src/main.js"
    f.write_text(f.read_text() + "\n// tweak\n")
    project.build(built)
    assert json.loads((built / "game/dist/build.json").read_text())["build"] != first


def test_scaffold_cannot_be_signed_or_released(built, monkeypatch):
    from services.runtime import game_api
    monkeypatch.setattr(game_api, "_base", lambda _: built)
    info = project.verify_dist(built)
    assert info["scaffold"] is True
    game.write_json(built / "game/qa/smoke.json", {"build": info["build"], "ok": True})
    assert "骨架" in game_api.sign_guard("hop", "GH3")
    assert "骨架" in game_api.sign_guard("hop", "GH5")
    with pytest.raises(GameError, match="骨架"):
        project.package(built)


def test_package_needs_a_passing_test_of_this_build(built):
    meta = built / "game/app/game.json"
    game.write_json(meta, {**game.read_json(meta), "scaffold": False})
    project.build(built)
    with pytest.raises(GameError):
        project.package(built)
    build = json.loads((built / "game/dist/build.json").read_text())["build"]
    game.write_json(built / "game/qa/smoke.json", {"build": build, "ok": True, "views": [{"view": "desktop"}, {"view": "mobile"}]})
    res = project.package(built)
    names = zipfile.ZipFile(built / "game/release" / res["file"]).namelist()
    assert "index.html" in names and not any(n.startswith("/") or ".." in n for n in names)
    (built / "game/dist/index.html").write_text("changed by hand")
    with pytest.raises(GameError):
        project.package(built)


def test_assets_need_source_and_licence(built):
    game.write_json(built / "game/assets/manifest.json", {"assets": [{"id": "A", "path": "assets/none.png", "source": "", "license": ""}]})
    res = project.check_assets(built)
    assert not res["ok"] and any("A" in e for e in res["errors"])


@pytest.mark.parametrize("scale,source", [("small", "idea"), ("standard", "idea"), ("full", "novel")])
def test_dag_matches_scale_and_source(base, scale, source):
    (base / "settings.json").write_text(json.dumps({"project": {"type": "web-game", "engine": "phaser", "scale": scale, "source": source}}))
    dag.init("hop", base)
    nodes = {n["id"]: n for n in json.loads((base / "runs/dag.json").read_text())["nodes"]}
    assert (nodes["p1-events"]["state"] == "skipped") is (source == "idea")
    human = {n["id"] for n in nodes.values() if n.get("human")}
    assert {"g4", "g7", "g8", "g9", "g13"} <= human
    for n in nodes.values():
        assert all(d in nodes for d in n.get("depends_on") or []), n["id"]
    with pytest.raises(GameError):
        dag.init("hop", base)


def test_dag_from_generated_file_is_valid(base):
    from services.runtime import dagcheck
    dag.init("hop", base)
    errors, _ = dagcheck.validate(json.loads((base / "runs/dag.json").read_text()))
    assert not errors


def _get(url, **headers):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(urllib.request.Request(url, headers=headers), timeout=5) as r:
            return r.status, r.headers, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers, e.read()


def test_play_server_serves_only_the_game(built):
    srv = serve.PlayServer(projects=built.parent, host="127.0.0.1", port=0).start()
    try:
        root = f"http://127.0.0.1:{srv.port}"
        code, headers, body = _get(root + "/@play/hop/")
        assert code == 200 and b"<html" in body.lower() and "default-src" in headers["Content-Security-Policy"]
        for path in ("/@play/hop/../../settings.json", "/@play/hop/%2e%2e/%2e%2e/settings.json", "/@play/ghost/", "/settings.json"):
            assert _get(root + path)[0] in (400, 403, 404), path
        assert _get(root + "/@play/hop/", Host="evil.example")[0] in (400, 403, 404, 421)
    finally:
        srv.stop()


def test_real_browser_plays_the_template(built):
    pytest.importorskip("playwright")
    from modules.game import smoke
    try:
        res = smoke.run("hop", built, views=["desktop"])
    except Exception as e:  # noqa: BLE001
        if "Executable doesn't exist" in str(e):
            pytest.skip("Chromium is not installed")
        raise
    assert res["ok"], res
    assert res["views"][0]["shots"] and res["scaffold"]


@pytest.mark.parametrize("engine", game.JS_ENGINES)
def test_no_sample_game(base, engine):
    game.write_json(base / "settings.json", {"project": {"type": "web-game", "engine": engine}})
    project.init("hop", base, engine)
    app = base / "game/app"
    assert sorted(p.name for p in (app / "data").iterdir()) == ["text.json"]
    assert game.read_json(app / "data/text.json") == {}
    assert not (app / "src/core/model.js").exists()
    assert "score" not in (app / "index.html").read_text()
    assert (app / "src/core/contract.js").is_file()


def test_empty_web_lifecycle_without_browser(built):
    import shutil
    import subprocess
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js not installed")
    # Exercise the generated JS in isolation, without a port or a rendering process.
    script = """
import { readFile } from 'node:fs/promises';
import assert from 'node:assert/strict';
import { boot } from './src/core/shell.js';
globalThis.window = new EventTarget();
globalThis.addEventListener = window.addEventListener.bind(window);
globalThis.document = {querySelector: () => new EventTarget()};
globalThis.fetch = async path => ({ok:true, json:async()=>JSON.parse(await readFile(path,'utf8'))});
let resetSeed;
await boot(({text, meta, input}) => {
  assert.deepEqual(text, {});
  assert.equal(meta.scaffold, true);
  assert.equal(input.keys.size, 0);
  return {reset(seed) { resetSeed=seed; }};
});
const api = window.__GAME__;
assert.equal(api.ready,true);
api.start();
assert.equal(api.scene,'play');
api.pause();
assert.equal(api.paused,true);
api.resume();
assert.equal(api.paused,false);
api.reset(7);
assert.equal(resetSeed,7);
assert.deepEqual(api.state(),{scene:'play',paused:false,seed:7});
"""
    (built / "game/package.json").write_text('{"type":"module"}')
    subprocess.run([node, "--input-type=module"], input=script, text=True, cwd=built/"game/dist",
                   check=True, timeout=15)


def test_legacy_cli_can_check_existing_project(built):
    import subprocess
    import sys
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    for name in ("game.py", "webgame.py"):
        result = subprocess.run([sys.executable, str(root/"code"/name), "check", "--project", "hop"],
                                capture_output=True, text=True, timeout=30)
        assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.parametrize("operation", ["modify", "delete", "add"])
def test_changed_web_sources_invalidate_build(built, operation):
    info = project.verify_dist(built)
    src = built / "game/app/src/main.js"
    if operation == "modify":
        src.write_text(src.read_text() + "\n// changed")
    elif operation == "delete":
        src.unlink()
    else:
        (src.parent / "new.js").write_text("export const value = 1;")
    with pytest.raises(GameError, match="源码与当前构建"):
        project.ensure_current_source(built, info)


def test_manifest_stage_is_bound_to_build(built):
    path = built / "game/dist/build.json"
    game.write_json(path, {**game.read_json(path), "scaffold": False})
    with pytest.raises(GameError, match="构建清单"):
        project.verify_dist(built)


def test_platform_change_and_partial_smoke(built):
    info = project.verify_dist(built)
    report = {"ok": True, "build": info["build"], "scaffold": True, "views": [{"view": "desktop"}]}
    assert not project.smoke_matches(info, report)
    report["views"].append({"view": "mobile"})
    assert project.smoke_matches(info, report)
    assert not project.smoke_matches({**info, "platform": None}, report)
    game.write_json(built / "settings.json", {"project": {"engine": "canvas2d", "platform": "desktop"}})
    with pytest.raises(GameError, match="平台"):
        project.ensure_current_source(built, info)
    assert project.build(built)["build"] != info["build"]


def test_explicit_engine_mismatch_and_invalid_stage(base):
    with pytest.raises(GameError, match="引擎"):
        project.init("hop", base, "phaser")
    assert not (base/"game/app").exists()
    project.init("hop", base)
    path = base / "game/app/game.json"
    game.write_json(path, {**game.read_json(path), "scaffold": "false"})
    assert not project.check(base)["ok"]


def test_preview_and_package_detect_changed_engine_or_deleted_source(built):
    from services.runtime import game_api
    info = project.verify_dist(built)
    assert not game_api._source_stale(built, info)
    settings = built / "settings.json"
    original = settings.read_bytes()
    game.write_json(settings, {"project": {"engine": "threejs"}})
    assert game_api._source_stale(built, info)
    with pytest.raises(GameError, match="引擎"):
        project.package(built)
    settings.write_bytes(original)
    main = built / "game/app/src/main.js"
    main.touch()
    assert not game_api._source_stale(built, info)
    main.unlink()
    assert game_api._source_stale(built, info)


def test_play_routes_without_listener(built):
    server = object.__new__(serve.PlayServer)
    server.projects = built.parent
    assert server.resolve("/@play/hop/") == (built / "game/dist/index.html").resolve()
    assert server.resolve("/@play/hop/../../settings.json") is None
    assert server.resolve("/settings.json") is None
    assert not serve._host_ok("evil.example")
    nested = built / "game/dist/nested"
    nested.mkdir()
    (nested / "index.html").symlink_to(built / "settings.json")
    assert server.resolve("/@play/hop/nested/") is None


def test_smoke_explains_listener_failure(built, monkeypatch):
    pytest.importorskip("playwright")
    from modules.game import smoke

    def denied(*args, **kwargs):
        raise PermissionError("denied")

    monkeypatch.setattr(smoke, "PlayServer", denied)
    with pytest.raises(GameError, match="本地端口"):
        smoke.run("hop", built)


def test_manifest_version_cannot_be_removed_to_skip_checks(built):
    path = built / "game/dist/build.json"
    info = game.read_json(path)
    info.pop("manifest_version")
    game.write_json(path, info)
    with pytest.raises(GameError, match="构建清单"):
        project.verify_dist(built)
    rows = info["files"]
    digest = project.sha256("\n".join(f"{r['path']} {r['sha256']}" for r in rows).encode())[:12]
    info["build"] = f"{info['version']}+{digest}"
    game.write_json(path, info)
    assert project.verify_dist(built) == info
