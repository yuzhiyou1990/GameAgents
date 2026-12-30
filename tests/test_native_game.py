"""Native workflows: actual Godot project/pack and mocked external build boundaries."""
import json
import os
import subprocess
import zipfile
from pathlib import Path

import pytest

from modules import game_tools, game
from modules.game import engines, project, dag
from services.runtime import project_types

@pytest.fixture
def base(tmp_path):
    p = tmp_path / "Demo"
    p.mkdir()
    return p

def settings(base, engine="godot", type_="native-game", platform="desktop"):
    game.write_json(base/"settings.json", {"project":{"type":type_,"engine":engine,"platform":platform}})

@pytest.mark.parametrize("name", ["unity","godot","unreal"])
def test_scaffold_dag_and_scope(base,name):
    settings(base,name)
    project.init("Demo",base)
    assert project.has_app(base)
    assert engines.smoke_checks(base) == ["ready", "start", "pause", "resume", "reset"]
    assert not list((base / engines.map_path("game/app/data", name)).glob("*.json"))
    assert project.check(base)["ok"]
    assert engines.engine(base)==name
    assert not (base/"game/app/index.html").exists()
    assert "native-game" == dag.build("Demo",{"type":"native-game",**game.project_settings(base)})["project_type"]
    assert all(engines.map_path(p,name) in engines.map_scope([p],name) for p in ("game/app/src/**","game/app/data/**","game/app/assets/**"))

def test_type_validation():
    assert project_types.settings({"type":"native-game"})["engine"]=="godot"
    assert project_types.settings({"type":"native-game"})["platform"]=="desktop"
    for block in ({"engine":"unreal"}, {"type":"native-game","engine":"threejs"}, {"type":"native-game","platform":"mobile"}):
        with pytest.raises(ValueError):
            project_types.settings(block)

def test_source_digest_ignores_engine_cache(base):
    settings(base)
    project.init("Demo",base)
    digest=engines.source_digest(base)
    cache=engines.root(base)/".godot"
    cache.mkdir()
    (cache/"test").write_text("cache")
    assert engines.source_digest(base)==digest
    (engines.root(base)/"scripts/main.gd").write_text("# changed")
    assert engines.source_digest(base)!=digest

def test_native_build_test_package(base,monkeypatch):
    settings(base)
    project.init("Demo",base)
    meta = base / "game/app/game.json"
    game.write_json(meta, {**game.read_json(meta), "scaffold": False, "smoke_checks": ["draw_card"]})
    monkeypatch.setattr(engines,"HOST","linux")
    monkeypatch.setattr(engines,"compile_project",lambda *a: {"ok":True})
    def export(*args):
        f=args[2]
        f.write_bytes(b"test fixture")
        f.chmod(0o755)
        return {"ok":True}
    monkeypatch.setattr(game_tools,"godot_export",export)
    result=project.build(base)
    info=project.verify_dist(base)
    assert result["build"]==info["build"]
    assert info["entry"]=="Game.x86_64" and info["mode"]=="native"
    with pytest.raises(game.GameError):
        project.package(base)
    monkeypatch.setattr(game_tools,"run",lambda *a,**kw: {"ok":True})
    assert not engines.test(base)["ok"] # exit status alone is insufficient
    def run(name,args,*a,**kw):
        game.write_json(Path(args[-1]),{"ok":True,"checks":dict.fromkeys(("ready","start","draw_card"),True)})
        return {"ok":True}
    monkeypatch.setattr(game_tools,"run",run)
    assert engines.test(base)["ok"]
    rel=project.package(base)
    assert rel["file"].endswith("-linux.zip")
    with zipfile.ZipFile(base/"game/release"/rel["file"]) as z:
        assert z.getinfo("Game.x86_64").external_attr >> 16 & 0o111
    game.write_json(meta, {**game.read_json(meta), "smoke_checks": ["end_turn"]})
    assert project.build(base)["build"] != result["build"]
    with pytest.raises(game.GameError, match="测试记录"):
        project.package(base)
    assert not engines.test(base)["ok"]
    (engines.root(base)/"scripts/main.gd").write_text("# changed")
    with pytest.raises(game.GameError):
        project.package(base)

def test_missing_engine_blocks_without_build(base,monkeypatch):
    settings(base,"unreal")
    project.init("Demo",base)
    def missing(*a,**kw):
        raise game_tools.ToolError("not installed")
    monkeypatch.setattr(game_tools,"require",missing)
    with pytest.raises(game.GameError,match="not installed"):
        project.build(base)
    assert not (base/"game/dist/build.json").exists()

def test_godot_real_scene_and_pack(base,tmp_path):
    info=game_tools.describe("godot")
    if not info["usable"]:
        pytest.skip("Godot not installed")
    settings(base)
    project.init("Demo",base)
    src=engines.root(base)
    home=tmp_path/"sandbox-home"
    home.mkdir()
    env={**os.environ,"HOME":str(home),"CFFIXED_USER_HOME":str(home),"XDG_DATA_HOME":str(home/"data"),"XDG_CONFIG_HOME":str(home/"config")}
    def invoke(*args):
        result=subprocess.run([info["path"],"--headless",*map(str,args)], env=env, capture_output=True,text=True,timeout=90)
        assert result.returncode==0,result.stdout+result.stderr
        assert "SCRIPT ERROR" not in result.stderr
        return result
    invoke("--path",src,"--import")
    receipt=tmp_path/"scene.json"
    invoke("--path",src,"--","--ga-smoke",receipt)
    assert json.loads(receipt.read_text())["checks"] == dict.fromkeys(engines.smoke_checks(base), True)
    pack=tmp_path/"Game.pck"
    invoke("--path",src,"--export-pack","Linux",pack)
    receipt=tmp_path/"pack.json"
    invoke("--main-pack",pack,"--","--ga-smoke",receipt)
    assert json.loads(receipt.read_text())["ok"]


def test_custom_native_checks(base):
    settings(base)
    project.init("Demo", base)
    path = base / "game/app/game.json"
    meta = {**game.read_json(path), "scaffold": False}
    game.write_json(path, {**meta, "smoke_checks": ["draw_card", "end_turn"]})
    assert engines.smoke_checks(base) == ["ready", "start", "draw_card", "end_turn"]
    game.write_json(path, {**meta, "smoke_checks": []})
    assert not project.check(base)["ok"]


def test_godot_compile_checks_scripts_after_import(base, monkeypatch):
    settings(base)
    project.init("Demo", base)
    monkeypatch.setattr(game_tools, "godot_import", lambda *a: {"ok": True})
    def fail(name, args, *a, **kw):
        assert name == "godot" and "--check-only" in args
        return {"ok": False, "tail": "Parse Error"}
    monkeypatch.setattr(game_tools, "run", fail)
    with pytest.raises(game.GameError, match="Parse Error"):
        engines.compile_project(base, "godot")
