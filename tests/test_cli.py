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


def test_reply_text_refuses_closing_words_from_an_agent(capsys, notes_project):
    root = str(notes_project)
    run(capsys, "--root", root, "comment", "notes/alpha", "--as", "AB", "--text", "q")
    for bad in ("APPROVED", "REJECTED — wrong"):
        code, _, err = run(capsys, "--root", root, "reply", "notes/alpha#0", "--as", "AI",
                           "--text", bad)
        assert code == 1 and "--verdict" in err and "reviewer" in err, (bad, err)
    # A RESOLVED note closes a thread too, and only a reviewer closes one (P5 spec §3.2).
    code, _, err = run(capsys, "--root", root, "reply", "notes/alpha#0", "--as", "AI",
                       "--text", "RESOLVED 2026-01-01")
    assert code == 1 and "only a reviewer closes a thread" in err
    code, _, err = run(capsys, "--root", root, "reply", "notes/alpha#0", "--as", "AI",
                       "--verdict", "approved")
    assert code == 1 and "only a reviewer approves or rejects" in err
    # A lowercase/sentence-case echo is an ordinary reply, not a verdict, and is not refused.
    code, _, _ = run(capsys, "--root", root, "reply", "notes/alpha#0", "--as", "AI",
                     "--text", "Resolved in the new draft, please check.")
    assert code == 0
    code, _, _ = run(capsys, "--root", root, "reply", "notes/alpha#0", "--as", "AB",
                     "--text", "RESOLVED 2026-01-02")
    assert code == 0


def test_reply_and_comment_sha_uses_the_given_value_instead_of_a_fresh_read(capsys, notes_project):
    """A stale --sha (the file changed on disk since it was captured, e.g. threads archived by
    hand, which renumbers ids) must be refused, not silently absorbed by a fresh re-read."""
    root = str(notes_project)
    run(capsys, "--root", root, "comment", "notes/alpha", "--as", "AB", "--text", "q")
    _code, out, _err = run(capsys, "--root", root, "threads", "--json")
    stale_sha = json.loads(out)["targets"][0]["sha"]
    # An out-of-band edit -- not through this CLI -- changes the file's sha on disk.
    path = notes_project / "reviews" / "notes" / "alpha.md"
    path.write_text(path.read_text(encoding="utf-8") + "\n**AI:** an out-of-band edit\n",
                    encoding="utf-8")
    code, _out, err = run(capsys, "--root", root, "reply", "notes/alpha#0", "--as", "AI",
                          "--text", "late reply", "--sha", stale_sha)
    assert code == 1 and "changed on disk" in err
    # Without --sha, the CLI does its usual fresh read and the same call succeeds.
    code, out, _err = run(capsys, "--root", root, "reply", "notes/alpha#0", "--as", "AI",
                          "--text", "late reply", "--json")
    assert code == 0
    fresh_sha = json.loads(out)["sha"]
    # A comment (create) with the same stale sha is refused the same way.
    code, _out, err = run(capsys, "--root", root, "comment", "notes/alpha", "--as", "AB",
                          "--text", "another", "--sha", stale_sha)
    assert code == 1 and "changed on disk" in err
    code, out, _err = run(capsys, "--root", root, "comment", "notes/alpha", "--as", "AB",
                          "--text", "another", "--sha", fresh_sha, "--json")
    assert code == 0 and json.loads(out)["thread_id"] == "notes/alpha#1"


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
