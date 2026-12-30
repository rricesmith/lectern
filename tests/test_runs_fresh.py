"""Run fingerprints, freshness, checks, `lectern run`, probes, and figures linked to runs."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from helpers import get_json, post_json, raw_request, running_server
from lectern.check import check_project
from lectern.cli import main
from lectern.context import load_context
from lectern.errors import BadRequest, ConfigError, Forbidden
from lectern.modules.checkpoints import records as cp_records
from lectern.modules.runs import fingerprint, records

KEY = "2026-01-14-a"      # key run: its input changed since (a stale fingerprint)
KEPT = "2026-01-12-b"     # kept run: a check proposed, waiting for the reviewer
HAS_GIT = shutil.which("git") is not None


@pytest.fixture
def ctx(example_project):
    return load_context(example_project)


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch):
    monkeypatch.setattr(cp_records, "today", lambda: "2026-02-03")
    # Git answers are reused for a moment; these tests change trees between reads.
    monkeypatch.setattr(fingerprint, "MEMO_SECONDS", 0.0)


def record_text(project, run_id):
    return (project / "lectern" / "runs" / run_id / "run.md").read_text(encoding="utf-8")


# -- the notation -----------------------------------------------------------------------------

def test_a_line_pins_down_code_files_and_probes():
    basis = records.Basis()
    records.read_line("`code@3f2a9c1e8b04` (dirty, diff sha256 0011223344556677); "
                      "`data:a.csv` sha256 89ABCDEF01234567 (3 files); "
                      "probe `python --version`: Python 3.12.4", basis)
    assert basis.code == {"code": ("3f2a9c1e8b04", "0011223344556677")}
    assert basis.files == {"data:a.csv": "89abcdef01234567"}
    assert basis.probes == {"python --version": "Python 3.12.4"}


def test_an_approved_check_moves_the_basis_and_a_proposed_one_does_not():
    text = """---
title: t
started: 2026-02-01
---

## Code

- `code@aaaaaaa` (clean)
- tracked: `src/`, `code:lib/x.py`

## Inputs

- `data:a.csv` sha256 1111111111111111

## Checks

