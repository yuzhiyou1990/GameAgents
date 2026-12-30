"""试玩服务:与控制台不同源(端口不同)的只读静态服务。

/@play/<项目>/… = game/dist(构建产物),/@dev/<项目>/… = game/app(源码,改完刷新即可)。
HTML 会注入 /@bridge.js,把就绪、报错、帧率和场景报给父页面;测试时可关掉注入。
只认 Host 为 localhost 或 IP 字面量,只收 GET / HEAD,路径不能出各自的根目录。
"""
from __future__ import annotations

import ipaddress
import mimetypes
import re
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import SLUG_RE

TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".mjs": "text/javascript; charset=utf-8",
         ".json": "application/json; charset=utf-8", ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml", ".webp": "image/webp",
         ".avif": "image/avif", ".woff2": "font/woff2", ".woff": "font/woff", ".ttf": "font/ttf", ".otf": "font/otf", ".wav": "audio/wav",
         ".mp3": "audio/mpeg", ".m4a": "audio/mp4", ".ogg": "audio/ogg", ".glb": "model/gltf-binary", ".gltf": "model/gltf+json",
         ".wasm": "application/wasm", ".md": "text/plain; charset=utf-8"}
MODES = {"@play": "dist", "@dev": "app"}
BRIDGE = "/@bridge.js"
CSP = ("default-src 'self' blob: data:; script-src 'self' 'unsafe-inline' 'unsafe-eval' 'wasm-unsafe-eval' blob:; "
       "style-src 'self' 'unsafe-inline'; img-src 'self' blob: data:; media-src 'self' blob: data:; font-src 'self' data:; "
       "connect-src 'self' blob: data:; worker-src 'self' blob:; form-action 'none'; base-uri 'self'")
BRIDGE_JS = r"""(()=>{if(window.parent===window)return;
const send=m=>window.parent.postMessage(Object.assign({__ga:1},m),'*');
addEventListener('error',e=>{const t=e.target;send({type:'error',message:t&&t!==window&&(t.src||t.href)?'Failed to load '+(t.src||t.href):String(e.message||e.error||e)})},true);
addEventListener('unhandledrejection',e=>send({type:'error',message:String((e.reason&&e.reason.message)||e.reason)}));
const err=console.error.bind(console);console.error=(...a)=>{send({type:'error',message:a.map(String).join(' ').slice(0,600)});err(...a)};
const t0=performance.now();let ready=false,frames=0,last=t0,worst=0,prev=t0;
const tick=now=>{frames++;worst=Math.max(worst,now-prev);prev=now;
if(now-last>=1000){const g=window.__GAME__;let state=null;try{state=g&&g.ready?g.state():null}catch(e){}
send({type:'stats',fps:Math.round(frames*1000/(now-last)),worst:Math.round(worst),scene:g&&g.scene,paused:!!(g&&g.paused),state,w:innerWidth,h:innerHeight});frames=0;worst=0;last=now}
if(!ready&&window.__GAME__&&window.__GAME__.ready){ready=true;send({type:'ready',version:window.__GAME__.version,ms:Math.round(now-t0)})}
requestAnimationFrame(tick)};requestAnimationFrame(tick);
addEventListener('message',e=>{const d=e.data,g=window.__GAME__;if(e.source!==window.parent||!d||!d.__ga||!g)return;
try{if(d.type==='pause')g.pause();else if(d.type==='resume')g.resume();else if(d.type==='reset')g.reset(d.seed)}catch(x){send({type:'error',message:String(x)})}});
})();
"""


def _host_ok(header: str) -> bool:
    h = header.strip()
    host = h[1:h.index("]")] if h.startswith("[") and "]" in h else h.rsplit(":", 1)[0] if h.count(":") == 1 else h
    if host == "localhost":
        return True
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        return False


