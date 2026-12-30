#!/usr/bin/env python3
"""Serve the original WebUI and proxy its versioned API to ``services.api``."""

from __future__ import annotations

import asyncio
import os
import re
import socket
import subprocess
import sys
import threading
import urllib.error
import urllib.request
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from starlette.background import BackgroundTask


ROOT = Path(__file__).resolve().parents[2]
STATIC_DIR = Path(os.environ.get("GAMEAGENTS_WEB_STATIC", Path(__file__).parent / "static")).resolve()
WEB_HOST = os.environ.get("GAMEAGENTS_WEB_HOST", os.environ.get("GAMEAGENTS_HOST", "127.0.0.1"))
WEB_PORT = int(os.environ.get("GAMEAGENTS_WEB_PORT", os.environ.get("GAMEAGENTS_PORT", "8660")))
# 试玩服务(modules/game/serve.py):游戏用单独的端口,与控制台不同源、带 CSP,游戏代码碰不到控制台接口;
# 绑定与控制台相同的地址。GAMEAGENTS_PLAY_PORT=0 可禁用。
PLAY_PORT = int(os.environ.get("GAMEAGENTS_PLAY_PORT", str(WEB_PORT + 2)))
PLAY_SERVER = None
API_PORT = int(os.environ.get("GAMEAGENTS_API_PORT", "8670"))
API_ORIGIN = os.environ.get("GAMEAGENTS_API_URL", f"http://127.0.0.1:{API_PORT}").rstrip("/")
START_API = os.environ.get("GAMEAGENTS_START_API", "" if os.environ.get("GAMEAGENTS_API_URL") else "1").lower() in {
    "1", "true", "yes", "on"
}
DATA_DIR = Path(os.environ.get("GAMEAGENTS_DATA_DIR", ROOT / "data")).expanduser().resolve()
API_PROCESS: subprocess.Popen[bytes] | None = None
API_START_LOCK: asyncio.Lock | None = None
API_STOP_REQUESTED = False
UPSTREAMS: set[object] = set()
UPSTREAMS_LOCK = threading.Lock()

HOP_HEADERS = {
    "connection", "keep-alive", "proxy-authenticate", "proxy-authorization",
    "te", "trailers", "transfer-encoding", "upgrade", "content-length", "host",
}
PREVIEW_FILES = {"refs", "novel", "workflow", "design", "play", "assets", "worldview", "scenes", "characters", "creatures", "props", "canvas"}

# 直连本机 API,绕过系统/环境代理(macOS 上 urllib 会自动读取系统代理设置)。
_DIRECT_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _health() -> bool:
    try:
        with _DIRECT_OPENER.open(f"{API_ORIGIN}/api/v1/health", timeout=0.8) as response:
            return response.status == 200
    except (OSError, urllib.error.URLError):
        return False


def _api_env() -> dict[str, str]:
    return {
        **os.environ,
        "GAMEAGENTS_HOST": "127.0.0.1",
        "GAMEAGENTS_PORT": str(API_PORT),
        "GAMEAGENTS_PUBLIC_PORT": str(WEB_PORT),
    }


def _api_lock() -> asyncio.Lock:
    global API_START_LOCK
    if API_START_LOCK is None:
        API_START_LOCK = asyncio.Lock()
    return API_START_LOCK


def _request_api_stop() -> None:
    """Ask the managed API child to shut down without blocking a signal handler."""
    global API_STOP_REQUESTED
    proc = API_PROCESS
    if proc and proc.poll() is None and not API_STOP_REQUESTED:
        API_STOP_REQUESTED = True
        proc.terminate()


async def _stop_api_process(timeout: float = 5) -> None:
    """Stop and reap the managed API process, with a bounded hard-stop fallback."""
    global API_PROCESS, API_STOP_REQUESTED
    proc = API_PROCESS
    if not proc:
        return
    if proc.poll() is None:
        _request_api_stop()
        try:
            await asyncio.to_thread(proc.wait, timeout)
        except subprocess.TimeoutExpired:
            proc.kill()
            await asyncio.to_thread(proc.wait)
    if API_PROCESS is proc:
        API_PROCESS = None
        API_STOP_REQUESTED = False


