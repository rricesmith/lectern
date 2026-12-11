"""The project hub: a small server listing every registered project, starting each one's own
`lectern serve` as a child process on demand.

The hub never loads a project in-process (a project's plugin readers are its own code): it reads
each project's title from its config file and everything else from the project's own server,
once that is running. A child is started windowless (`pythonw` where there is one) and
detached, with its output in `<home>/logs/<port>.log`, since it has no console to print to.

Whether a project is running is decided by asking its port for `/api/project` and comparing the
`root` it reports with the registered folder: a port answered by anything else is a conflict,
never mistaken for the project. The hub stops only the children it started itself; a project
server started some other way is reported as running and left alone.

Requests to the hub pass the same Host / Origin / Content-Type checks as a project server
(`http/server.py`). Its writes name a project by its index in the registry, never by a path,
so the hub can only start servers for folders registered from the command line.
"""
from __future__ import annotations

import http.client
import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

from . import NAME, registry
from .errors import BadRequest, Conflict, LecternError, NotFound

HUB_PORT = 8760
START_TIMEOUT = 10.0      # seconds to wait for a started server to answer
STOP_TIMEOUT = 5.0
PROBE_CONNECT_TIMEOUT = 0.25   # a listening local port accepts at once; Windows takes ~2 s to
                               # report a refused one, so a short connect timeout means "down"
PROBE_READ_TIMEOUT = 3.0

PROJECT_ACTION_RE = re.compile(r"/hub/api/projects/(\d+)/(open|stop|restart)")
UNREGISTER_RE = re.compile(r"/hub/api/unregister/(\d+)")


# -- talking to a local server -------------------------------------------------------------

def local_request(port: int, method: str, path: str, body=None,
                  timeout: float = PROBE_READ_TIMEOUT):
    """(status, parsed JSON or None) from 127.0.0.1:<port>, or None when nothing answers.
    http.client directly, not urllib: no proxy settings apply to a local request."""
    try:
        sock = socket.create_connection(("127.0.0.1", port), timeout=PROBE_CONNECT_TIMEOUT)
    except OSError:
        return None
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    conn.sock = sock
    sock.settimeout(timeout)
    try:
        headers = {"Accept": "application/json"}
        data = None
        if method == "POST":
            data = json.dumps(body or {}).encode("utf-8")
            headers["Content-Type"] = "application/json"
        conn.request(method, path, body=data, headers=headers)
        resp = conn.getresponse()
        raw = resp.read()
    except (OSError, http.client.HTTPException):
        return None
    finally:
        conn.close()
    try:
        return resp.status, json.loads(raw.decode("utf-8"))
    except ValueError:
        return resp.status, None


def probe(port: int, root) -> tuple[str, str]:
    """(state, detail) of a project's port: "up" when a lectern server for `root` answers it,
    "down" when nothing does, "conflict" when something else does."""
    answer = local_request(port, "GET", "/api/project")
    if answer is None:
        return "down", ""
    status, data = answer
    if status == 200 and isinstance(data, dict) and data.get("name") == NAME:
        served = data.get("root")
        if (isinstance(served, str)
                and registry.folder_key(served) == registry.folder_key(root)):
            return "up", ""
        where = f" for {served}" if isinstance(served, str) else ""
        return "conflict", f"port {port} is held by another {NAME} server{where}"
    return "conflict", f"port {port} is held by something that is not this project"


def hub_answers(port: int) -> bool:
    """Whether a lectern hub is what answers 127.0.0.1:<port>."""
    answer = local_request(port, "GET", "/hub/api/info")
    return (answer is not None and answer[0] == 200 and isinstance(answer[1], dict)
            and answer[1].get("name") == NAME and answer[1].get("role") == "hub")


# -- starting processes without a window ---------------------------------------------------

def windowless_python() -> str:
    """`pythonw` beside the running interpreter when there is one (Windows), else the
    interpreter itself."""
    exe = Path(sys.executable)
    if sys.platform == "win32":
        candidate = exe.with_name("pythonw.exe")
        if candidate.is_file():
            return str(candidate)
    return str(exe)


