"""Unity native routing, host build contract, and regression guards without requiring an Editor license."""
import json
from pathlib import Path

import pytest

from modules import game_tools, game
from modules.game import dag, project, serve, unity
from services.runtime import commit_gate, project_types

@pytest.fixture
def base(tmp_path):
    p = tmp_path / "projects" / "native"
    p.mkdir(parents=True)
    game.write_json(p / "settings.json", {"project": {"engine": "unity", "platform": "desktop"}})
    return p

@pytest.fixture
def scaffold(base):
    res = project.init("native", base, unity_version="6000.3.28f1")
    assert res["unity_version"] == "6000.3.28f1"
    return base

def test_unity_scaffold_and_cache_exclusion(scaffold):
    assert project.has_app(scaffold)
    assert unity.root(scaffold).is_dir()
    assert not (scaffold / "game/app/index.html").exists()
    assert project.check(scaffold)["ok"], project.check(scaffold)
    assert project.vendor(scaffold) == []
    lib = unity.root(scaffold) / "Library" / "broken file.json"
    lib.parent.mkdir()
    lib.write_text("NOT JSON")
    assert project.check(scaffold)["ok"]
    assert lib not in project.source_files(scaffold)
    assert not any("Library/" in p for p in commit_gate.index_tree(scaffold)[0])
    with pytest.raises(game.GameError, match="不覆盖"):
        project.init("native", scaffold)
    # Dev mode cannot disclose even a nested template; avoid binding a test socket.
    server = object.__new__(serve.PlayServer)
    server.projects = scaffold.parent
    assert server.resolve("/@dev/native/unity/Assets/WebGLTemplates/GameAgents/index.html") is None

def test_native_dag_and_scope(base):
    dag.init("native", base)
    nodes = {n["id"]: n for n in dag._load(base)["nodes"]}
    assert nodes["p10-systems"]["outputs"] == [
        "game/app/unity/Assets/Scripts/", "game/app/unity/Assets/Resources/GameData/"]
    assert nodes["p9-character"]["outputs"][0] == "game/app/unity/Assets/GameAssets/characters/"
    paths = unity.map_scope(["game/app/src/npc/**", "game/app/data/npc.json"])
    assert commit_gate.matches("game/app/unity/Assets/Scripts/npc/Brain.cs", paths)
    assert commit_gate.matches("game/app/unity/Assets/Scripts/npc.meta", paths)
    assert commit_gate.matches("game/app/unity/Assets/Resources/GameData/npc.json.meta", paths)
    assert not commit_gate.matches("game/app/unity/Assets/Scripts/enemy/Brain.cs", paths)
    assert not commit_gate.matches("game/app/src/npc/Brain.js", paths)
    prompt = project_types.prompt_section({"engine": "unity"}, "p", "native")
    assert "Unity WebGL" in prompt and "Assets/Scripts/" in prompt
    assert "原生模式" not in prompt and "真实本机 Player" not in prompt

def test_unity_check_errors(scaffold):
    u = unity.root(scaffold)
    f = u / "Assets/Scripts/GameAgentsGame.cs"
    f.write_text(f.read_text() + '\n// test\nstring bad = "https://example.com/data";\n')
    assert any("外部地址" in err for err in project.check(scaffold)["errors"])
    (u / "Assets/Scenes/Main.unity.meta").unlink()
    assert any("Main.unity.meta" in err for err in project.check(scaffold)["errors"])

def fake_editor(monkeypatch, scaffold, *, success=True, complete=True):
    called = []
    monkeypatch.setattr(unity, "editor", lambda _: Path("/fake/Unity"))
    monkeypatch.setattr(unity, "webgl_support", lambda _: True)

    def method(path, name, log_dir, args=(), timeout=7200):
        called.append((path, name, tuple(args)))
        log_dir.mkdir(parents=True, exist_ok=True)
        log = log_dir / "test.log"
        marker = "GAMEAGENTS_COMPILE_OK" if name.endswith("Verify") else "GAMEAGENTS_BUILD_OK"
        log.write_text(marker if success else "Aborting batchmode")
        if success and name.endswith("BuildWebGL"):
            out = Path(args[args.index("-gaBuildPath") + 1])
            out.mkdir(exist_ok=True)
            (out / "index.html").write_text("<html><script>window.__GAME__={}</script></html>")
            if complete:
                (out / "Build").mkdir()
                for ext in ("loader.js", "framework.js", "data", "wasm"):
                    (out / "Build" / f"game.{ext}").write_bytes(ext.encode())
        if success and name.endswith("BuildDesktop"):
            out = Path(args[args.index("-gaBuildPath") + 1])
            out.mkdir() if out.suffix == ".app" else out.write_bytes(b"test")
        return {"ok": success, "log": str(log), "tail": log.read_text(), "seconds": 1}

    monkeypatch.setattr(game_tools, "unity_method", method)
    return called