def _register_upstream(upstream: object) -> None:
    with UPSTREAMS_LOCK:
        UPSTREAMS.add(upstream)


def _close_upstream(upstream: object) -> None:
    with UPSTREAMS_LOCK:
        UPSTREAMS.discard(upstream)

    def _close() -> None:
        try:
            upstream.close()  # type: ignore[attr-defined]
        except Exception:  # noqa: BLE001 - shutdown cleanup must be best-effort
            pass

    # close() 会阻塞在并发 read1() 后面,直到上游吐出下一个 chunk(SSE 空闲时是
    # 15s 心跳);而本函数会在事件循环线程上被调用(chunks() 的 finally),同步关闭
    # 等于把 8660 上所有请求冻结到心跳为止,故丢守护线程慢慢关。
    threading.Thread(target=_close, name="upstream-close", daemon=True).start()


def _begin_shutdown() -> None:
    """Stop producers so long-lived proxy streams reach EOF naturally."""
    # HTTPResponse.close() can block behind a concurrent read1().  Signal
    # handlers must never call it directly: stopping the managed API wakes its
    # SSE generators, which lets the proxy readers observe EOF and close safely.
    _request_api_stop()


class _WebServer(uvicorn.Server):
    """Notify managed services before Uvicorn begins draining connections."""

    def handle_exit(self, sig, frame) -> None:
        _begin_shutdown()
        super().handle_exit(sig, frame)


def _validate_local_ports() -> None:
    """在画板和预览线程占用端口前检查配置，0 仅用于禁用可选服务。"""
    ports = {"WEB": WEB_PORT}
    if START_API:
        ports["API"] = API_PORT
    if PLAY_PORT:
        ports["PLAY"] = PLAY_PORT
    used: dict[int, str] = {}
    for name, port in ports.items():
        if not 1 <= port <= 65535:
            raise ValueError(f"无效的本地端口 GAMEAGENTS_{name}_PORT={port}")
        if port in used:
            raise ValueError(f"端口 {port} 冲突，请为 GAMEAGENTS_{used[port]}_PORT "
                             f"和 GAMEAGENTS_{name}_PORT 指定不同端口")
        used[port] = name


def _check_api_port() -> None:
    """端口占用不能证明进程归属。只管理自己 Popen 启动的 API，绝不按端口结束进程。"""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        else:
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            probe.bind(("127.0.0.1", API_PORT))
        except OSError as error:
            raise RuntimeError(
                f"API 端口 {API_PORT} 不可用，请释放该端口或改设 GAMEAGENTS_API_PORT ({error})"
            ) from error


async def _ensure_api_ready() -> None:
    """Start or restart the local API service used by the Web proxy."""
    global API_PROCESS, API_STOP_REQUESTED
    if not START_API:
        return
    if API_PROCESS and API_PROCESS.poll() is None and await asyncio.to_thread(_health):
        return
    async with _api_lock():
        if API_PROCESS and API_PROCESS.poll() is None and await asyncio.to_thread(_health):
            return
        if API_PROCESS and API_PROCESS.poll() is None:
            # Do not terminate a live API during a transient health-check failure.
            # Terminating it resets in-flight Web-to-API sockets as WinError 10054.
            for _ in range(5):
                await asyncio.sleep(0.2)
                if await asyncio.to_thread(_health):
                    return
            print("GameAgents API health check is transiently unavailable; keeping live process", flush=True)
            return
        elif API_PROCESS and API_PROCESS.returncode is not None:
            print(f"GameAgents API exited with code {API_PROCESS.returncode}; restarting", flush=True)
        _check_api_port()
        popen_options = {"start_new_session": True} if os.name != "nt" else {}
        API_PROCESS = subprocess.Popen(
            [sys.executable, "-m", "services.api"], cwd=ROOT, env=_api_env(),
            stdout=None, stderr=None, **popen_options,
        )
        API_STOP_REQUESTED = False
        for _ in range(60):
            if await asyncio.to_thread(_health):
                return
            if API_PROCESS.poll() is not None:
                code = API_PROCESS.returncode
                API_PROCESS = None
                raise RuntimeError(f"API service exited with code {code}")
            await asyncio.sleep(0.5)
        API_PROCESS.terminate()
        raise RuntimeError(f"API service did not become ready at {API_ORIGIN}")


