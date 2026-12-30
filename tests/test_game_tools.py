"""本机游戏软件:用假的可执行文件核对命令行参数、开关、路径校验、失败识别和超时。不启动任何真实软件。"""
import json
import os
import sys
import time
from pathlib import Path

import pytest

from modules import game_tools as gt

pytestmark = pytest.mark.skipif(os.name == "nt", reason="uses shell scripts as stand-ins")


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMEAGENTS_RUNTIME_DIR", str(tmp_path / "rt"))
    monkeypatch.setattr(gt, "detect", lambda tool: [])
    gt._VERSIONS.clear()
    return tmp_path


def fake(path: Path, body: str = "", version: str = "4.4.1.stable.official") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f'''#!{sys.executable}
import sys, json, pathlib
if sys.argv[1:] == ["--version"]:
    print("{version}"); sys.exit(0)
pathlib.Path({str(path) + ".args"!r}).write_text(json.dumps(sys.argv[1:]))
{body}
''')
    path.chmod(0o755)
    return path


def args_of(exe: Path) -> list:
    return json.loads(Path(str(exe) + ".args").read_text())


def test_not_installed_is_reported_and_refused(env):
    assert {t["id"] for t in gt.status()} == {"blender", "unreal", "unity", "godot"}
    assert not any(t["usable"] for t in gt.status())
    with pytest.raises(gt.ToolError, match="Godot"):
        gt.require("godot")
    assert "Godot:不可用" in gt.prompt_summary()


def test_custom_path_toggle_and_validation(env):
    exe = fake(env / "bin/godot")
    row = gt.save_config("godot", path=str(exe))
    assert row["usable"] and row["version"].startswith("4.4.1") and any("导出模板" in n for n in row["notes"])
    assert gt.save_config("godot", enabled=False)["usable"] is False
    with pytest.raises(gt.ToolError, match="已停用"):
        gt.require("godot")
    assert gt.save_config("godot", enabled=True, path="")["usable"] is False
    for bad in ("godot", str(env / "missing"), str(fake(env / "bin/other"))):
        with pytest.raises(gt.ToolError):
            gt.save_config("godot", path=bad)
    with pytest.raises(gt.ToolError):
        gt.save_config("photoshop", enabled=True)


def test_godot_script_import_and_export(env):
    out = env / "web/index.html"
    exe = fake(env / "bin/godot", 'if "--export-release" in sys.argv: pathlib.Path(sys.argv[-1]).write_text("ok")\nprint("GAMEAGENTS_OK")')
    gt.save_config("godot", path=str(exe))
    logs, proj = env / "logs", env / "proj"
    with pytest.raises(gt.ToolError, match="project.godot"):
        gt.godot_import(proj, logs)
    proj.mkdir()
    (proj / "project.godot").write_text("")
    (proj / "tool.gd").write_text("")
    assert gt.test("godot", logs)["ok"]
    assert gt.godot_import(proj, logs)["ok"] and args_of(exe) == ["--headless", "--path", str(proj.resolve()), "--import"]
    assert gt.godot_script(proj, proj / "tool.gd", logs, ["a"])["ok"] and args_of(exe)[-2:] == ["--", "a"]
    with pytest.raises(gt.ToolError, match="导出预设"):
        gt.godot_export(proj, "Web", out, logs)
    (proj / "export_presets.cfg").write_text('[preset.0]\nname="Web"\n')
    res = gt.godot_export(proj, "Web", out, logs)
    assert res["ok"] and args_of(exe)[-3:] == ["--export-release", "Web", str(out.resolve())]


def test_script_error_with_exit_code_zero_is_a_failure(env):
    exe = fake(env / "bin/godot", 'print("SCRIPT ERROR: Parse Error: oops")')
    gt.save_config("godot", path=str(exe))
    (env / "proj").mkdir()
    (env / "proj/project.godot").write_text("")
    res = gt.godot_import(env / "proj", env / "logs")
    assert res["code"] == 0 and not res["ok"] and "oops" in res["tail"]