- [AI 2026-02-02] Moved. Basis: `data:a.csv` sha256 2222222222222222. [approved AB 2026-02-03]
- [AI 2026-02-04] Moved again. Basis: `code@bbbbbbb` (clean).
- a note that is not a check
"""
    run = records.parse(text, "r")
    assert run.problems == []
    basis = records.basis_of(run)
    assert basis.files == {"data:a.csv": "2222222222222222"}
    assert basis.code == {"code": ("aaaaaaa", "")}
    assert basis.tracked == {"code": ["src/", "lib/x.py"]}
    found = records.checks(run)
    assert [(c["n"], c["verdict"], c["decided_by"]) for c in found] == [
        (1, "approved", "AB"), (2, None, None)]
    assert found[1]["text"] == "Moved again. Basis: `code@bbbbbbb` (clean)."


def test_record_edits_change_only_their_lines():
    text = "---\ntitle: t\nstarted: 2026-02-01\nstatus: kept\n---\n\n## Notes\n\nA note.\n"
    added = records.append_bullet(text, "Checks", "[AI 2026-02-02] Fine.")
    assert added == text + "\n## Checks\n\n- [AI 2026-02-02] Fine.\n"
    again = records.append_bullet(added, "Checks", "[AI 2026-02-03] Also fine.")
    assert again.endswith("- [AI 2026-02-02] Fine.\n- [AI 2026-02-03] Also fine.\n")
    decided = records.append_to_check(again, 2, "[rejected AB 2026-02-04: no]")
    assert decided.endswith("- [AI 2026-02-03] Also fine. [rejected AB 2026-02-04: no]\n")
    assert records.checks(records.parse(decided, "r"))[1]["reason"] == "no"
    status = records.set_front(text, "status", "superseded")
    status = records.set_front(status, "superseded_by", "2026-02-02-a")
    assert status.startswith("---\ntitle: t\nstarted: 2026-02-01\nstatus: superseded\n"
                             "superseded_by: 2026-02-02-a\n---\n")
    assert records.set_front(status, "superseded_by", None) == records.set_front(
        text, "status", "superseded")
    crlf = text.replace("\n", "\r\n")
    assert records.append_bullet(crlf, "Checks", "x").endswith("## Checks\r\n\r\n- x\r\n")
    with pytest.raises(ValueError):
        records.append_to_check(text, 1, "[approved AB 2026-02-04]")


# -- freshness of the example's runs ----------------------------------------------------------

def test_the_example_runs_freshness(ctx):
    key = ctx.module("runs").item(KEY)["freshness"]
    assert key["state"] == "stale"
    assert key["reasons"] == [{"kind": "file", "ref": "project:data/stations.csv",
                               "state": "stale", "detail": "changed since the run"}]
    assert key["outputs"] == [{"ref": "figures:current/onset-map.png", "state": "same"}]
    assert key["pending"] is None
    kept = ctx.module("runs").item(KEPT)
    assert kept["freshness"]["pending"]["n"] == 1
    assert [r["state"] for r in kept["freshness"]["reasons"]] == ["unknown", "stale"]
    assert kept["checks"][0]["verdict"] is None
    assert ctx.module("runs").item("2026-01-11-a")["freshness"]["state"] == "unchecked"


def test_a_missing_input_and_a_changed_output(ctx, example_project):
    (example_project / "data" / "stations.csv").unlink()
    (example_project / "figures" / "current" / "onset-map.png").write_bytes(b"new")
    fresh = ctx.module("runs").item(KEY)["freshness"]
    assert fresh["state"] == "missing"
    assert fresh["outputs"] == [{"ref": "figures:current/onset-map.png", "state": "changed"}]


# -- checks -----------------------------------------------------------------------------------

def test_propose_and_approve_a_check(ctx, example_project):
    runs = ctx.module("runs")
    item = runs.propose_check(KEY, "AI", "Two rows added; the map reads neither")
    assert item["freshness"]["pending"]["n"] == 1
    assert record_text(example_project, KEY).endswith(
        "## Checks\n\n- [AI 2026-02-03] Two rows added; the map reads neither. Basis: "
        "`project:data/stations.csv` sha256 6147d0d87d5e1320.\n")
    with pytest.raises(BadRequest, match="waiting for a decision"):
        runs.propose_check(KEY, "AI", "again")
    with pytest.raises(Forbidden):
        runs.decide_check(KEY, 1, "approved", "AI")
    item = runs.decide_check(KEY, 1, "approved", "AB")
    assert item["freshness"]["state"] == "current"
    assert item["checks"][0]["decided_by"] == "AB"
    with pytest.raises(BadRequest, match="already approved"):
        runs.decide_check(KEY, 1, "rejected", "AB")


def test_a_rejected_check_leaves_the_run_stale(ctx):
    runs = ctx.module("runs")
    item = runs.decide_check(KEPT, 1, "rejected", "AB", reason="rerun it")
    assert item["freshness"]["state"] == "stale"
    assert item["freshness"]["pending"] is None
    assert item["checks"][0]["reason"] == "rerun it"


def test_a_check_needs_a_note_and_a_fresh_sha(ctx):
    runs = ctx.module("runs")
    with pytest.raises(BadRequest, match="note"):
        runs.propose_check(KEY, "AI", "  ")
    with pytest.raises(BadRequest, match="']'"):
        runs.propose_check(KEY, "AI", "a [bracket]")
    from lectern.safewrite import StaleError
    with pytest.raises(StaleError):
        runs.propose_check(KEY, "AI", "fine", sha="0" * 64)


def test_set_status(ctx, example_project):
    runs = ctx.module("runs")
    with pytest.raises(BadRequest, match="superseded_by"):
        runs.set_status(KEY, "superseded", "AB")
    item = runs.set_status(KEY, "superseded", "AB", superseded_by=KEPT)
    assert (item["status"], item["superseded_by"]["id"]) == ("superseded", KEPT)
    item = runs.set_status(KEY, "kept", "AB")
    assert item["superseded_by"] is None
    assert "superseded_by" not in record_text(example_project, KEY)
    with pytest.raises(BadRequest, match="status"):
        runs.set_status(KEY, "great", "AB")


def test_the_routes(ctx, example_project):
    with running_server(ctx) as port:
        sha = get_json(port, f"/api/runs/items/{KEY}")[1]["sha"]
        status, body = post_json(port, f"/api/runs/{KEY}/checks",
                                 {"note": "Fine", "author": "AI", "sha": sha})
        assert status == 200 and body["item"]["freshness"]["pending"]["n"] == 1
        status, body = post_json(port, f"/api/runs/{KEY}/checks/1",
                                 {"verdict": "approved", "sha": sha})
        assert status == 409
        sha = body and get_json(port, f"/api/runs/items/{KEY}")[1]["sha"]
        status, body = post_json(port, f"/api/runs/{KEY}/checks/1",
                                 {"verdict": "approved", "sha": sha})
        assert status == 200 and body["item"]["freshness"]["state"] == "current"
        status, _ = post_json(port, f"/api/runs/{KEY}/status", {"status": "kept"})
        assert status == 400                     # sha required
        status, _h, _b = raw_request(port, "GET", f"/api/runs/{KEY}/log")
        assert status == 404
        log = example_project / "lectern" / "runs" / KEY / "output.log"
        log.write_bytes(b"hello\n")
        status, headers, data = raw_request(port, "GET", f"/api/runs/{KEY}/log")
        assert (status, data) == (200, b"hello\n")
        assert get_json(port, f"/api/runs/items/{KEY}")[1]["log"] is True


# -- figures made by runs ---------------------------------------------------------------------

def test_a_figure_links_to_the_run_that_made_it(ctx):
    figures = ctx.module("figures")
    item = figures.item("onset-map")
    assert item["runs"] == [{"id": KEY, "address": f"runs/{KEY}",
                             "title": "Onset map, 2025 season", "status": "key",
                             "how": "output", "file": "same", "state": "stale"}]
    summary = next(s for s in figures.items() if s["id"] == "onset-map")
    assert {"kind": "stale-run"} in summary["badges"]


def test_made_by_names_a_run(ctx, example_project):
    manifest = example_project / "figures" / "manifest.md"
    text = manifest.read_text(encoding="utf-8")
    first = text.index("### ", text.index("### onset-map") + 1)
    marker = "\n- **Made by:** `runs/2026-01-12-b`, the sweep.\n"
    manifest.write_text(text[:first].rstrip("\n") + marker + "\n" + text[first:],
                        encoding="utf-8")
    runs = load_context(example_project).module("figures").item("onset-map")["runs"]
    assert {(r["id"], r["how"]) for r in runs} == {(KEY, "output"), (KEPT, "made-by")}


# -- the cache and the placement rule ---------------------------------------------------------

def test_the_cache_ignores_itself(ctx, example_project):
    ctx.module("runs").item(KEY)
    cache = example_project / fingerprint.CACHE_DIR
    assert (cache / ".gitignore").read_text() == "*\n"
    assert (cache / fingerprint.HASHES_FILE).is_file()


def test_runs_kept_inside_a_root_that_is_not_the_projects_is_a_problem(example_project):
    config = example_project / "lectern.toml"
    text = config.read_text(encoding="utf-8")
    config.write_text(text.replace('figures = "figures"', 'figures = "figures"\n'
                                   'store = "lectern"'), encoding="utf-8")
    problems = check_project(load_context(example_project))
    assert any("the runs directory (lectern/runs) is inside root 'store'" in p
               for p in problems)


# -- probes -----------------------------------------------------------------------------------

def test_probe_values():
    assert fingerprint.probe_value("Python 3.12.4\n") == "Python 3.12.4"
    assert fingerprint.probe_value("a\nb\n").startswith("sha256 ")
    assert fingerprint.probe_value("x" * 81).startswith("sha256 ")


def _with_probes(project, interval='"6h"'):
    config = project / "lectern.toml"
    text = config.read_text(encoding="utf-8")
    command = f'"{Path(sys.executable).as_posix()} -c \\"print(open(\'probe.txt\').read())\\""'
    config.write_text(text.replace("[modules.runs]\nenabled = true",
                                   f"[modules.runs]\nenabled = true\nprobes = [{command}]\n"
                                   f"probe_interval = {interval}"), encoding="utf-8")


def test_a_changed_probe_makes_a_run_stale(example_project):
    (example_project / "probe.txt").write_text("v1", encoding="utf-8")
    _with_probes(example_project)
    runs = load_context(example_project).module("runs")
    command = runs.probes[0]
    assert runs.refresh_probes() == {command: "v1"}
    assert [seconds for seconds, _job in runs.background()] == [6 * 3600]
    path = example_project / "lectern" / "runs" / KEY / "run.md"
    text = path.read_text(encoding="utf-8").replace(
        "## Outputs", f"## Environment\n\n- probe `{command}`: v1\n\n## Outputs")
    path.write_text(text.replace(" sha256 0123456789abcdef", ""), encoding="utf-8")
    assert runs.item(KEY)["freshness"]["state"] == "current"
    (example_project / "probe.txt").write_text("v2", encoding="utf-8")
    runs.refresh_probes()
    fresh = runs.item(KEY)["freshness"]
    assert fresh["state"] == "stale"
    assert fresh["reasons"] == [{"kind": "probe", "ref": command, "state": "stale",
                                 "detail": "was v1, now v2"}]
    item = runs.propose_check(KEY, "AI", "Same tool")
    assert f"Basis: probe `{command}`: v2." in item["checks"][0]["text"]
    assert runs.decide_check(KEY, 1, "approved", "AB")["freshness"]["state"] == "current"


@pytest.mark.parametrize("bad", ['"soon"', "0", '["6h"]'])
def test_a_bad_probe_interval_is_a_config_error(example_project, bad):
    _with_probes(example_project, bad)
    with pytest.raises(ConfigError, match="probe_interval"):
        load_context(example_project)


# -- `lectern run` ----------------------------------------------------------------------------

def _git(cwd, *args):
    subprocess.run(["git", "-c", "user.email=a@b", "-c", "user.name=a", *args], cwd=cwd,
                   check=True, capture_output=True)


@pytest.fixture
def code_project(example_project):
    """The example project with a `code` root: a git repository with a program in it."""
    code = example_project / "code"
    (code / "src").mkdir(parents=True)
    (code / "src" / "sim.py").write_text(
        "import pathlib, sys\n"
        "pathlib.Path('out').mkdir(exist_ok=True)\n"
        "pathlib.Path('out/result.txt').write_text('42')\n"
        "print('simulated')\n"
        "sys.exit(int(sys.argv[1]) if len(sys.argv) > 1 else 0)\n", encoding="utf-8")
    (code / "cfg.toml").write_text("x = 1\n", encoding="utf-8")
    _git(code, "init", "-q")
    _git(code, "add", ".")
    _git(code, "commit", "-q", "-m", "first")
    config = example_project / "lectern.toml"
    text = config.read_text(encoding="utf-8").replace(
        'figures = "figures"', 'figures = "figures"\ncode = "code"')
    text += ('\n[modules.runs.series.sim]\ncode = ["code"]\ntrack = ["code:src"]\n'
             'inputs = ["project:data/stations.csv"]\noutputs = ["code:out"]\ncwd = "code:."\n')
    config.write_text(text, encoding="utf-8")
    return example_project


def _run(project, *args):
    return main(["--root", str(project), "run", *args, "--", sys.executable, "src/sim.py"])


def _state(code):
    index = code / ".git" / "index"
    out = subprocess.run(["git", "--no-optional-locks", "status", "--porcelain"], cwd=code, capture_output=True,
                         text=True).stdout
    return index.stat().st_mtime_ns, out


@pytest.mark.skipif(not HAS_GIT, reason="git is not installed")
def test_lectern_run_records_a_run_and_leaves_the_repository_alone(code_project, capsys):
    code = code_project / "code"
    before = _state(code)
    assert _run(code_project, "--series", "sim", "--as", "AI", "--param", "seed=17",
                "--config-file", "code:cfg.toml", "--purpose", "Try it",
                "--status", "kept") == 0
    after_index, after_status = _state(code)
    assert after_index == before[0]                     # the index was not refreshed
    assert after_status == "?? out/\n"                  # only the program wrote
    runs_dir = code_project / "lectern" / "runs"
    run_id = next(p.name for p in runs_dir.iterdir() if (p / "output.log").exists())
    run_dir = runs_dir / run_id
    assert (run_dir / "output.log").read_text().strip() == "simulated"
    assert (run_dir / "config" / "cfg.toml").read_text() == "x = 1\n"
    run = records.parse((run_dir / "run.md").read_text(encoding="utf-8"), run_id)
    assert run.problems == []
    assert (run.series, run.status, run.author, run.exit) == ("sim", "kept", "AI", 0)
    assert run.text["Purpose"] == ["Try it"]
    assert run.text["Command"][1] == "In `code:.`."
    assert run.lists["Code"][0].endswith("(clean)")
    assert run.lists["Code"][1] == "tracked: `code:src`"
    assert run.lists["Inputs"] == ["`project:data/stations.csv` sha256 6147d0d87d5e1320"]
    assert run.lists["Config"][1] == "seed: 17"
    assert run.lists["Outputs"] == [
        "`code:out/result.txt` sha256 73475cb40a568e8d"]
    ctx = load_context(code_project)
    runs = ctx.module("runs")
    assert runs.item(run_id)["freshness"]["state"] == "current"
    # A change to tracked code makes it stale, committed or not; elsewhere it does not.
    (code / "notes.txt").write_text("unrelated\n")
    _git(code, "add", "notes.txt")
    _git(code, "commit", "-q", "-m", "notes")
    assert runs.item(run_id)["freshness"]["state"] == "current"
    sim = code / "src" / "sim.py"
    sim.write_text(sim.read_text() + "# tweak\n")
    fresh = runs.item(run_id)["freshness"]
    assert fresh["state"] == "stale"
    assert fresh["reasons"][0]["detail"] == "src: changed: src/sim.py"
    runs.propose_check(run_id, "AI", "A comment only")
    assert runs.decide_check(run_id, 1, "approved", "AB")["freshness"]["state"] == "current"
    _git(code, "commit", "-q", "-am", "tweak")
    fresh = runs.item(run_id)["freshness"]
    assert fresh["state"] == "current"      # the same change, now committed


@pytest.mark.skipif(not HAS_GIT, reason="git is not installed")
def test_a_failing_program_is_a_failed_run(code_project):
    assert main(["--root", str(code_project), "run", "--series", "sim", "--",
                 sys.executable, "src/sim.py", "3"]) == 3
    runs = load_context(code_project).module("runs").runs()
    newest = max(runs, key=lambda r: r.started)
    assert (newest.status, newest.exit) == ("failed", 3)


def test_lectern_run_refuses_a_missing_input(example_project, capsys):
    code = main(["--root", str(example_project), "run", "--input", "project:nope.csv", "--",
                 sys.executable, "-c", "print(1)"])
    assert code == 1
    assert "nope.csv" in capsys.readouterr().err
    assert not any(p.name.startswith("20") and not (p / "run.md").exists()
                   for p in (example_project / "lectern" / "runs").iterdir() if p.is_dir())


def test_the_runs_commands(example_project, capsys):
    root = ["--root", str(example_project)]
    assert main(root + ["runs", "list", "--stale"]) == 0
    out = capsys.readouterr().out
    assert KEY in out and "2026-01-11-a" not in out
    assert main(root + ["runs", "check", KEY, "--as", "AI", "--note", "Fine"]) == 0
    assert "proposed check 1" in capsys.readouterr().out
    assert main(root + ["runs", "decide", KEY, "1", "--verdict", "approved", "--as", "AB"]) == 0
    assert main(root + ["runs", "show", KEY]) == 0
    assert "freshness: current" in capsys.readouterr().out
    assert main(root + ["runs", "status", KEY, "kept", "--as", "AB"]) == 0
    assert f"runs/{KEY} is now kept" in capsys.readouterr().out
    assert main(root + ["runs", "refresh"]) == 0


def test_git_and_probes_never_open_a_console_window(monkeypatch, tmp_path):
    # A server without a console (pythonw) makes Windows open a window for each console
    # program it starts, unless the call asks for none.
    flags = []

    def run(argv, **options):
        flags.append(options.get("creationflags"))
        return subprocess.CompletedProcess(argv, 0, b"ok", b"")

    monkeypatch.setattr(fingerprint, "NO_WINDOW", 0x08000000)
    monkeypatch.setattr(fingerprint.subprocess, "run", run)
    fingerprint.forget()
    try:
        fingerprint.git(tmp_path, "rev-parse", "HEAD")
        fingerprint.run_probe("tool --version", tmp_path)
    finally:
        fingerprint.forget()
    assert flags == [0x08000000, 0x08000000]
