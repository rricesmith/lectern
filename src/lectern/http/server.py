"""Thin HTTP layer: 127.0.0.1 only, JSON API, static and contained file serving.

Cross-site safety: every request must carry a Host of 127.0.0.1:<port> or localhost:<port>
(closes DNS rebinding); writes additionally need Content-Type application/json (a plain HTML
form cannot send it) and, when an Origin is sent, the server's own origin -- compared with the
server's bind address, never with the client-supplied Host."""
from __future__ import annotations

import json
import mimetypes
import socket
import sys
import threading
import time
import traceback
import urllib.parse
import webbrowser
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .. import NAME, __version__
from ..errors import BadRequest, Forbidden, LecternError

MAX_BODY_BYTES = 1 << 20
WEB_DIR = Path(__file__).resolve().parent.parent / "web"

# Explicit table: the Windows registry can map .js to text/plain, which breaks ES modules.
MIME = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".mjs": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json",
    ".md": "text/markdown; charset=utf-8",
    ".txt": "text/plain; charset=utf-8",
    ".csv": "text/csv; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".pdf": "application/pdf",
    ".woff2": "font/woff2",
    ".woff": "font/woff",
    ".ttf": "font/ttf",
}


def content_type_for(path: Path) -> str:
    suffix = Path(path).suffix.lower()
    return MIME.get(suffix) or mimetypes.guess_type(str(path))[0] or "application/octet-stream"


@dataclass
class Request:
    method: str
    path: str
    query: dict
    headers: object
    body: object
    ctx: object


@dataclass
class Response:
    status: int
    body: bytes
    content_type: str = "application/json"
    headers: dict = None

    def __post_init__(self) -> None:
        if self.headers is None:
            self.headers = {}


def json_response(obj, status: int = 200) -> Response:
    return Response(status, json.dumps(obj, ensure_ascii=False).encode("utf-8"),
                    "application/json; charset=utf-8")


def file_response(path: Path) -> Response:
    return Response(200, Path(path).read_bytes(), content_type_for(path))


def make_handler(ctx, dispatch=None):
    """A request handler serving `ctx`. `dispatch(request)` answers a request that passed the
    Host / Origin / body checks below; the default is the project server's routes. The hub
    passes its own, so both servers share one set of checks."""
    if dispatch is None:
        from .routes import dispatch

    class Handler(BaseHTTPRequestHandler):
        server_version = f"{NAME}/{__version__}"

        def log_message(self, fmt, *args):
            sys.stderr.write("  %s\n" % (fmt % args))

        def _port(self) -> int:
            return self.server.server_address[1]

        def _host_ok(self) -> bool:
            host = self.headers.get("Host")
            return host is None or host in (f"127.0.0.1:{self._port()}",
                                            f"localhost:{self._port()}")

        def _origin_ok(self) -> bool:
            origin = self.headers.get("Origin")
            return origin is None or origin in (f"http://127.0.0.1:{self._port()}",
                                                f"http://localhost:{self._port()}")

        def _json_body(self):
            ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
            if ctype != "application/json":
                raise BadRequest("Content-Type must be application/json")
            raw_len = self.headers.get("Content-Length")
            try:
                n = int(raw_len) if raw_len is not None else 0
            except ValueError:
                raise BadRequest("invalid Content-Length") from None
            if n < 0 or n > MAX_BODY_BYTES:
                raise BadRequest(f"request body missing or larger than {MAX_BODY_BYTES} bytes")
            raw = self.rfile.read(n) if n else b"{}"
            try:
                data = json.loads(raw.decode("utf-8"))
            except UnicodeDecodeError:
                raise BadRequest("request body is not valid UTF-8") from None
            except ValueError as exc:
                raise BadRequest(f"request body is not valid JSON: {exc}") from None
            if not isinstance(data, dict):
                raise BadRequest("request body must be a JSON object")
            return data

        def _dispatch(self, method: str) -> None:
            try:
                if not self._host_ok():
                    raise Forbidden("unexpected Host header")
                parsed = urllib.parse.urlsplit(self.path)
                body = None
                if method == "POST":
                    if not self._origin_ok():
                        raise Forbidden("cross-origin request refused")
                    body = self._json_body()
                request = Request(method, parsed.path,
                                  urllib.parse.parse_qs(parsed.query, keep_blank_values=True),
                                  self.headers, body, ctx)
                response = dispatch(request)
            except LecternError as exc:
                response = json_response({"error": str(exc)}, exc.status)
            except Exception:
                traceback.print_exc()
                response = json_response({"error": "internal error (see the server console)"},
                                         500)
            self._send(response)

        def _send(self, response: Response) -> None:
            self.send_response(response.status)
            self.send_header("Content-Type", response.content_type)
            self.send_header("Content-Length", str(len(response.body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            for key, value in response.headers.items():
                self.send_header(key, value)
            self.end_headers()
            self.wfile.write(response.body)

        def do_GET(self):
            self._dispatch("GET")

        def do_POST(self):
            self._dispatch("POST")

    return Handler


class _Server(ThreadingHTTPServer):
    """`allow_reuse_address` (SO_REUSEADDR) is safe on POSIX but on Windows it lets a second
    process silently bind and listen on the same port as the first -- SO_EXCLUSIVEADDRUSE is
    the Windows-specific guard against that."""
    allow_reuse_address = sys.platform != "win32"

    def server_bind(self) -> None:
        if sys.platform == "win32" and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def make_server(ctx, host: str = "127.0.0.1", port: int = 0,
                dispatch=None) -> ThreadingHTTPServer:
    return _Server((host, port), make_handler(ctx, dispatch))


def start_background(ctx) -> list:
    """Start each module's background jobs (`background()` -> [(seconds, job)]) on daemon
    threads: each job runs once now, then every `seconds`. A failing job is reported and
    retried at its next turn; it never stops the server."""
    threads = []
    for module in ctx.modules.values():
        jobs = getattr(module, "background", None)
        for seconds, job in (jobs() if jobs else []):
            def loop(seconds=seconds, job=job, name=module.name):
                while True:
                    try:
                        job()
                    except Exception as exc:          # noqa: BLE001 - reported, then retried
                        print(f"{NAME}: {name}: background job failed: {exc!r}",
                              file=sys.stderr)
                    time.sleep(seconds)
            thread = threading.Thread(target=loop, daemon=True,
                                      name=f"{module.name}-background")
            thread.start()
            threads.append(thread)
    return threads


def serve(ctx, port: int = 8765, open_browser: bool = False) -> int:
    try:
        srv = make_server(ctx, port=port)
    except OSError as exc:
        print(f"{NAME}: cannot listen on 127.0.0.1:{port} ({exc}); pass --port N",
              file=sys.stderr)
        return 1
    url = f"http://127.0.0.1:{srv.server_address[1]}/"
    print(f"{NAME} serving {ctx.config.title} on {url}  (project: {ctx.root})")
    print("Ctrl-C to stop.")
    start_background(ctx)
    if open_browser:
        webbrowser.open(url)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nstopped")
    finally:
        srv.server_close()
    return 0
