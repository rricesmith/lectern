import io
import json
import sys

import pytest

from helpers import with_broken_module
from lectern import safewrite
from lectern.cli import main
from lectern.modules.checkpoints import records
from lectern.modules.checkpoints.reader import DRAFT_KEYS

LATEST = "2026-01-12-a"
DRAFT = {"title": "Discussion started", "summary": "Started the discussion section.",
         "done": [{"text": "Outlined the discussion.", "evidence": ["reviewer/04"]}]}


@pytest.fixture(autouse=True)
def fixed_day(monkeypatch):
    monkeypatch.setattr(records, "today", lambda: "2026-01-13")


def run(capsys, *argv):
    code = main(list(argv))
    out = capsys.readouterr()
    return code, out.out, out.err


def test_status(capsys, example_project):
    code, out, _ = run(capsys, "--root", str(example_project), "status")
    assert code == 0
    assert "AB  A. Researcher (reviewer)" in out
    assert "2 threads on Overview  (reviewer/01)" in out
    assert "Decide: Drop the 1978 station record.  (checkpoints/2026-01-12-a, decision 2)" in out
    code, out, _ = run(capsys, "--root", str(example_project), "status", "--json")
    data = json.loads(out)
    assert [p["key"] for p in data["people"]] == ["AB", "AI"]


def test_status_for_someone_who_owes_nothing(capsys, notes_project):
    code, out, _ = run(capsys, "--root", str(notes_project), "status")
    assert code == 0 and out.count("nothing") == 2


def test_status_warns_about_a_failed_module(capsys, example_project):
    with_broken_module(example_project, ["owes"])
    code, out, _ = run(capsys, "--root", str(example_project), "status")
    assert code == 0
    assert "WARNING" in out and "broken" in out and "ValueError: boom" in out
    code, out, _ = run(capsys, "--root", str(example_project), "status", "--json")
    data = json.loads(out)
    assert data["errors"] == [{"module": "broken", "error": "ValueError: boom"}]


def test_template(capsys):
    code, out, _ = run(capsys, "checkpoint", "template")
    assert code == 0 and set(json.loads(out)) == set(DRAFT_KEYS)


def test_new_from_a_file_and_from_stdin(capsys, example_project, tmp_path, monkeypatch):
    root = str(example_project)
    draft = tmp_path / "draft.json"
    draft.write_text(json.dumps(DRAFT), encoding="utf-8")
    code, out, _ = run(capsys, "--root", root, "checkpoint", "new", "--as", "AI",
                       "--input", str(draft))
    assert code == 0
    assert out.strip() == "created checkpoints/2026-01-13-a (checkpoints/2026-01-13-a.md)"
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(DRAFT)))
    code, out, _ = run(capsys, "--root", root, "checkpoint", "new", "--as", "AI", "--json")
    assert code == 0 and json.loads(out)["item"]["id"] == "2026-01-13-b"
    monkeypatch.setattr(sys, "stdin", io.StringIO("{not json"))
    code, out, _ = run(capsys, "--root", root, "checkpoint", "new", "--as", "AI", "--json")
    assert code == 1 and "not valid JSON" in json.loads(out)["error"]
    code, _, err = run(capsys, "--root", root, "checkpoint", "new", "--as", "AI",
                       "--input", str(tmp_path / "missing.json"))
    assert code == 1 and "--input" in err


def test_show_and_list(capsys, example_project):
    root = str(example_project)
    code, out, _ = run(capsys, "--root", root, "checkpoint", "show")
    assert code == 0
    assert out.startswith(f"{LATEST}  Onset series extended\n")
    for needle in ("not acknowledged", "1. [proposed] Use the 1991–2020 mean",
                   "3. [approved AB 2026-01-12] Show the trend line",
                   "reviewer/03 (Results)", "evidence: docs/03-results.md, analysis@3f2a9c1",
                   "AB: send the station list"):
        assert needle in out, needle
    code, out, _ = run(capsys, "--root", root, "checkpoint", "show", "2026-01-10-a")
    assert "acknowledged by AB on 2026-01-11" in out
    assert "[approved AB 2026-01-11; applied AI 2026-01-12 — noted in the methods]" in out
    code, out, _ = run(capsys, "--root", root, "checkpoint", "show", "journal-2025-12-15",
                       "--json")
    assert json.loads(out)["history"] is True
    code, out, _ = run(capsys, "--root", root, "checkpoint", "list")
    lines = out.strip().split("\n")
    assert len(lines) == 5 and lines[0].startswith(LATEST)
    assert "[1 open thread, 2 pending decisions]" in lines[0]
    code, out, _ = run(capsys, "--root", root, "checkpoint", "list", "--json")
    assert [i["id"] for i in json.loads(out)][:2] == [LATEST, "2026-01-10-a"]