class PlayServer:
    def __init__(self, projects: Path, host: str = "127.0.0.1", port: int = 0, bridge: bool = True):
        self.projects, self.bridge = Path(projects), bridge
        self.httpd = ThreadingHTTPServer((host, port), self._handler())
        self.httpd.daemon_threads = True
        self.port = self.httpd.server_address[1]

    def resolve(self, path: str) -> Path | None:
        parts = path.lstrip("/").split("/", 2)
        if len(parts) < 3 or parts[0] not in MODES or not SLUG_RE.fullmatch(parts[1]):
            return None
        base = self.projects / parts[1]
        from . import engines
        if engines.is_native(base):
            return None
        if parts[0] == "@dev":
            # Never expose the Unity project, cache, or editor-only source as a web player.
            if engines.engine(base) in engines.NATIVE or any(engines.root(base, e).exists() for e in engines.NATIVE):
                return None
        root = base / "game" / MODES[parts[0]]
        if any(p.is_symlink() for p in (base, base / "game", root)):
            return None
        root = root.resolve()
        target = (root / (parts[2] or "index.html")).resolve()
        if target.is_dir():
            target = (target / "index.html").resolve()
        rel = target.relative_to(root) if target == root or root in target.parents else None
        return None if rel is None or any(p.startswith(".") for p in rel.parts) else target

    def url(self, project: str, mode: str = "@play") -> str:
        return f"http://127.0.0.1:{self.port}/{mode}/{urllib.parse.quote(project)}/"

    def _handler(self):
        server = self

        class H(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *a):
                pass

            def _send(self, code: int, body: bytes, ctype: str, extra=()):
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Security-Policy", CSP)
                self.send_header("X-Content-Type-Options", "nosniff")
                for k, v in extra:
                    self.send_header(k, v)
                self.end_headers()
                if self.command != "HEAD":
                    self.wfile.write(body)

            def _deny(self, code: int, msg: str):
                self._send(code, msg.encode(), "text/plain; charset=utf-8")

            def do_HEAD(self):
                self.do_GET()

            def do_GET(self):
                if not _host_ok(self.headers.get("Host") or ""):
                    return self._deny(403, "bad host")
                path = urllib.parse.unquote(urllib.parse.urlsplit(self.path).path)
                if "\0" in path:
                    return self._deny(400, "bad request")
                if path == BRIDGE:
                    return self._send(200, BRIDGE_JS.encode(), TYPES[".js"])
                m = re.fullmatch(r"/(@play|@dev)/([^/]+)", path)
                if m:
                    return self._send(301, b"", "text/plain", [("Location", path + "/")])
                p = server.resolve(path)
                if p is None or not p.is_file():
                    return self._deny(404, "not found")
                data = p.read_bytes()
                ctype = TYPES.get(p.suffix.lower()) or mimetypes.guess_type(p.name)[0] or "application/octet-stream"
                if server.bridge and p.suffix.lower() == ".html":
                    tag = f'<script src="{BRIDGE}"></script>'.encode()
                    hit = re.search(rb"<head[^>]*>", data, re.I)
                    data = data[:hit.end()] + tag + data[hit.end():] if hit else tag + data
                rng = re.fullmatch(r"bytes=(\d+)-(\d*)", self.headers.get("Range") or "")     # Safari 播放音频需要
                if rng and int(rng[1]) < len(data):
                    a, b = int(rng[1]), min(int(rng[2] or len(data) - 1), len(data) - 1)
                    return self._send(206, data[a:b + 1], ctype, [("Content-Range", f"bytes {a}-{b}/{len(data)}"), ("Accept-Ranges", "bytes")])
                self._send(200, data, ctype, [("Accept-Ranges", "bytes")])

            def do_POST(self):
                self._deny(405, "read only")

            do_PUT = do_DELETE = do_PATCH = do_POST

        return H

    def start(self) -> "PlayServer":
        threading.Thread(target=self.httpd.serve_forever, daemon=True, name="game-play").start()
        return self

    def stop(self):
        self.httpd.shutdown()
        self.httpd.server_close()

    def __enter__(self):
        return self.start()

    def __exit__(self, *a):
        self.stop()