@asynccontextmanager
async def lifespan(_: FastAPI):
    try:
        await _ensure_api_ready()
        yield
    finally:
        _begin_shutdown()
        await _stop_api_process()


app = FastAPI(title="GameAgents Web", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)


@app.get("/api/v1/runtime")
async def runtime_info():
    return {
        "web": {"host": WEB_HOST, "port": WEB_PORT, "origin": f"http://{WEB_HOST}:{WEB_PORT}"},
        "api": {"port": API_PORT, "origin": API_ORIGIN},
        "play": {"port": PLAY_SERVER.port if PLAY_SERVER else 0},
    }


def _upstream_request(method: str, url: str, headers: dict[str, str], body: bytes):
    request = urllib.request.Request(url, data=body or None, headers=headers, method=method)
    try:
        return _DIRECT_OPENER.open(request, timeout=None)
    except urllib.error.HTTPError as error:
        return error


def _upstream_chunk(upstream, size: int = 64 * 1024) -> bytes:
    """Read one available HTTP chunk without waiting to fill ``size``.

    ``HTTPResponse.read(size)`` attempts to fill the requested buffer.  That
    stalls low-volume, long-lived SSE responses in the Web proxy until tens of
    kilobytes have accumulated.  ``read1`` performs at most one socket read,
    so each event/heartbeat can reach the browser immediately.
    """
    read1 = getattr(upstream, "read1", None)
    return read1(size) if read1 else upstream.read(size)


@app.api_route("/api/v1/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"])
async def proxy_api(path: str, request: Request):
    try:
        await _ensure_api_ready()
    except RuntimeError as error:
        return JSONResponse({"detail": f"API service unavailable: {error}"}, status_code=502)
    query = f"?{request.url.query}" if request.url.query else ""
    url = f"{API_ORIGIN}/api/v1/{path}{query}"
    body = await request.body()
    headers = {key: value for key, value in request.headers.items() if key.lower() not in HOP_HEADERS}
    headers["X-Forwarded-Host"] = request.headers.get("host", "")
    headers["X-Forwarded-Proto"] = request.url.scheme
    # 覆写(不追加)客户端地址:API 据此判断本机请求(一键安装 / 弹出终端登录只对本机开放),
    # 客户端自带的 X-Forwarded-For 一律丢弃,无法伪造
    headers = {k: v for k, v in headers.items() if k.lower() != "x-forwarded-for"}
    headers["X-Forwarded-For"] = request.client.host if request.client else "unknown"
    try:
        upstream = await asyncio.to_thread(_upstream_request, request.method, url, headers, body)
    except (OSError, urllib.error.URLError) as error:
        return JSONResponse({"detail": f"API service unavailable: {error}"}, status_code=502)
    _register_upstream(upstream)

    response_headers = {
        key: value for key, value in upstream.headers.items() if key.lower() not in HOP_HEADERS
    }

    async def chunks():
        try:
            while True:
                chunk = await asyncio.to_thread(_upstream_chunk, upstream)
                if not chunk:
                    break
                yield chunk
        finally:
            _close_upstream(upstream)

    return StreamingResponse(
        chunks(), status_code=upstream.status, headers=response_headers,
        background=BackgroundTask(_close_upstream, upstream),
    )