def test_ack_decide_and_applied(capsys, example_project):
    root = str(example_project)
    code, out, _ = run(capsys, "--root", root, "checkpoint", "show", "--json")
    stale = json.loads(out)["sha"]
    code, out, _ = run(capsys, "--root", root, "checkpoint", "ack", LATEST, "--as", "AB")
    assert code == 0 and out.strip() == f"acknowledged checkpoints/{LATEST}"
    code, _, err = run(capsys, "--root", root, "checkpoint", "decide", LATEST, "1", "--as", "AB",
                       "--verdict", "approved", "--sha", stale)
    assert code == 1 and "changed on disk" in err
    code, out, _ = run(capsys, "--root", root, "checkpoint", "decide", LATEST, "1", "--as", "AB",
                       "--verdict", "rejected", "--reason", "not yet", "--json")
    assert code == 0
    assert json.loads(out)["item"]["decisions"][0]["reason"] == "not yet"
    code, out, _ = run(capsys, "--root", root, "checkpoint", "applied", LATEST, "3", "--as",
                       "AI", "--note", "added the line")
    assert code == 0 and "decision 3" in out
    code, out, _ = run(capsys, "--root", root, "checkpoint", "applied", LATEST, "3", "--as",
                       "AI", "--json")
    assert code == 1 and "already applied" in json.loads(out)["error"]
    code, _, err = run(capsys, "--root", root, "checkpoint", "decide", LATEST, "2", "--as",
                       "AI", "--verdict", "approved")
    assert code == 1 and "role reviewer" in err


def test_json_errors_for_every_command(capsys, example_project, notes_project):
    root = str(example_project)
    for argv in (("checkpoint", "show", "2026-01-01-z", "--json"),
                 ("threads", "--waiting-on", "ZZ", "--json"),
                 ("reply", "reviewer/01#0", "--as", "ZZ", "--text", "x", "--json"),
                 ("comment", "reviewer/99", "--as", "AB", "--text", "x", "--json")):
        code, out, err = run(capsys, "--root", root, *argv)
        assert code == 1 and err == "", argv
        assert set(json.loads(out)) == {"error"}, argv
    code, out, _ = run(capsys, "--root", str(notes_project), "checkpoint", "list", "--json")
    assert code == 1 and "checkpoints" in json.loads(out)["error"]
    (notes_project / "lectern.toml").write_text("[people.AB\n", encoding="utf-8")
    code, out, _ = run(capsys, "--root", str(notes_project), "status", "--json")
    assert code == 1 and "error" in json.loads(out)


def test_checkpoint_without_a_subcommand_prints_help(capsys):
    code, out, _ = run(capsys, "checkpoint")
    assert code == 2 and "template" in out and "applied" in out


def _locked(*_args, **_kwargs):
    raise OSError("locked")


def test_new_json_error_for_a_plain_oserror(capsys, example_project, monkeypatch):
    monkeypatch.setattr(safewrite, "update", _locked)
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(DRAFT)))
    code, out, err = run(capsys, "--root", str(example_project), "checkpoint", "new", "--as",
                         "AI", "--json")
    assert code == 1 and err == ""
    assert json.loads(out) == {"error": "locked"}


def test_new_oserror_without_json_goes_to_stderr(capsys, example_project, monkeypatch):
    monkeypatch.setattr(safewrite, "update", _locked)
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(DRAFT)))
    code, out, err = run(capsys, "--root", str(example_project), "checkpoint", "new", "--as",
                         "AI")
    assert code == 1 and out == "" and err == "lectern: locked\n"


def test_new_from_stdin_with_a_leading_bom(capsys, example_project, monkeypatch):
    monkeypatch.setattr(sys, "stdin", io.StringIO("\ufeff" + json.dumps(DRAFT)))
    code, out, _ = run(capsys, "--root", str(example_project), "checkpoint", "new", "--as",
                       "AI", "--json")
    assert code == 0 and json.loads(out)["item"]["id"] == "2026-01-13-a"
