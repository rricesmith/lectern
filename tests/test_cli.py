import json
import shutil

from lectern.cli import main


def run(capsys, *argv):
    code = main(list(argv))
    out = capsys.readouterr()
    return code, out.out, out.err


def test_no_command_prints_help(capsys):
    code, out, _ = run(capsys)
    assert code == 2 and "usage" in out.lower()


def test_check_ok_and_problems(capsys, notes_project):
    code, out, _ = run(capsys, "--root", str(notes_project), "check")
    assert code == 0 and out.strip() == "OK"
    shutil.rmtree(notes_project / "data")
    code, out, _ = run(capsys, "--root", str(notes_project), "check")
    assert code == 1 and "roots.data" in out


def test_check_reports_a_broken_config(capsys, notes_project):
    (notes_project / "lectern.toml").write_text("[people.AB\n", encoding="utf-8")
    code, out, _ = run(capsys, "--root", str(notes_project), "check")
    assert code == 1 and "config:" in out


def test_comment_threads_reply_cycle(capsys, notes_project):
    root = str(notes_project)
    code, out, _ = run(capsys, "--root", root, "threads")
    assert code == 0 and "no threads" in out
    code, out, _ = run(capsys, "--root", root, "comment", "notes/alpha", "--as", "AB",
                       "--text", "Is ¶ fine?")
    assert code == 0 and "notes/alpha#0" in out
    code, out, _ = run(capsys, "--root", root, "threads", "--waiting-on", "AI", "--json")
    data = json.loads(out)
    assert [t["thread_id"] for t in data["threads"]] == ["notes/alpha#0"]
    assert data["threads"][0]["entries"][0]["text"] == "Is ¶ fine?"
    code, out, _ = run(capsys, "--root", root, "reply", "notes/alpha#0", "--as", "AI",
                       "--text", "Yes.")
    assert code == 0 and "replied to notes/alpha#0" in out
    code, out, _ = run(capsys, "--root", root, "threads", "--waiting-on", "AB")
    assert "notes/alpha#0" in out and "waiting on AB" in out
    code, out, _ = run(capsys, "--root", root, "reply", "notes/alpha#0", "--as", "AB",
                       "--verdict", "approved", "--json")
    assert code == 0 and json.loads(out)["thread_id"] == "notes/alpha#0"
    code, out, _ = run(capsys, "--root", root, "threads", "--state", "open")
    assert "no threads" in out


def test_cli_errors(capsys, notes_project):
    root = str(notes_project)
    code, _, err = run(capsys, "--root", root, "reply", "notes/alpha#0", "--as", "AB")
    assert code == 1 and "--text" in err
    code, _, err = run(capsys, "--root", root, "comment", "notes/alpha", "--as", "ZZ",
                       "--text", "x")
    assert code == 1 and "ZZ" in err
    code, _, err = run(capsys, "--root", root, "comment", "notes/alpha", "--as", "AB",
                       "--text", "x", "--pid", "alpha-p1")
    assert code == 1 and "alpha-p1" in err
    code, _, err = run(capsys, "--root", root, "comment", "notes/alpha", "--as", "AB",
                       "--text", "x", "--quote", "q")
    assert code == 1 and "--pid" in err