@app.post("/actions/open-project-folder", include_in_schema=False)
async def open_project_folder(request: Request):
    payload = await request.json()
    project = str(payload.get("project") or "")
    if not re.fullmatch(r"[A-Za-z0-9_-]+", project):
        raise HTTPException(400, "Invalid project name")
    folder = (DATA_DIR / "projects" / project).resolve()
    if folder.parent != (DATA_DIR / "projects").resolve() or not folder.is_dir():
        raise HTTPException(404, "Project directory not found")
    if sys.platform == "darwin":
        command = ["open", str(folder)]
    elif os.name == "nt":
        os.startfile(folder)  # type: ignore[attr-defined]
        return {"ok": True}
    else:
        command = ["xdg-open", str(folder)]
    subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return {"ok": True}


_PICK_LOCK = threading.Lock()


class _PickUnavailable(RuntimeError):
    """本机没有可用的系统文件对话框(无桌面环境 / 缺 zenity|kdialog / osascript 不可用)。"""


def _native_pick_files(title: str) -> list[str]:
    """在本机弹系统「选择文件」对话框,返回所选文件的绝对路径;用户取消返回 []。阻塞,须放线程里跑。"""
    if sys.platform == "darwin":
        safe = title.replace("\\", "\\\\").replace('"', '\\"')
        script = (
            f'set fs to choose file with prompt "{safe}" with multiple selections allowed\n'
            'set out to ""\n'
            "repeat with f in fs\n"
            "set out to out & POSIX path of f & linefeed\n"
            "end repeat\n"
            "return out"
        )
        try:
            proc = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=600)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise _PickUnavailable(str(exc)) from exc
        if proc.returncode != 0:
            if "-128" in proc.stderr or "canceled" in proc.stderr.lower():
                return []
            raise _PickUnavailable(proc.stderr.strip() or f"osascript exit {proc.returncode}")
        return [line.strip() for line in proc.stdout.splitlines() if line.strip()]
    if os.name == "nt":
        safe = title.replace("'", "''")
        script = (
            "Add-Type -AssemblyName System.Windows.Forms; "
            "$d = New-Object System.Windows.Forms.OpenFileDialog; $d.Multiselect = $true; "
            f"$d.Title = '{safe}'; "
            "if ($d.ShowDialog() -eq [System.Windows.Forms.DialogResult]::OK) { $d.FileNames | ForEach-Object { Write-Output $_ } }"
        )
        try:
            proc = subprocess.run(["powershell", "-NoProfile", "-STA", "-Command", script], capture_output=True, text=True, timeout=600)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise _PickUnavailable(str(exc)) from exc
        if proc.returncode != 0:
            raise _PickUnavailable(proc.stderr.strip() or f"powershell exit {proc.returncode}")
        return [line.strip() for line in proc.stdout.splitlines() if line.strip()]
    # Linux:zenity 优先,其次 kdialog;两者都没有(或无 DISPLAY)视为不可用,前端转手填
    if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        raise _PickUnavailable("no display")
    for command in (
        ["zenity", "--file-selection", "--multiple", "--separator=\n", f"--title={title}"],
        ["kdialog", "--getopenfilename", ".", "--multiple", "--separate-output", "--title", title],
    ):
        try:
            proc = subprocess.run(command, capture_output=True, text=True, timeout=600)
        except FileNotFoundError:
            continue
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise _PickUnavailable(str(exc)) from exc
        if proc.returncode == 1 and not proc.stdout.strip():
            return []   # 用户取消
        if proc.returncode != 0:
            raise _PickUnavailable(proc.stderr.strip() or f"{command[0]} exit {proc.returncode}")
        return [line.strip() for line in proc.stdout.splitlines() if line.strip()]
    raise _PickUnavailable("zenity/kdialog not found")