def test_build_player_and_package_gate(scaffold, monkeypatch):
    calls = fake_editor(monkeypatch, scaffold)
    meta = scaffold / "game/app/game.json"
    game.write_json(meta, {**game.read_json(meta), "scaffold": False})
    res = project.build(scaffold)
    assert calls[0][0] == unity.root(scaffold)
    assert calls[0][1] == "GameAgentsBuild.BuildWebGL"
    assert calls[0][2][:2] == ("-buildTarget", "WebGL")
    info = project.verify_dist(scaffold)
    assert info["engine"] == "unity" and info["build"] == res["build"]
    assert all(not p["path"].startswith("unity/") for p in info["files"])
    with pytest.raises(game.GameError, match="测试记录"):
        project.package(scaffold)
    game.write_json(scaffold / "game/qa/smoke.json", {"build": info["build"], "ok": True, "views": [{"view": "desktop"}]})
    assert project.package(scaffold)["file"].endswith("-web.zip")
    fake_editor(monkeypatch, scaffold, success=False)
    with pytest.raises(game.GameError, match="Aborting batchmode"):
        project.build(scaffold)
    assert project.verify_dist(scaffold)["build"] == info["build"]
    assert not (scaffold / "game/.dist-tmp").exists()
    code = unity.root(scaffold) / "Assets/Scripts/GameAgentsGame.cs"
    code.write_text(code.read_text() + "\n// changed after test")
    with pytest.raises(game.GameError, match="源码与当前构建"):
        project.package(scaffold)

def test_partial_output_never_published(scaffold, monkeypatch):
    fake_editor(monkeypatch, scaffold, complete=False)
    with pytest.raises(game.GameError, match="完整"):
        project.build(scaffold)
    assert not (scaffold / "game/dist").exists()

def test_native_editor_commands(scaffold, monkeypatch):
    calls = fake_editor(monkeypatch, scaffold)
    assert unity.compile_project(scaffold)["seconds"] == 1
    assert calls[-1][1] == "GameAgentsBuild.Verify"
    result = unity.desktop_build(scaffold, "mac")
    assert Path(result["entry"]).suffix == ".app"
    assert calls[-1][2][:2] == ("-buildTarget", "StandaloneOSX")
    assert not (scaffold / "game/dist").exists()

def test_unity_assets_manifest(scaffold):
    asset = unity.root(scaffold) / "Assets/GameAssets/characters/player.fbx"
    asset.parent.mkdir(parents=True)
    asset.write_bytes(b"test")
    rel = asset.relative_to(scaffold).as_posix()
    assert not project.check_assets(scaffold)["ok"]
    game.write_json(scaffold / "game/assets/manifest.json", {"assets": [
        {"id": "player", "path": rel, "source": "original", "license": "owned"}]})
    assert project.check_assets(scaffold)["ok"]

def test_editor_version_pin_and_missing_module(scaffold, monkeypatch):
    monkeypatch.setattr(unity, "editor", lambda _: Path("/fake/Unity"))
    monkeypatch.setattr(unity, "webgl_support", lambda _: False)
    with pytest.raises(game.GameError, match="WebGL Build Support"):
        project.build(scaffold)
    assert not (scaffold / "game/dist").exists()

def test_unity_ui_actions(base, monkeypatch):
    import asyncio
    from services.runtime import game_api
    monkeypatch.setattr(game_api, "_base", lambda _: base)
    monkeypatch.setattr(game_api, "_JOBS", {})
    calls = []
    class Thread:
        def __init__(self, target, args, daemon):
            self.args = args
        def start(self):
            calls.append(self.args)
    monkeypatch.setattr(game_api.threading, "Thread", Thread)
    row = asyncio.run(game_api.job("native", "unity-init"))
    assert row["action"] == "unity-init" and calls[-1][1] == "unity-init"
    project.init("native", base, unity_version="6000.3.28f1")
    row["state"] = "done"
    row = asyncio.run(game_api.job("native", "unity-open"))
    assert row["action"] == "unity-open"
    row["state"] = "done"
    assert asyncio.run(game_api.job("native", "unity-compile"))["action"] == "unity-compile"
