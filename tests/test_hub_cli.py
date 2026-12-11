"""The registry and launcher commands: register, unregister, projects, init registering,
hub --stop, launch and shortcut (--dry-run only: no shortcut is ever made by a test)."""
import json
import socket
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from lectern import hub, registry
from lectern.cli import main


def run(capsys, *argv):
    code = main(list(argv))
    out = capsys.readouterr()
    return code, out.out, out.err


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_register_unregister_and_projects(capsys, notes_project, monkeypatch):
    code, out, _ = run(capsys, "register", str(notes_project))
    assert code == 0 and "registered:" in out and str(registry.FIRST_PORT) in out
    code, out, _ = run(capsys, "register", str(notes_project))
    assert code == 0 and "already registered" in out
    # With no DIR: the project found from the current directory.
    monkeypatch.chdir(notes_project / "data")
    code, out, _ = run(capsys, "register")
    assert code == 0 and "already registered" in out

    code, out, _ = run(capsys, "projects", "--json")
    data = json.loads(out)
    assert data["projects"][0]["path"] == str(notes_project.resolve())
    assert data["projects"][0]["state"] in ("down", "conflict")   # nothing of ours runs there
    code, out, _ = run(capsys, "projects")
    assert code == 0 and str(notes_project.resolve()) in out

    code, out, _ = run(capsys, "unregister")
    assert code == 0 and "unregistered" in out
    code, out, _ = run(capsys, "unregister", str(notes_project))
    assert code == 1 and "not registered" in out
    code, out, _ = run(capsys, "projects")
    assert "no projects registered" in out


def test_register_refuses_a_folder_without_a_config(capsys, tmp_path):
    code, _, err = run(capsys, "register", str(tmp_path))
    assert code == 1 and "lectern.toml" in err
    assert registry.load() == []


def test_init_registers_the_project(capsys, tmp_path):
    project = tmp_path / "fresh"
    project.mkdir()
    code, out, _ = run(capsys, "--root", str(project), "init")
    assert code == 0 and "registered:" in out
    assert registry.load() == [{"path": str(project.resolve()), "port": registry.FIRST_PORT}]
    other = tmp_path / "other"
    other.mkdir()
    code, out, _ = run(capsys, "--root", str(other), "init", "--no-register")
    assert code == 0 and "registered" not in out and len(registry.load()) == 1


def test_init_still_succeeds_when_the_registry_cannot_be_written(capsys, tmp_path,
                                                                 lectern_home):
    lectern_home.parent.mkdir(parents=True, exist_ok=True)
    lectern_home.write_text("a file where the home directory should be", encoding="utf-8")
    project = tmp_path / "fresh"
    project.mkdir()
    code, out, err = run(capsys, "--root", str(project), "init")
    assert code == 0 and "wrote lectern.toml" in out
    assert "warning: not registered" in err


def test_hub_stop_without_a_hub(capsys):
    code, out, _ = run(capsys, "hub", "--stop", "--port", str(free_port()))
    assert code == 1 and "no hub answers" in out


def test_launch_refuses_a_port_held_by_something_else(capsys):
    class Plain(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Length", "2")
            self.end_headers()
            self.wfile.write(b"hi")

        def log_message(self, *args):
            pass

    srv = ThreadingHTTPServer(("127.0.0.1", 0), Plain)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        code, _, err = run(capsys, "launch", "--no-browser", "--port",
                           str(srv.server_address[1]))
    finally:
        srv.shutdown()
        srv.server_close()
    assert code == 1 and "not the hub" in err


def test_shortcut_dry_run(capsys, monkeypatch, tmp_path, lectern_home):
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(hub, "special_folder", lambda name: tmp_path / name)
    made = []
    monkeypatch.setattr(hub, "make_shortcut", made.append)
    code, out, _ = run(capsys, "shortcut", "--dry-run")
    lines = out.strip().split("\n")
    assert code == 0 and len(lines) == 1
    assert lines[0].startswith("would create " + str(tmp_path / "Desktop" / "lectern.lnk"))
    assert lines[0].endswith("-m lectern launch")
    code, out, _ = run(capsys, "shortcut", "--desktop", "--start-menu", "--startup",
                       "--dry-run")
    lines = out.strip().split("\n")
    assert [str(tmp_path / f / "lectern.lnk") in line
            for f, line in zip(("Desktop", "Programs", "Startup"), lines)] == [True] * 3
    assert lines[2].endswith("-m lectern launch --no-browser")
    assert made == [] and not (tmp_path / "Desktop").exists()


def test_shortcut_plan_targets_the_windowless_interpreter(monkeypatch, tmp_path, lectern_home):
    monkeypatch.setattr(hub, "special_folder", lambda name: tmp_path / name)
    (plan,) = hub.shortcut_plan(["startup"])
    assert plan["target"] == hub.windowless_python()
    assert plan["arguments"] == "-m lectern launch --no-browser"
    assert plan["workdir"] == str(lectern_home)


def test_shortcut_is_windows_only(capsys, monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    code, _, err = run(capsys, "shortcut", "--dry-run")
    assert code == 1 and "Windows only" in err