@app.post("/actions/pick-files", include_in_schema=False)
async def pick_files(request: Request):
    """输入框「+」附件按钮的网页版后端:在本机弹系统「选择文件」对话框,只返回绝对路径,不上传文件。

    浏览器与本服务同机时可用(桌面客户端走 Electron 原生对话框,不经此处);对话框不可用返回 501,前端转手填路径。
    """
    try:
        payload = await request.json()
    except Exception:
        payload = {}
    payload = payload if isinstance(payload, dict) else {}
    title = str(payload.get("title") or "选择文件")[:120]
    lang = str(payload.get("lang") or "zh")
    if not _PICK_LOCK.acquire(blocking=False):
        raise HTTPException(409, "文件对话框已打开,请先处理它" if lang == "zh" else "A file dialog is already open; finish it first")
    try:
        paths = await asyncio.to_thread(_native_pick_files, title)
    except _PickUnavailable as exc:
        raise HTTPException(501, (f"本机无法打开系统文件对话框:{exc}" if lang == "zh" else f"No system file dialog on this host: {exc}"))
    finally:
        _PICK_LOCK.release()
    return {"paths": [p for p in paths if os.path.isabs(p)]}


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


def _page(name: str) -> FileResponse:
    path = STATIC_DIR / name
    if not path.is_file():
        raise HTTPException(404, "Page not found")
    return FileResponse(path, headers={"Cache-Control": "no-store"})


@app.get("/")
async def index():
    return _page("index.html")


@app.get("/models")
async def models():
    return _page("models.html")


@app.get("/tools")
async def tools_page():
    return _page("tools.html")


@app.get("/storage")
async def storage():
    return _page("storage.html")


@app.get("/versions")
async def versions():
    return _page("versions.html")


@app.get("/defects")
async def defects():
    return _page("defects.html")


@app.get("/clawbot")
async def clawbot():
    return _page("clawbot.html")


@app.get("/preview/{page}")
async def preview(page: str):
    if page not in PREVIEW_FILES:
        raise HTTPException(404, "Preview page not found")
    return _page(f"preview_{page}.html")


def _start_play_server() -> None:
    """试玩服务:/@play/<项目>/ → game/dist,/@dev/<项目>/ → game/app。与控制台不同源,游戏代码接触不到控制台接口。
    起不来只告警,不影响控制台。"""
    global PLAY_SERVER
    if not PLAY_PORT:
        return
    try:
        if str(ROOT) not in sys.path:
            sys.path.insert(0, str(ROOT))
        from modules.game.serve import PlayServer
        try:
            PLAY_SERVER = PlayServer(projects=DATA_DIR / "projects", host=WEB_HOST, port=PLAY_PORT).start()
        except OSError:      # 端口被占:改用系统分配的空闲端口(试玩页从 /api/v1/runtime 取实际端口)
            PLAY_SERVER = PlayServer(projects=DATA_DIR / "projects", host=WEB_HOST, port=0).start()
        print(f"GameAgents play preview → http://{WEB_HOST}:{PLAY_SERVER.port}/@play/<project>/")
    except Exception as error:  # noqa: BLE001
        print(f"GameAgents play server not started ({error})", file=sys.stderr)


def main() -> None:
    _validate_local_ports()
    if not STATIC_DIR.is_dir():
        raise SystemExit(f"Static directory does not exist: {STATIC_DIR}")
    _start_play_server()
    print(f"GameAgents WebUI → http://{WEB_HOST}:{WEB_PORT} (API: {API_ORIGIN})")
    config = uvicorn.Config(
        app, host=WEB_HOST, port=WEB_PORT, log_level="info",
        timeout_graceful_shutdown=5,
    )
    try:
        _WebServer(config).run()
    except KeyboardInterrupt:
        # Uvicorn restores and re-raises the captured SIGINT after a graceful
        # drain; the command-line runner normally suppresses this traceback.
        pass
    finally:
        _begin_shutdown()


if __name__ == "__main__":
    main()