def spawn_detached(args: list, log_path: Path, *, breakaway: bool = False) -> subprocess.Popen:
    """Start `python -m lectern <args>` with no window, its own process group, no stdin, and
    stdout/stderr written to `log_path` (replaced on each start). `breakaway` also asks Windows
    to take it out of the caller's job object, so closing the terminal that ran `lectern
    launch` does not take the hub with it; when the job does not allow that, it starts
    without."""
    log_path.parent.mkdir(parents=True, exist_ok=True)
    command = [windowless_python(), "-m", NAME, *args]
    with open(log_path, "wb") as log:
        options = {"stdin": subprocess.DEVNULL, "stdout": log, "stderr": subprocess.STDOUT,
                   "cwd": str(registry.home()), "close_fds": True}
        if sys.platform == "win32":
            flags = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
            if breakaway:
                try:
                    return subprocess.Popen(
                        command, creationflags=flags | subprocess.CREATE_BREAKAWAY_FROM_JOB,
                        **options)
                except OSError:
                    pass   # the job forbids breaking away; start inside it
            return subprocess.Popen(command, creationflags=flags, **options)
        return subprocess.Popen(command, start_new_session=True, **options)


def log_tail(path: Path, lines: int = 12) -> str:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    return "\n".join(text.rstrip("\n").split("\n")[-lines:])


# -- the hub ---------------------------------------------------------------------------------

