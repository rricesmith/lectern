"""`lectern guide` and the stale-guide check (P5 spec §4)."""
from lectern.check import check_project, guide_problem
from lectern.cli import main
from lectern.config import AGENT_GUIDE_FILENAME
from lectern.context import load_context
from lectern.guide import render_agent_guide

STALE = f"{AGENT_GUIDE_FILENAME} is out of date"


def run(capsys, *args):
    code = main(list(args))
    out = capsys.readouterr()
    return code, out.out, out.err


def test_guide_prints_the_generated_guide_and_writes_nothing(capsys, notes_project):
    code, out, _ = run(capsys, "--root", str(notes_project), "guide")
    assert code == 0
    assert out == render_agent_guide(load_context(notes_project))
    assert not (notes_project / AGENT_GUIDE_FILENAME).exists()


def test_guide_write_writes_and_overwrites(capsys, notes_project):
    path = notes_project / AGENT_GUIDE_FILENAME
    path.write_text("an old guide\n", encoding="utf-8")
    code, out, _ = run(capsys, "--root", str(notes_project), "guide", "--write")
    assert code == 0 and f"wrote {AGENT_GUIDE_FILENAME}" in out
    assert path.read_bytes() == render_agent_guide(load_context(notes_project)).encode("utf-8")


def test_check_reports_a_stale_guide(notes_project):
    ctx = load_context(notes_project)
    path = notes_project / AGENT_GUIDE_FILENAME
    assert guide_problem(ctx) is None                  # no guide at all: nothing to compare
    fresh = render_agent_guide(ctx)
    path.write_text(fresh, encoding="utf-8", newline="\n")
    assert guide_problem(ctx) is None
    assert not [p for p in check_project(ctx) if STALE in p]
    path.write_bytes(fresh.replace("\n", "\r\n").encode("utf-8"))   # git autocrlf: not stale
    assert guide_problem(ctx) is None
    path.write_text(fresh.replace("only the reviewer", "anyone", 1)
                    + "A line a person added.\n", encoding="utf-8")
    problem = guide_problem(ctx)
    assert problem == (f"{AGENT_GUIDE_FILENAME} is out of date for this config and lectern "
                       f"version; run 'lectern guide --write'")
    assert problem in check_project(ctx)


def test_the_guide_says_only_the_reviewer_closes_a_thread(notes_project):
    guide = " ".join(render_agent_guide(load_context(notes_project)).split())
    assert "Only the reviewer closes a thread" in guide
    assert "Never begin a reply with `APPROVED`, `REJECTED` or `RESOLVED`" in guide
    assert "Write only as yourself (`--as AI`), never as the reviewer." in guide
    assert "A thread is resolved when its last entry begins" not in guide