def test_export_without_output_file_is_a_failure(env):
    gt.save_config("godot", path=str(fake(env / "bin/godot")))
    (env / "proj").mkdir()
    (env / "proj/project.godot").write_text("")
    (env / "proj/export_presets.cfg").write_text('name="Web"\n')
    assert not gt.godot_export(env / "proj", "Web", env / "none.html", env / "logs")["ok"]


def test_unity_uses_the_editor_version_of_the_project(env):
    exe = fake(env / "6000.0.30f1/Unity")
    gt.save_config("unity", path=str(exe))
    proj = env / "unity"
    with pytest.raises(gt.ToolError, match="Unity 工程"):
        gt.unity_method(proj, "Build.Web", env / "logs")
    (proj / "ProjectSettings").mkdir(parents=True)
    ver = proj / "ProjectSettings/ProjectVersion.txt"
    ver.write_text("m_EditorVersion: 6000.0.30f1\n")
    assert gt.unity_method(proj, "Build.Web", env / "logs")["ok"]
    a = args_of(exe)
    assert a[:3] == ["-batchmode", "-nographics", "-quit"] and a[a.index("-executeMethod") + 1] == "Build.Web"
    for bad in ("Build", "Build.Web; rm", "-quit"):
        with pytest.raises(gt.ToolError):
            gt.unity_method(proj, bad, env / "logs")
    ver.write_text("m_EditorVersion: 2022.3.1f1\n")
    with pytest.raises(gt.ToolError, match="2022.3.1f1"):
        gt.unity_method(proj, "Build.Web", env / "logs")


def test_blender_convert_arguments_and_limits(env):
    exe = fake(env / "bin/blender", 'a = sys.argv[sys.argv.index("--") + 1:]\npathlib.Path(a[1]).write_text("glb")', "Blender 5.2.3 LTS")
    gt.save_config("blender", path=str(exe))
    src = env / "crate.obj"
    src.write_text("")
    res = gt.blender_convert(src, env / "out/crate.glb", env / "logs", 0.5)
    assert res["ok"] and args_of(exe)[-1] == "0.5" and "--factory-startup" in args_of(exe)
    for dst, ratio in ((env / "a.fbx", 1), (env / "a.glb", 0), (env / "a.glb", 2)):
        with pytest.raises(gt.ToolError):
            gt.blender_convert(src, dst, env / "logs", ratio)


def test_unreal_remote_only_accepts_remote_api_paths(env):
    for bad in ("http://example.com", "/admin", "remote/../x"):
        with pytest.raises(gt.ToolError):
            gt.unreal_remote(bad)


def test_timeout_ends_the_whole_process_group(env):
    exe = fake(env / "bin/godot", f'''import subprocess, time
subprocess.Popen([sys.executable, "-c", "import time,pathlib; time.sleep(3); pathlib.Path({str(env / 'late')!r}).write_text('x')"])
time.sleep(30)''')
    gt.save_config("godot", path=str(exe))
    t0 = time.monotonic()
    res = gt.run("godot", ["x"], env / "logs", timeout=1)
    assert res["timed_out"] and not res["ok"] and time.monotonic() - t0 < 12
    time.sleep(3)
    assert not (env / "late").exists()


def test_godot_templates_are_target_and_version_specific(tmp_path, monkeypatch):
    monkeypatch.setattr(gt, "MAC", False)
    monkeypatch.setattr(gt, "WIN", False)
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    folder = tmp_path / "godot/export_templates/4.7.2.stable"
    folder.mkdir(parents=True)
    version = "4.7.2.stable.official.example"
    for target, name in (("mac", "macos.zip"), ("web", "web_nothreads_release.zip"),
                         ("linux", "linux_release.x86_64"), ("windows", "windows_release_x86_64.exe")):
        assert not gt.godot_templates(version, target)
        (folder / name).write_bytes(b"fixture")
        assert gt.godot_templates(version, target)
        assert not gt.godot_templates("4.7.1.stable", target)
