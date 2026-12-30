#!/usr/bin/env python3
"""调用本机的 Blender、Unreal Engine、Unity、Godot(docs/game_tools.md)。

  gametool.py status                                                        哪些可用、版本、路径
  gametool.py test blender|unreal|unity|godot
  gametool.py blender convert --in a.fbx --out b.glb [--ratio 0.4]          转 GLB,可减面
  gametool.py blender script  --file x.py [--blend a.blend] [-- 参数…]
  gametool.py unreal  script  --uproject P.uproject --file x.py [-- 参数…]
  gametool.py unreal  package --uproject P.uproject --out 目录 [--platform Mac|Win64|Linux]
  gametool.py unreal  remote  [--path /remote/object/call --body '{…}']     编辑器已打开时走 Remote Control
  gametool.py unity   method  --unity-project 目录 --method Class.Method [-- 参数…]
  gametool.py godot   script  --godot-project 目录 --file x.gd [-- 参数…]
  gametool.py godot   import  --godot-project 目录
  gametool.py godot   export  --godot-project 目录 --preset Web --out dir/index.html [--debug]
日志写到 data/projects/<项目>/game/tools/logs/。退出码:0 成功,1 失败。
"""
import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

import _common
from modules import game_tools as gt


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    extra = []
    if "--" in argv:
        i = argv.index("--")
        argv, extra = argv[:i], argv[i + 1:]
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("tool", choices=("status", "test", *gt.TOOLS))
    ap.add_argument("action", nargs="?")
    for o in ("--project", "--in", "--out", "--file", "--blend", "--uproject", "--platform", "--path", "--body", "--unity-project", "--method",
              "--godot-project", "--preset"):
        ap.add_argument(o, dest=o[2:].replace("-", "_") if o != "--in" else "src", default=os.environ.get("GAMEAGENTS_PROJECT") if o == "--project" else None)
    ap.add_argument("--ratio", type=float, default=1.0)
    ap.add_argument("--timeout", type=float)
    ap.add_argument("--debug", action="store_true")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    logs = Path(tempfile.gettempdir()) / "gameagents-tools"
    if a.project:
        from modules.game import GameError, project_dir
        try:
            logs = project_dir(a.project) / "game" / "tools" / "logs"
        except GameError as e:
            print(f"✗ {e}", file=sys.stderr)
            return 1
    kw = {"timeout": a.timeout} if a.timeout else {}

    def need(*names):
        miss = [n for n in names if not getattr(a, n if n != "in" else "src")]
        if miss:
            ap.error("缺少参数:" + " ".join("--" + m.replace("_", "-") for m in miss))

    try:
        if a.tool == "status":
            rows = gt.status()
            if a.json:
                print(json.dumps(rows, ensure_ascii=False, indent=2))
            for r in [] if a.json else rows:
                print(f"{'✓' if r['usable'] else '–'} {r['label']} {r['version']} {r['reason'] or r['path']}".rstrip())
                for n in r["notes"]:
                    print(f"    {n}")
            return 0
        if a.tool == "test":
            if a.action not in gt.TOOLS:
                ap.error("test 后面写软件名:" + " / ".join(gt.TOOLS))
            r = gt.test(a.action, logs)
            print(("✓ " if r["ok"] else "✗ ") + r["message"])
            return 0 if r["ok"] else 1
        key = (a.tool, a.action)
        if key == ("blender", "convert"):
            need("in", "out")
            r = gt.blender_convert(a.src, a.out, logs, a.ratio, **kw)
        elif key == ("blender", "script"):
            need("file")
            r = gt.blender_script(a.file, logs, a.blend, extra, **kw)
        elif key == ("unreal", "script"):
            need("uproject", "file")
            r = gt.unreal_script(a.uproject, a.file, logs, extra, **kw)
        elif key == ("unreal", "package"):
            need("uproject", "out")
            r = gt.unreal_package(a.uproject, a.out, logs, a.platform or "", **kw)
        elif key == ("unreal", "remote"):
            r = gt.unreal_remote(a.path or "", json.loads(a.body) if a.body else None)
            print(json.dumps(r["result"], ensure_ascii=False, indent=2))
            return 0
        elif key == ("unity", "method"):
            need("unity_project", "method")
            r = gt.unity_method(a.unity_project, a.method, logs, extra, **kw)
        elif key == ("godot", "script"):
            need("godot_project", "file")
            r = gt.godot_script(a.godot_project, a.file, logs, extra, **kw)
        elif key == ("godot", "import"):
            need("godot_project")
            r = gt.godot_import(a.godot_project, logs, **kw)
        elif key == ("godot", "export"):
            need("godot_project", "preset", "out")
            r = gt.godot_export(a.godot_project, a.preset, a.out, logs, a.debug, **kw)
        else:
            ap.error(f"{a.tool} 不支持 {a.action or '(未写操作)'}")
    except (gt.ToolError, ValueError) as e:
        print(f"✗ {e}", file=sys.stderr)
        return 1
    if not r["ok"]:
        print(r["tail"])
    print(f"{'✓ 成功' if r['ok'] else '✗ 超时' if r['timed_out'] else '✗ 失败'},{r['seconds']} 秒,日志 {r['log']}" + (f",输出 {r['output']}" if r.get("output") else ""))
    return 0 if r["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
