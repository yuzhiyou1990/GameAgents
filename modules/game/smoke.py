"""浏览器冒烟测试:真的把构建产物打开、开始、操作、暂停、重来,并截图。"""
from __future__ import annotations

import re
import time
from datetime import datetime
from pathlib import Path

from . import GameError, project_settings, read_json, write_json
from .project import verify_dist, ensure_current_source
from .serve import PlayServer

VIEWS = {"desktop": {"viewport": {"width": 1280, "height": 720}},
         "mobile": {"viewport": {"width": 390, "height": 844}, "device_scale_factor": 2, "has_touch": True, "is_mobile": True}}
OPS = {"==": lambda a, b: a == b, "!=": lambda a, b: a != b, ">": lambda a, b: a > b, ">=": lambda a, b: a >= b,
       "<": lambda a, b: a < b, "<=": lambda a, b: a <= b}
SCAFFOLD_STEPS = [{"call": "start"}, {"expect": ["scene", "==", "play"]},
                  {"call": "pause"}, {"expect": ["paused", "==", True]},
                  {"call": "resume"}, {"expect": ["paused", "==", False]},
                  {"call": "reset", "args": [7]}, {"expect": ["seed", "==", 7]}]
DEFAULT_STEPS = [{"call": "start"}, {"wait": 600}, {"shot": "play"}, {"press": "ArrowRight", "hold": 250}, {"press": "ArrowLeft", "hold": 250},
                 {"tap": [0.8, 0.6]}, {"wait": 300}, {"call": "pause"}, {"expect": ["paused", "==", True]}, {"call": "resume"},
                 {"expect": ["paused", "==", False]}, {"call": "reset", "args": [7]}, {"wait": 300}, {"shot": "restart"}]
PERF_JS = """(ms)=>new Promise(done=>{const t=[];let p=performance.now(),e=p+ms;const f=n=>{t.push(n-p);p=n;n<e?requestAnimationFrame(f):done(t)};requestAnimationFrame(f)})"""


def load_steps(path: Path | None) -> list[dict]:
    if path is None:
        return DEFAULT_STEPS
    doc = read_json(path)
    steps = doc.get("steps") if isinstance(doc, dict) else doc
    if not isinstance(steps, list) or not steps:
        raise GameError(f"{path.name} 里没有 steps")
    return steps


def _get(page, dotted: str):
    if not re.fullmatch(r"[A-Za-z_][\w.]*", dotted):
        raise GameError(f"expect 的字段名不合法:{dotted}")
    return page.evaluate("""k=>{const g=window.__GAME__,parts=k.split('.');let v=parts[0]in g?g:g.state();for(const p of parts)v=v==null?undefined:v[p];return v===undefined?null:v}""", dotted)


def _run_step(page, step: dict, shot, view: dict):
    w, h = view["viewport"]["width"], view["viewport"]["height"]
    if "wait" in step:
        page.wait_for_timeout(min(30000, float(step["wait"])))
    elif "press" in step:
        page.keyboard.down(step["press"])
        page.wait_for_timeout(min(10000, float(step.get("hold", 60))))
        page.keyboard.up(step["press"])
    elif "tap" in step:
        x, y = step["tap"][0] * w, step["tap"][1] * h
        page.mouse.move(x, y)
        page.mouse.down()
        page.wait_for_timeout(min(10000, float(step.get("hold", 60))))
        page.mouse.up()
    elif "click" in step:
        page.click(step["click"], timeout=5000)
    elif "call" in step:
        if step["call"] not in ("start", "reset", "pause", "resume"):
            raise GameError(f"call 只能是 start / reset / pause / resume,不能是 {step['call']}")
        page.evaluate("([m,a])=>window.__GAME__[m](...a)", [step["call"], step.get("args", [])])
    elif "expect" in step:
        key, op, want = step["expect"]
        end, got = time.monotonic() + float(step.get("within", 1000)) / 1000, None
        while True:
            got = _get(page, key)
            try:
                if OPS[op](got, want):
                    return
            except TypeError:
                pass
            if time.monotonic() > end:
                raise AssertionError(f"{key} 期望 {op} {want!r},实际是 {got!r}")
            page.wait_for_timeout(50)
    elif "shot" in step:
        shot(str(step["shot"]))
    else:
        raise GameError(f"不认识的步骤:{step}")


def _blank(path: Path) -> bool:
    from PIL import Image
    with Image.open(path) as im:
        lo, hi = im.convert("L").getextrema()
        return hi - lo < 6


