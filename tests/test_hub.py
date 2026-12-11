"""The hub server: its checks, the project list, starting and stopping a real project server
as a child process, and shutting down. Every child a test starts is stopped by the fixture."""
import json
import shutil
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from helpers import get_json, post_json, raw_request, running_server
from lectern import hub as hubmod
from lectern import registry
from lectern.context import load_context


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def register_on(project, port):
    """Register `project`, then move it to `port` (a free one, so a test never collides with a
    real project server on the default ports)."""
    registry.register(project)
    path = registry.registry_path()
    data = json.loads(path.read_text(encoding="utf-8"))
    for entry in data["projects"]:
        if entry["path"] == str(project.resolve()):
            entry["port"] = port
    path.write_text(json.dumps(data), encoding="utf-8")


@pytest.fixture
def hub():
    hub, server = hubmod.make_hub_server(port=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield hub, server.server_address[1], thread
    finally:
        hub.stop_all()
        if thread.is_alive():
            server.shutdown()
        server.server_close()


@pytest.fixture
def plain_server():
    """Something on a port that is not a lectern server."""
    class Plain(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", "2")
            self.end_headers()
            self.wfile.write(b"{}")

        def log_message(self, *args):
            pass

    srv = ThreadingHTTPServer(("127.0.0.1", 0), Plain)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        yield srv.server_address[1]
    finally:
        srv.shutdown()
        srv.server_close()


def test_host_origin_and_body_rules(hub):
    _hub, port, _ = hub
    assert raw_request(port, "GET", "/hub/api/projects", {"Host": "evil.example"})[0] == 403
    assert raw_request(port, "GET", "/", {"Host": f"localhost:{port}"})[0] == 200
    status, _ = post_json(port, "/hub/api/shutdown", {},
                          {"Origin": "http://evil.example"})
    assert status == 403
    status, _, _ = raw_request(port, "POST", "/hub/api/shutdown",
                               {"Content-Type": "text/plain"}, b"{}")
    assert status == 400
    assert get_json(port, "/hub/api/info")[1] == {"name": "lectern", "role": "hub",
                                                  "home": str(registry.home())}


def test_page_and_assets(hub):
    _hub, port, _ = hub
    status, headers, body = raw_request(port, "GET", "/")
    assert status == 200 and headers["Content-Type"].startswith("text/html")
    assert b"/web/hub.js" in body and "script-src 'self'" in headers["Content-Security-Policy"]
    assert headers["Cache-Control"] == "no-store"
    status, headers, _ = raw_request(port, "GET", "/web/hub.js")
    assert status == 200 and headers["Content-Type"].startswith("text/javascript")
    assert raw_request(port, "GET", "/web/../../pyproject.toml")[0] == 404
    assert raw_request(port, "GET", "/api/project")[0] == 404   # the hub serves no project


def test_project_list(hub, notes_project, tmp_path):
    _hub, port, _ = hub
    assert get_json(port, "/hub/api/projects")[1]["projects"] == []
    gone = tmp_path / "gone"
    shutil.copytree(notes_project, gone)
    register_on(notes_project, free_port())
    register_on(gone, free_port())
    shutil.rmtree(gone)
    status, data = get_json(port, "/hub/api/projects")
    assert status == 200 and data["name"] == "lectern"
    first, second = data["projects"]
    assert first["index"] == 0 and first["title"] == "Notes test" and first["exists"]
    assert first["state"] == "down" and not first["started_here"] and first["error"] is None
    assert second["exists"] is False and second["error"] == "folder not found"


def test_actions_name_a_project_by_index_only(hub, notes_project):
    _hub, port, _ = hub
    register_on(notes_project, free_port())
    assert post_json(port, "/hub/api/projects/5/open", {})[0] == 404
    assert post_json(port, "/hub/api/projects/-1/open", {})[0] == 404
    assert post_json(port, f"/hub/api/projects/{notes_project}/open", {})[0] == 404
    assert post_json(port, "/hub/api/unregister/3", {})[0] == 404


def test_open_stop_restart_a_real_child(hub, notes_project):
    hub_obj, port, _ = hub
    child_port = free_port()
    register_on(notes_project, child_port)
    status, data = post_json(port, "/hub/api/projects/0/open", {})
    assert status == 200, data
    assert data == {"url": f"http://127.0.0.1:{child_port}/", "started": True}
    assert hubmod.probe(child_port, notes_project) == ("up", "")
    status, body = get_json(child_port, "/api/project")
    assert body["root"] == str(notes_project.resolve())
    assert (registry.logs_dir() / f"{child_port}.log").is_file()

    row = get_json(port, "/hub/api/projects")[1]["projects"][0]
    assert row["state"] == "up" and row["started_here"]
    assert [p["key"] for p in row["owes"]] == ["AB", "AI"]
    # Open again: already up, nothing started.
    assert post_json(port, "/hub/api/projects/0/open", {})[1]["started"] is False

    first = hub_obj.children[child_port]
    status, data = post_json(port, "/hub/api/projects/0/restart", {})
    assert status == 200 and data["started"] is True
    assert first.poll() is not None and hub_obj.children[child_port] is not first

    status, data = post_json(port, "/hub/api/projects/0/stop", {})
    assert status == 200 and data == {"stopped": True}
    assert hubmod.probe(child_port, notes_project)[0] == "down"
    assert post_json(port, "/hub/api/projects/0/stop", {})[1] == {"stopped": False}


def test_a_server_the_hub_did_not_start_is_left_alone(hub, notes_project):
    _hub, port, _ = hub
    with running_server(load_context(notes_project)) as child_port:
        register_on(notes_project, child_port)
        row = get_json(port, "/hub/api/projects")[1]["projects"][0]
        assert row["state"] == "up" and not row["started_here"]
        assert post_json(port, "/hub/api/projects/0/open", {})[1]["started"] is False
        status, data = post_json(port, "/hub/api/projects/0/stop", {})
        assert status == 409 and "not started by this hub" in data["error"]
        assert hubmod.probe(child_port, notes_project)[0] == "up"


def test_a_port_held_by_something_else_is_a_conflict(hub, notes_project, example_project,
                                                     plain_server):
    _hub, port, _ = hub
    register_on(notes_project, plain_server)
    row = get_json(port, "/hub/api/projects")[1]["projects"][0]
    assert row["state"] == "conflict"
    status, data = post_json(port, "/hub/api/projects/0/open", {})
    assert status == 409 and str(plain_server) in data["error"]
    # Another lectern project on the port is a conflict too, not this project.
    with running_server(load_context(example_project)) as other_port:
        state, detail = hubmod.probe(other_port, notes_project)
        assert state == "conflict" and "another lectern server" in detail


def test_unregister_by_index(hub, notes_project):
    _hub, port, _ = hub
    register_on(notes_project, free_port())
    status, data = post_json(port, "/hub/api/unregister/0", {})
    assert status == 200 and data["removed"]["path"] == str(notes_project.resolve())
    assert registry.load() == []


def test_shutdown_stops_children_and_the_hub(hub, notes_project):
    hub_obj, port, thread = hub
    child_port = free_port()
    register_on(notes_project, child_port)
    assert post_json(port, "/hub/api/projects/0/open", {})[0] == 200
    proc = hub_obj.children[child_port]
    status, data = post_json(port, "/hub/api/shutdown", {})
    assert status == 200 and data == {"stopping": True}
    assert proc.poll() is not None and hub_obj.children == {}
    thread.join(5)
    assert not thread.is_alive()
    assert hubmod.probe(child_port, notes_project)[0] == "down"


def test_hub_stop_command(hub, capsys):
    from lectern.cli import main
    _hub, port, thread = hub
    assert hubmod.hub_answers(port)
    assert main(["hub", "--stop", "--port", str(port)]) == 0
    assert "shutting down" in capsys.readouterr().out
    thread.join(5)
    assert not thread.is_alive()