class Hub:
    """The hub's state: the children it started, by port. Everything else is read from the
    registry and the projects on every request."""

    def __init__(self) -> None:
        self.children: dict[int, subprocess.Popen] = {}
        self.lock = threading.Lock()
        self.server = None   # set by make_hub_server; shut down by POST /hub/api/shutdown

    # The registry entry a request names; an index from the request, never a path.
    def entry(self, index: int) -> dict:
        entries = registry.load()
        if not 0 <= index < len(entries):
            raise NotFound(f"no project number {index} in the registry")
        return entries[index]

    def _tracked(self, port: int):
        """The live child this hub started on `port`, or None (a child that exited is
        forgotten)."""
        proc = self.children.get(port)
        if proc is not None and proc.poll() is not None:
            del self.children[port]
            proc = None
        return proc

    def describe(self, index: int, entry: dict) -> dict:
        from .config import CONFIG_FILENAME, load_config
        path, port = entry["path"], entry["port"]
        row = {"index": index, "path": path, "port": port,
               "url": f"http://127.0.0.1:{port}/", "exists": Path(path).is_dir(),
               "title": None, "error": None, "state": "down", "detail": "",
               "started_here": False, "owes": None}
        if not row["exists"]:
            row["error"] = "folder not found"
            return row
        try:
            row["title"] = load_config(registry.project_root(path) / CONFIG_FILENAME).title
        except LecternError as exc:
            row["error"] = str(exc)
        row["state"], row["detail"] = probe(port, path)
        with self.lock:
            row["started_here"] = self._tracked(port) is not None
        if row["state"] == "up":
            row["owes"] = self._owes(port)
        return row

    @staticmethod
    def _owes(port: int):
        """Per person, how many things they owe, from the project's own /api/status."""
        answer = local_request(port, "GET", "/api/status")
        if answer is None or answer[0] != 200 or not isinstance(answer[1], dict):
            return None
        return [{"key": p.get("key"), "name": p.get("name"), "count": len(p.get("owes", []))}
                for p in answer[1].get("people", [])]

    def projects(self) -> list:
        entries = registry.load()
        rows = [None] * len(entries)
        # Probe in parallel: one slow or busy project should not hold up the page.
        threads = [threading.Thread(target=lambda n=n, e=e: rows.__setitem__(
                       n, self.describe(n, e)), daemon=True) for n, e in enumerate(entries)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        return rows

    def open(self, index: int) -> dict:
        """Start the project's server unless it is already up, and wait until it answers."""
        entry = self.entry(index)
        path, port = entry["path"], entry["port"]
        url = f"http://127.0.0.1:{port}/"
        registry.project_root(path)   # a missing folder or config is a 400, not a dead child
        with self.lock:
            state, detail = probe(port, path)
            if state == "up":
                return {"url": url, "started": False}
            if state == "conflict":
                raise Conflict(detail)
            log = registry.logs_dir() / f"{port}.log"
            proc = spawn_detached(["--root", path, "serve", "--port", str(port)], log)
            self.children[port] = proc
            deadline = time.monotonic() + START_TIMEOUT
            while time.monotonic() < deadline:
                if proc.poll() is not None:
                    del self.children[port]
                    raise Conflict(f"the server for {path} exited at once (log {log}):\n"
                                   + log_tail(log))
                state, detail = probe(port, path)
                if state == "up":
                    return {"url": url, "started": True}
                if state == "conflict":
                    break
                time.sleep(0.2)
            self._stop_process(port)
            raise Conflict(detail or f"the server for {path} did not answer within "
                           f"{START_TIMEOUT:g} s (log {log})")

    def _stop_process(self, port: int) -> bool:
        proc = self.children.pop(port, None)
        if proc is None:
            return False
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(STOP_TIMEOUT)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(STOP_TIMEOUT)
        return True

    def stop(self, index: int) -> dict:
        """Stop the project's server, if this hub started it. One started some other way is
        left alone: the hub will not kill a process it does not know."""
        entry = self.entry(index)
        port = entry["port"]
        with self.lock:
            if self._tracked(port) is not None:
                self._stop_process(port)
                return {"stopped": True}
            state, _detail = probe(port, entry["path"])
        if state == "down":
            return {"stopped": False}
        raise Conflict(f"the server on port {port} was not started by this hub; stop it where "
                       "it was started")

    def restart(self, index: int) -> dict:
        self.stop(index)
        return self.open(index)

    def unregister(self, index: int) -> dict:
        entry = self.entry(index)
        with self.lock:
            self._stop_process(entry["port"])
        removed = registry.unregister(entry["path"])
        return {"removed": removed}

    def stop_all(self) -> None:
        with self.lock:
            for port in list(self.children):
                self._stop_process(port)

    def shutdown(self) -> dict:
        """Stop every child, then the hub itself, once this answer has been sent."""
        self.stop_all()
        if self.server is not None:
            server = self.server
            threading.Thread(target=lambda: (time.sleep(0.2), server.shutdown()),
                             daemon=True).start()
        return {"stopping": True}


# -- routes ----------------------------------------------------------------------------------

def dispatch(req):
    from .http.routes import _shell_response, _static
    from .http.server import WEB_DIR, json_response
    hub, p = req.ctx, req.path
    if req.method == "GET":
        if p in ("/", "/index.html", "/hub.html"):
            return _shell_response(WEB_DIR / "hub.html")
        if p.startswith("/web/"):
            return _static(WEB_DIR, p[len("/web/"):], shell=True)
        if p == "/hub/api/info":
            return json_response({"name": NAME, "role": "hub",
                                  "home": str(registry.home())})
        if p == "/hub/api/projects":
            return json_response({"name": NAME, "projects": hub.projects(),
                                  "home": str(registry.home())})
    else:
        m = PROJECT_ACTION_RE.fullmatch(p)
        if m:
            index, action = int(m.group(1)), m.group(2)
            return json_response(getattr(hub, action)(index))
        m = UNREGISTER_RE.fullmatch(p)
        if m:
            return json_response(hub.unregister(int(m.group(1))))
        if p == "/hub/api/shutdown":
            return json_response(hub.shutdown())
    raise NotFound(f"no route for {req.method} {p}")


def make_hub_server(port: int = HUB_PORT, hub: Hub | None = None):
    from .http.server import make_server
    hub = hub or Hub()
    server = make_server(hub, port=port, dispatch=dispatch)
    hub.server = server
    return hub, server


def run_hub(port: int = HUB_PORT) -> int:
    """Serve the hub until it is shut down (the page's Shut down, `lectern hub --stop`) or
    interrupted; either way, stop the children it started."""
    try:
        hub, server = make_hub_server(port)
    except OSError as exc:
        if hub_answers(port):
            print(f"{NAME} hub is already running on http://127.0.0.1:{port}/")
            return 0
        print(f"{NAME}: cannot listen on 127.0.0.1:{port} ({exc}); pass --port N",
              file=sys.stderr)
        return 1
    print(f"{NAME} hub on http://127.0.0.1:{port}/  (registry: {registry.registry_path()})",
          flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nstopped")
    finally:
        hub.stop_all()
        server.server_close()
    return 0


def stop_hub(port: int = HUB_PORT) -> bool:
    """Ask the hub on `port` to shut down. False when no hub answers there."""
    if not hub_answers(port):
        return False
    answer = local_request(port, "POST", "/hub/api/shutdown", {})
    return answer is not None and answer[0] == 200


def launch(port: int = HUB_PORT, open_browser: bool = True) -> int:
    """Make sure a hub answers on `port` (starting one, windowless and detached, when nothing
    does), then open it in the browser."""
    url = f"http://127.0.0.1:{port}/"
    if not hub_answers(port):
        if local_request(port, "GET", "/") is not None:
            print(f"{NAME}: port {port} is answered by something that is not the hub; pass "
                  "--port N", file=sys.stderr)
            return 1
        log = registry.logs_dir() / f"{port}.log"
        proc = spawn_detached(["hub", "--port", str(port)], log, breakaway=True)
        deadline = time.monotonic() + START_TIMEOUT
        while not hub_answers(port):
            if proc.poll() is not None or time.monotonic() > deadline:
                print(f"{NAME}: the hub did not start (log {log})", file=sys.stderr)
                tail = log_tail(log)
                if tail:
                    print(tail, file=sys.stderr)
                return 1
            time.sleep(0.2)
        print(f"started the {NAME} hub on {url}")
    else:
        print(f"the {NAME} hub is running on {url}")
    if open_browser:
        import webbrowser
        webbrowser.open(url)
    return 0


# -- shortcuts (Windows) ---------------------------------------------------------------------

SHORTCUT_FOLDERS = {"desktop": "Desktop", "start_menu": "Programs", "startup": "Startup"}

_SHORTCUT_SCRIPT = r"""
$shell = New-Object -ComObject WScript.Shell
$lnk = $shell.CreateShortcut($env:LNK_PATH)
$lnk.TargetPath = $env:LNK_TARGET
$lnk.Arguments = $env:LNK_ARGS
$lnk.WorkingDirectory = $env:LNK_DIR
$lnk.Description = $env:LNK_DESCRIPTION
$lnk.Save()
"""


def _powershell(script: str, env: dict | None = None) -> str:
    done = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                          capture_output=True, text=True, timeout=60,
                          env={**os.environ, **(env or {})},
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if done.returncode != 0:
        raise BadRequest(f"PowerShell failed: {done.stderr.strip() or done.stdout.strip()}")
    return done.stdout.strip()


def special_folder(name: str) -> Path:
    """A Windows shell folder by its .NET name (Desktop, Programs, Startup), following any
    redirection (a Desktop kept in OneDrive, say)."""
    return Path(_powershell(f"[Environment]::GetFolderPath('{name}')"))


def shortcut_plan(where: list) -> list:
    """What `lectern shortcut` makes: [{path, target, arguments, workdir}] per folder. The
    Startup shortcut starts the hub without opening a browser."""
    plans = []
    for key in where:
        args = f"-m {NAME} launch" + (" --no-browser" if key == "startup" else "")
        plans.append({"path": str(special_folder(SHORTCUT_FOLDERS[key]) / f"{NAME}.lnk"),
                      "target": windowless_python(), "arguments": args,
                      "workdir": str(registry.home())})
    return plans


def make_shortcut(plan: dict) -> None:
    Path(plan["workdir"]).mkdir(parents=True, exist_ok=True)
    _powershell(_SHORTCUT_SCRIPT, {"LNK_PATH": plan["path"], "LNK_TARGET": plan["target"],
                                   "LNK_ARGS": plan["arguments"], "LNK_DIR": plan["workdir"],
                                   "LNK_DESCRIPTION": f"Open the {NAME} project hub"})