def run(slug: str, base: Path, script: Path | None = None, perf: bool = False, views: list[str] | None = None) -> dict:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as e:
        raise GameError(f"缺少 Playwright:{e}") from None
    info = verify_dist(base)
    ensure_current_source(base, info)
    scaffold = bool(info.get("scaffold"))
    steps = SCAFFOLD_STEPS if scaffold and script is None else load_steps(script)
    platform = project_settings(base)["platform"]
    names = views or [v for v in VIEWS if platform in ("both", v)]
    shots = base / "game" / "qa" / "shots"
    shots.mkdir(parents=True, exist_ok=True)
    results = []
    try:
        server = PlayServer(base.parent, bridge=False)
    except OSError as exc:
        raise GameError(f"无法启动试玩服务，请检查本地端口监听权限和网络设置。{exc}") from exc
    with server, sync_playwright() as pw:
        try:
            browser = pw.chromium.launch(args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--autoplay-policy=no-user-gesture-required"])
        except Exception as e:  # noqa: BLE001
            raise GameError(f"测试浏览器打不开。首次使用请运行 python3 -m playwright install chromium。\n{str(e)[:400]}") from None
        try:
            for name in names:
                results.append(_view(browser, server.url(slug), name, steps, shots, perf, base, scaffold=scaffold, ready_timeout=120000 if info.get("engine") in ("unity", "godot") else 30000))
        finally:
            browser.close()
    out = {"scaffold": scaffold, "build": info["build"], "tested_at": datetime.now().astimezone().isoformat(timespec="seconds"), "environment": "headless Chromium",
           "script": script.name if script else "scaffold" if scaffold else "default", "ok": all(not r["problems"] for r in results), "size_bytes": info["bytes"], "views": results}
    write_json(base / "game" / "qa" / "smoke.json", out)
    return out


def _view(browser, url: str, name: str, steps: list[dict], shots: Path, perf: bool, base: Path, ready_timeout: int = 30000, scaffold: bool = False) -> dict:
    view, problems, images = VIEWS[name], [], []
    ctx = browser.new_context(**view)
    page = ctx.new_page()
    page.on("console", lambda m: problems.append(f"控制台报错:{m.text[:300]}") if m.type == "error" else None)
    page.on("pageerror", lambda e: problems.append(f"脚本异常:{str(e)[:300]}"))
    page.on("requestfailed", lambda r: problems.append(f"请求失败:{r.url[:200]}"))
    page.on("response", lambda r: problems.append(f"HTTP {r.status}:{r.url[:200]}") if r.status >= 400 else None)

    def shot(label: str):
        f = shots / f"{name}-{len(images) + 1:02d}-{re.sub(r'[^A-Za-z0-9_-]+', '-', label)[:40]}.png"
        page.screenshot(path=str(f))
        images.append(f.relative_to(base).as_posix())
        if not scaffold and _blank(f):
            problems.append(f"画面是纯色,可能黑屏:{images[-1]}")

    for old in shots.glob(f"{name}-*.png"):
        old.unlink()
    result: dict = {"view": name, "problems": problems, "shots": images, "steps": 0}
    try:
        t0 = time.monotonic()
        page.goto(url, wait_until="load", timeout=30000)
        try:
            page.wait_for_function("() => window.__GAME__ && window.__GAME__.ready === true", timeout=ready_timeout)
        except Exception:  # noqa: BLE001
            problems.append(f"{ready_timeout//1000} 秒内 window.__GAME__.ready 没有变为 true")
            shot("not-ready")
            return result
        result["load_ms"] = round((time.monotonic() - t0) * 1000)
        shot("menu")
        for i, step in enumerate(steps, 1):
            try:
                _run_step(page, step, shot, view)
                result["steps"] = i
            except GameError:
                raise
            except Exception as e:  # noqa: BLE001
                problems.append(f"第 {i} 步 {step}:{str(e).splitlines()[0][:300]}")
                shot(f"step{i}-failed")
                break
        size = page.evaluate("() => [document.documentElement.scrollWidth, document.documentElement.scrollHeight, innerWidth, innerHeight]")
        if size[0] > size[2] + 1 or size[1] > size[3] + 1:
            problems.append(f"页面溢出:内容 {size[0]}×{size[1]},视口 {size[2]}×{size[3]}")
        result["state"] = page.evaluate("() => window.__GAME__.state()")
        if perf and not problems:
            page.evaluate("() => window.__GAME__.reset(1)")
            t = sorted(page.evaluate(PERF_JS, 3000)[1:])
            if t:
                result["frame_ms"] = {"p50": round(t[len(t) // 2], 1), "p95": round(t[int(len(t) * .95)], 1), "max": round(t[-1], 1), "frames": len(t)}
    finally:
        ctx.close()
    return result
