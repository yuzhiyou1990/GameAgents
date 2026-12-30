"""项目类型:网页与原生游戏;创建、默认值、锁定、提示词和流程图。"""
import asyncio
import json
from pathlib import Path

import pytest

from services.runtime import core, project_types

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def sent(tmp_path, monkeypatch):
    monkeypatch.setattr(core, "PROJECTS_DIR", tmp_path / "projects")
    core.PROJECTS_DIR.mkdir()
    out = []

    async def fake_chat(body):
        out.append(body)
        return {"ok": True}

    async def no_op(*args, **kwargs):
        return {"ok": True}
    monkeypatch.setattr(core, "api_chat", fake_chat)
    monkeypatch.setattr(core, "_notify_settings_change", no_op)
    return out


def create(**body):
    return asyncio.run(core.api_projects_create(body))


def change_game(name, **block):
    from fastapi.testclient import TestClient
    from services.api.app import app
    return TestClient(app).post(f"/api/v1/projects/{name}/config", json={"game": block})


def test_registry_and_workflow_point_to_real_files():
    yaml = pytest.importorskip("yaml")
    assert set(project_types.TYPES) == {"web-game", "native-game"} and project_types.DEFAULT == "web-game"
    for t in project_types.TYPES.values():
        assert (ROOT / t["workflow"]).is_file() and (ROOT / t["doc"]).is_file()
        doc = yaml.safe_load((ROOT / t["workflow"]).read_text(encoding="utf-8"))
        ids = [task["id"] for ph in doc["phases"] for task in ph["tasks"]]
        assert len(ids) == len(set(ids)) and ids[0] == t["first_node"]
        for ph in doc["phases"]:
            for task in ph["tasks"]:
                if task.get("agent"):
                    assert (ROOT / "agents" / task["agent"] / "SOUL.md").is_file(), task["id"]
    assert (ROOT / "docs/game_tools.md").is_file()


def test_create_writes_settings_inputs_and_dispatches(sent):
    create(name="hop", project_type="web-game", brief="狐狸送信", novel="第一章", game={"engine": "phaser", "scale": "standard", "orientation": "landscape"})
    base = core.PROJECTS_DIR / "hop"
    block = core.load_project_settings("hop")["project"]
    assert block == {"type": "web-game", "engine": "phaser", "scale": "standard", "platform": "both", "orientation": "landscape", "source": "novel"}
    assert "狐狸送信" in (base / "brief.md").read_text(encoding="utf-8")
    assert (base / "novel/original.txt").read_text(encoding="utf-8") == "第一章"
    assert len(sent) == 1 and "hop" in json.dumps(sent[0], ensure_ascii=False)


def test_defaults_without_story(sent):
    create(name="tiny", brief="点一下就跳")
    block = core.load_project_settings("tiny")["project"]
    assert (block["type"], block["engine"], block["scale"], block["source"]) == ("web-game", "auto", "small", "idea")


@pytest.mark.parametrize("body", [
    {"project_type": "film", "brief": "x"}, {"brief": ""}, {"brief": "x", "game": {"engine": "unreal"}}, {"brief": "x", "game": {"scale": "huge"}}])
def test_invalid_requests_leave_nothing_behind(sent, body):
    with pytest.raises(core.ServiceError) as e:
        create(name="bad", **body)
    assert e.value.status_code == 400
    assert not (core.PROJECTS_DIR / "bad").exists() and not sent


def test_deferred_init_dispatches_after_uploads(sent):
    create(name="later", brief="x", defer_init=True)
    assert not sent
    asyncio.run(core.api_projects_init("later"))
    assert len(sent) == 1


def test_engine_and_scale_lock_once_work_started(sent):
    create(name="lock", brief="x", game={"engine": "canvas2d"}, defer_init=True)
    base = core.PROJECTS_DIR / "lock"
    got = asyncio.run(core.api_projconfig_get("lock"))
    assert not got["project_locked"]
    (base / "game/app").mkdir(parents=True)
    (base / "game/app/game.json").write_text("{}")
    (base / "runs").mkdir(exist_ok=True)
    (base / "runs/dag.json").write_text('{"nodes": []}')
    got = asyncio.run(core.api_projconfig_get("lock"))
    assert set(got["project_locked"]) == {"engine", "scale"}
    for change in ({"engine": "phaser"}, {"scale": "full"}):
        assert change_game("lock", **change).status_code == 409
    assert change_game("lock", platform="mobile", type="film", source="novel").status_code == 200
    assert change_game("lock", platform="fridge").status_code == 400
    block = core.load_project_settings("lock")["project"]
    assert (block["platform"], block["type"], block["source"], block["engine"]) == ("mobile", "web-game", "idea", "canvas2d")


def test_unknown_saved_type_falls_back(tmp_path):
    assert project_types.resolve({"type": "film", "engine": "nope"}, tmp_path) == project_types.resolve({}, tmp_path)


def test_prompt_section_names_the_tool_chain():
    text = project_types.prompt_section({"engine": "threejs"}, "data/projects/demo", "demo")
    for part in ("Three.js", "code/game.py dag init --project demo", "game/dist/", "code/gametool.py status", "window.__GAME__", "Chromium"):
        assert part in text
    assert "Godot" not in text and "Unreal" not in text

def test_create_unity_project(sent):
    create(name="unitydemo", brief="Original 3D prototype", game={"engine": "unity", "platform": "desktop"}, defer_init=True)
    assert core.load_project_settings("unitydemo")["project"]["engine"] == "unity"
    assert "Unity" in project_types.describe({"engine": "unity"})[0][1]


@pytest.mark.parametrize("engine", ["godot", "unreal", "unity"])
def test_create_native_project(sent, engine):
    create(name="native", project_type="native-game", brief="Original 3D prototype",
           game={"engine": engine, "platform": "mac"}, defer_init=True)
    block = core.load_project_settings("native")["project"]
    assert (block["type"], block["engine"], block["platform"]) == ("native-game", engine, "mac")
    prompt = project_types.prompt_section(block, "data/projects/native", "native")
    assert "真实本机 Player" in prompt and "docs/native_game.md" in prompt
    assert change_game("native", platform="windows").status_code == 200
    assert change_game("native", platform="mobile").status_code == 400


@pytest.mark.parametrize("engine,expected,excluded", [
    ("unity", "Assets/Scripts/", "WebGL Build Support"),
    ("godot", "godot/scripts/", "UBT"),
    ("unreal", "unreal/Source/GameAgents/", "GDScript"),
])
def test_native_role_context_is_specific_to_target(engine, expected, excluded):
    prompt = project_types.prompt_section({"type": "native-game", "engine": engine}, "p", "demo")
    assert expected in prompt and excluded not in prompt
    assert "window.__GAME__" not in prompt and "Chromium" not in prompt
    assert "smoke_checks" in prompt
